"""
正文全文索引。把 PDF / EPUB / 文本拆成片段写入 SQLite FTS5，
搜索原文时同时带回对应页码、章节，以及相关摘录和笔记。
"""
import os
import re
import threading
from datetime import datetime

from backend.models.book_model import get_book_by_id
from backend.models.library_db import clean_label, get_library_connection, rows_to_dicts
from backend.models.note_model import get_notes_by_book

CJK_RE = re.compile(r'[\u3400-\u9fff]')
TEXT_FORMATS = {'txt', 'md', 'markdown', 'html', 'htm'}
CHUNK_SIZE = 1200

_index_lock = threading.Lock()
_index_thread = None
_index_stop = False


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def space_cjk(text):
    """在汉字之间插入空格，让 FTS5 能按字检索中文。"""
    if not text:
        return ''
    parts = []
    for char in str(text):
        if CJK_RE.match(char):
            parts.append(f' {char} ')
        else:
            parts.append(char)
    return re.sub(r'\s+', ' ', ''.join(parts)).strip()


def fts_phrase(query):
    spaced = space_cjk(query).replace('"', '""')
    return f'"{spaced}"' if spaced else ''


def make_snippet(content, query, radius=28):
    text = re.sub(r'\s+', ' ', content or '').strip()
    needle = (query or '').strip()
    if not text:
        return ''
    index = text.lower().find(needle.lower()) if needle else -1
    if index < 0:
        return text[: radius * 2]
    start = max(0, index - radius)
    end = min(len(text), index + len(needle) + radius)
    snippet = text[start:end]
    if start > 0:
        snippet = '…' + snippet
    if end < len(text):
        snippet = snippet + '…'
    return snippet


def _read_text_file(file_path):
    for encoding in ('utf-8', 'gbk', 'gb2312', 'latin-1'):
        try:
            with open(file_path, 'r', encoding=encoding) as handle:
                return handle.read()
        except UnicodeDecodeError:
            continue
    with open(file_path, 'rb') as handle:
        return handle.read().decode('utf-8', errors='replace')


def _html_to_text(html):
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup(html or '', 'html.parser').get_text('\n')
    except Exception:
        return re.sub(r'<[^>]+>', ' ', html or '')


def _chunk_text(text, chapter=None, position_prefix='text'):
    clean = re.sub(r'\r\n?', '\n', text or '').strip()
    if not clean:
        return []
    chunks = []
    total = max(len(clean), 1)
    for start in range(0, len(clean), CHUNK_SIZE):
        piece = clean[start:start + CHUNK_SIZE].strip()
        if not piece:
            continue
        chunks.append({
            'page_number': None,
            'chapter': chapter,
            'position': f'{position_prefix}:{start / total:.4f}',
            'content': piece,
        })
    return chunks


def extract_book_chunks(book):
    file_path = book.get('file_path')
    file_format = (book.get('file_format') or '').lower()
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError('图书文件不存在')

    if file_format == 'pdf':
        return _extract_pdf(file_path)
    if file_format == 'epub':
        return _extract_epub(file_path)
    if file_format in TEXT_FORMATS:
        raw = _read_text_file(file_path)
        text = _html_to_text(raw) if file_format in {'html', 'htm'} else raw
        return _chunk_text(text, chapter=book.get('title'), position_prefix='text')
    return []


def _extract_pdf(file_path):
    from PyPDF2 import PdfReader

    reader = PdfReader(file_path)
    chunks = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ''
        except Exception:
            text = ''
        text = re.sub(r'\s+', ' ', text).strip()
        if not text:
            continue
        chunks.append({
            'page_number': index,
            'chapter': None,
            'position': str(index),
            'content': text,
        })
    return chunks


def _extract_epub(file_path):
    import ebooklib
    from ebooklib import epub

    book = epub.read_epub(file_path)
    chunks = []
    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        html = item.get_content().decode('utf-8', errors='replace')
        text = re.sub(r'\s+', ' ', _html_to_text(html)).strip()
        if not text:
            continue
        href = item.get_name()
        title = None
        soup_title = None
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, 'html.parser')
            heading = soup.find(['h1', 'h2', 'h3', 'title'])
            if heading:
                soup_title = heading.get_text(' ', strip=True)
        except Exception:
            soup_title = None
        title = clean_label(soup_title) or clean_label(href)
        for chunk in _chunk_text(text, chapter=title, position_prefix=href or 'epub'):
            chunk['position'] = href
            chunks.append(chunk)
    return chunks


def remove_book_index(book_id, conn=None):
    owns = conn is None
    if owns:
        conn = get_library_connection()
    try:
        conn.execute('DELETE FROM book_text_fts WHERE book_id = ?', (book_id,))
        conn.execute('DELETE FROM book_text_chunks WHERE book_id = ?', (book_id,))
        conn.execute('DELETE FROM book_text_index WHERE book_id = ?', (book_id,))
        if owns:
            conn.commit()
    finally:
        if owns:
            conn.close()


def index_book(book_id):
    book = get_book_by_id(book_id)
    if not book:
        return None

    error = None
    chunks = []
    try:
        chunks = extract_book_chunks(book)
        if not chunks and (book.get('file_format') or '').lower() in {'pdf', 'epub', *TEXT_FORMATS}:
            error = '没有可提取的正文'
    except Exception as exc:
        error = str(exc)
        chunks = []

    conn = get_library_connection()
    try:
        remove_book_index(book_id, conn)
        for chunk in chunks:
            cursor = conn.execute("""
                INSERT INTO book_text_chunks (book_id, page_number, chapter, position, content)
                VALUES (?, ?, ?, ?, ?)
            """, (
                book_id,
                chunk.get('page_number'),
                clean_label(chunk.get('chapter')),
                chunk.get('position'),
                chunk['content'],
            ))
            chunk_id = cursor.lastrowid
            conn.execute("""
                INSERT INTO book_text_fts (
                    rowid, content, chapter, book_id, chunk_id, page_number, position
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                chunk_id,
                space_cjk(chunk['content']),
                space_cjk(chunk.get('chapter') or ''),
                book_id,
                chunk_id,
                chunk.get('page_number'),
                chunk.get('position'),
            ))
        conn.execute("""
            INSERT INTO book_text_index (book_id, file_hash, chunk_count, error, indexed_at)
            VALUES (?, ?, ?, ?, ?)
        """, (book_id, book.get('file_hash'), len(chunks), error, _now()))
        conn.commit()
    finally:
        conn.close()
    return {
        'book_id': book_id,
        'chunk_count': len(chunks),
        'error': error,
    }


def book_needs_index(book):
    conn = get_library_connection()
    try:
        row = conn.execute(
            'SELECT file_hash FROM book_text_index WHERE book_id = ?',
            (book['id'],),
        ).fetchone()
        if not row:
            return True
        return (row['file_hash'] or '') != (book.get('file_hash') or '')
    finally:
        conn.close()


def ensure_book_indexed(book_id):
    book = get_book_by_id(book_id)
    if not book:
        return None
    if book_needs_index(book):
        return index_book(book_id)
    conn = get_library_connection()
    try:
        row = conn.execute(
            'SELECT book_id, chunk_count, error, indexed_at FROM book_text_index WHERE book_id = ?',
            (book_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def index_status():
    conn = get_library_connection()
    try:
        total = conn.execute('SELECT COUNT(*) AS n FROM books').fetchone()['n']
        indexed = conn.execute('SELECT COUNT(*) AS n FROM book_text_index').fetchone()['n']
        failed = conn.execute(
            "SELECT COUNT(*) AS n FROM book_text_index WHERE error IS NOT NULL AND error != ''"
        ).fetchone()['n']
        chunks = conn.execute('SELECT COUNT(*) AS n FROM book_text_chunks').fetchone()['n']
        return {
            'total': total,
            'indexed': indexed,
            'pending': max(total - indexed, 0),
            'failed': failed,
            'chunks': chunks,
            'running': bool(_index_thread and _index_thread.is_alive()),
        }
    finally:
        conn.close()


def _next_book_ids(limit=8):
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT b.id
            FROM books b
            LEFT JOIN book_text_index i ON i.book_id = b.id
            LEFT JOIN reading_progress p ON p.book_id = b.id
            WHERE i.book_id IS NULL
               OR IFNULL(i.file_hash, '') != IFNULL(b.file_hash, '')
            ORDER BY IFNULL(p.updated_at_ms, 0) DESC, b.id
            LIMIT ?
        """, (limit,)).fetchall()
        return [row['id'] for row in rows]
    finally:
        conn.close()


def _index_loop():
    while not _index_stop:
        book_ids = _next_book_ids()
        if not book_ids:
            break
        for book_id in book_ids:
            if _index_stop:
                return
            try:
                index_book(book_id)
            except Exception as exc:
                print(f'索引图书失败：{book_id} {exc}')


def stop_background_index():
    global _index_stop
    _index_stop = True


def start_background_index():
    global _index_thread, _index_stop
    with _index_lock:
        if _index_thread and _index_thread.is_alive():
            return index_status()
        _index_stop = False
        _index_thread = threading.Thread(target=_index_loop, name='book-text-index', daemon=True)
        _index_thread.start()
    return index_status()


def related_notes(book_id, query, page_number=None, chapter=None, limit=5):
    notes = get_notes_by_book(book_id)
    needle = (query or '').strip().lower()
    chapter = clean_label(chapter)
    matched = []
    for note in notes:
        haystack = f"{note.get('excerpt') or ''} {note.get('content') or ''}".lower()
        same_page = page_number and note.get('page_number') == page_number
        same_chapter = chapter and clean_label(note.get('chapter')) == chapter
        if (needle and needle in haystack) or same_page or same_chapter:
            matched.append(note)
        if len(matched) >= limit:
            break
    return matched


def search_passages(query, book_id=None, limit=40):
    text = (query or '').strip()
    phrase = fts_phrase(text)
    if not phrase:
        return []

    start_background_index()
    if book_id:
        ensure_book_indexed(book_id)

    conn = get_library_connection()
    try:
        params = [phrase]
        book_filter = ''
        if book_id:
            book_filter = 'AND book_text_fts.book_id = ?'
            params.append(book_id)
        params.append(limit)
        rows = conn.execute(f"""
            SELECT book_text_fts.book_id, book_text_fts.chunk_id, book_text_fts.page_number,
                   book_text_fts.position, book_text_chunks.chapter, book_text_chunks.content,
                   books.title, books.author, books.file_format
            FROM book_text_fts
            JOIN book_text_chunks ON book_text_chunks.id = book_text_fts.chunk_id
            JOIN books ON books.id = book_text_fts.book_id
            WHERE book_text_fts MATCH ?
            {book_filter}
            ORDER BY rank
            LIMIT ?
        """, params).fetchall()
    except Exception as exc:
        print(f'正文搜索失败：{exc}')
        rows = []
    finally:
        conn.close()

    results = []
    for row in rows_to_dicts(rows):
        chapter = clean_label(row.get('chapter'))
        results.append({
            'book_id': row['book_id'],
            'title': row['title'],
            'author': row.get('author'),
            'file_format': row.get('file_format'),
            'page_number': row.get('page_number'),
            'chapter': chapter,
            'position': row.get('position'),
            'snippet': make_snippet(row.get('content') or '', text),
            'notes': related_notes(row['book_id'], text, row.get('page_number'), chapter),
        })
    return results


def search_notes(query, limit=20):
    text = (query or '').strip()
    if not text:
        return []
    pattern = f"%{text.replace('%', '\\%').replace('_', '\\_')}%"
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT notes.id, notes.book_id, notes.page_number, notes.chapter, notes.position,
                   notes.excerpt, notes.content, notes.created_at,
                   books.title, books.author, books.file_format
            FROM notes
            JOIN books ON books.id = notes.book_id
            WHERE notes.content LIKE ? ESCAPE '\\'
               OR IFNULL(notes.excerpt, '') LIKE ? ESCAPE '\\'
            ORDER BY notes.created_at DESC, notes.id DESC
            LIMIT ?
        """, (pattern, pattern, limit)).fetchall()
        return rows_to_dicts(rows)
    finally:
        conn.close()
