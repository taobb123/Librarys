"""
图书数据模型（SQLite）
"""
import hashlib
import os
import shutil
from datetime import datetime

from backend.models.library_db import get_library_connection, row_to_dict, rows_to_dicts

BOOK_COLUMNS = """
    id, title, file_path, file_format, file_hash, file_size,
    author, country, year, publisher, isbn, language, description,
    category, cover_path, favorited_at, created_at, updated_at
"""

CATEGORIES = ['文学', '金融', '科技', '历史', '艺术']
SUPPORTED_FORMATS = [
    '.pdf', '.epub', '.azw', '.azw3', '.azw4', '.mobi',
    '.txt', '.md', '.markdown', '.html', '.htm',
]


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def normalize_path(path):
    return os.path.normcase(os.path.abspath(path))


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def infer_category(file_path):
    for category in CATEGORIES:
        if category in file_path:
            return category
    return None


def safe_filename(name):
    filename = os.path.basename((name or '').replace('\\', '/')).replace('\x00', '').strip()
    if filename in ('', '.', '..'):
        raise ValueError('文件名无效')
    return filename


def _tag_map():
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT bt.book_id, t.name
            FROM book_tags bt
            JOIN tags t ON t.id = bt.tag_id
            ORDER BY t.name
        """).fetchall()
    finally:
        conn.close()
    grouped = {}
    for row in rows:
        grouped.setdefault(row['book_id'], []).append(row['name'])
    return grouped


def _attach_tags(books):
    if not books:
        return books
    single = isinstance(books, dict)
    items = [books] if single else books
    mapping = _tag_map()
    for book in items:
        book['tags'] = mapping.get(book['id'], [])
    return books if single else items


def get_all_books():
    """获取所有图书列表"""
    conn = get_library_connection()
    try:
        rows = conn.execute(f"""
            SELECT {BOOK_COLUMNS}
            FROM books
            ORDER BY created_at DESC, id DESC
        """).fetchall()
        return _attach_tags(rows_to_dicts(rows))
    finally:
        conn.close()


def get_books_by_category(category):
    """根据分类获取图书"""
    conn = get_library_connection()
    try:
        rows = conn.execute(f"""
            SELECT {BOOK_COLUMNS}
            FROM books
            WHERE category = ?
            ORDER BY created_at DESC, id DESC
        """, (category,)).fetchall()
        return _attach_tags(rows_to_dicts(rows))
    finally:
        conn.close()


def get_book_by_id(book_id):
    """根据ID获取图书"""
    conn = get_library_connection()
    try:
        row = conn.execute(f"""
            SELECT {BOOK_COLUMNS}
            FROM books
            WHERE id = ?
        """, (book_id,)).fetchone()
        book = row_to_dict(row)
        return _attach_tags(book) if book else None
    finally:
        conn.close()


def get_book_by_hash(file_hash):
    conn = get_library_connection()
    try:
        row = conn.execute(f"""
            SELECT {BOOK_COLUMNS}
            FROM books
            WHERE file_hash = ?
        """, (file_hash,)).fetchone()
        return row_to_dict(row)
    finally:
        conn.close()


def add_book(title, file_path, file_format=None, author=None, country=None, year=None,
             category=None, file_size=None, file_hash=None, publisher=None, isbn=None,
             language=None, description=None, cover_path=None):
    """添加图书"""
    now = _now()
    conn = get_library_connection()
    try:
        cursor = conn.execute("""
            INSERT INTO books (
                title, file_path, file_format, file_hash, file_size,
                author, country, year, publisher, isbn, language, description,
                category, cover_path, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title, normalize_path(file_path), file_format, file_hash, file_size,
            author, country, year, publisher, isbn, language, description,
            category, cover_path, now, now,
        ))
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def get_categories():
    """获取所有分类及数量"""
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT category, COUNT(*) AS count
            FROM books
            WHERE category IS NOT NULL AND category != ''
            GROUP BY category
        """).fetchall()
        result = {category: 0 for category in CATEGORIES}
        for row in rows:
            result[row['category']] = row['count']
        favorited = conn.execute("""
            SELECT COUNT(*) AS count FROM books WHERE favorited_at IS NOT NULL
        """).fetchone()
        result['收藏'] = favorited['count']
        return result
    finally:
        conn.close()


def delete_book(book_id):
    """删除图书记录。书签和阅读进度由外键级联删除。"""
    from backend.models.text_index_model import remove_book_index

    conn = get_library_connection()
    try:
        remove_book_index(book_id, conn)
        cursor = conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def get_favorited_books():
    """获取所有收藏的图书列表，按收藏时间倒序排列"""
    conn = get_library_connection()
    try:
        rows = conn.execute(f"""
            SELECT {BOOK_COLUMNS}
            FROM books
            WHERE favorited_at IS NOT NULL
            ORDER BY favorited_at DESC, id DESC
        """).fetchall()
        return _attach_tags(rows_to_dicts(rows))
    finally:
        conn.close()


def toggle_favorite(book_id):
    """切换图书的收藏状态，返回新的收藏状态"""
    conn = get_library_connection()
    try:
        row = conn.execute(
            "SELECT favorited_at FROM books WHERE id = ?",
            (book_id,),
        ).fetchone()
        if not row:
            return None
        if row['favorited_at']:
            conn.execute(
                "UPDATE books SET favorited_at = NULL, updated_at = ? WHERE id = ?",
                (_now(), book_id),
            )
            is_favorited = False
        else:
            conn.execute(
                "UPDATE books SET favorited_at = ?, updated_at = ? WHERE id = ?",
                (_now(), _now(), book_id),
            )
            is_favorited = True
        conn.commit()
        return is_favorited
    finally:
        conn.close()


def is_favorited(book_id):
    """检查图书是否已收藏"""
    book = get_book_by_id(book_id)
    if not book:
        return False
    return book['favorited_at'] is not None


def _clean_text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def set_book_tags(book_id, tag_names):
    """用给定标签替换一本书的全部标签。"""
    if not isinstance(tag_names, list):
        raise ValueError('标签格式无效')
    cleaned = []
    seen = set()
    for name in tag_names:
        text = _clean_text(name)
        if not text or text in seen:
            continue
        if len(text) > 40:
            raise ValueError('标签不能超过 40 个字')
        seen.add(text)
        cleaned.append(text)

    conn = get_library_connection()
    try:
        conn.execute("DELETE FROM book_tags WHERE book_id = ?", (book_id,))
        for name in cleaned:
            conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
            tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()['id']
            conn.execute(
                "INSERT OR IGNORE INTO book_tags (book_id, tag_id) VALUES (?, ?)",
                (book_id, tag_id),
            )
        conn.execute("""
            DELETE FROM tags
            WHERE id NOT IN (SELECT tag_id FROM book_tags)
        """)
        conn.commit()
    finally:
        conn.close()


def get_all_tags():
    """获取仍在使用的标签及图书数量。"""
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT t.name AS name, COUNT(bt.book_id) AS count
            FROM tags t
            JOIN book_tags bt ON bt.tag_id = t.id
            GROUP BY t.id
            ORDER BY t.name
        """).fetchall()
        return [{'name': row['name'], 'count': row['count']} for row in rows]
    finally:
        conn.close()


def set_favorite(book_id, favorited):
    """按给定状态设置收藏，已是该状态时不改收藏时间。"""
    conn = get_library_connection()
    try:
        row = conn.execute("SELECT id FROM books WHERE id = ?", (book_id,)).fetchone()
        if not row:
            return None
        now = _now()
        if favorited:
            conn.execute("""
                UPDATE books
                SET favorited_at = COALESCE(favorited_at, ?), updated_at = ?
                WHERE id = ?
            """, (now, now, book_id))
        else:
            conn.execute("""
                UPDATE books
                SET favorited_at = NULL, updated_at = ?
                WHERE id = ?
            """, (now, book_id))
        conn.commit()
        return bool(favorited)
    finally:
        conn.close()


def update_book_metadata(book_id, fields, tags=None, favorited=None):
    """更新图书元数据、标签和收藏状态。"""
    if not get_book_by_id(book_id):
        return None

    updates = []
    params = []
    if 'title' in fields:
        title = _clean_text(fields.get('title'))
        if not title:
            raise ValueError('书名不能为空')
        updates.append('title = ?')
        params.append(title)

    for key in ('author', 'country', 'publisher', 'isbn', 'language', 'description'):
        if key not in fields:
            continue
        updates.append(f'{key} = ?')
        params.append(_clean_text(fields.get(key)))

    if 'year' in fields:
        year = fields.get('year')
        if year in ('', None):
            year = None
        else:
            try:
                year = int(year)
            except (TypeError, ValueError):
                raise ValueError('年代必须是数字')
            if year < 1 or year > 3000:
                raise ValueError('年代无效')
        updates.append('year = ?')
        params.append(year)

    if 'category' in fields:
        category = _clean_text(fields.get('category'))
        if category and category not in CATEGORIES:
            raise ValueError('分类必须是文学、金融、科技、历史或艺术')
        updates.append('category = ?')
        params.append(category)

    if updates:
        params.append(_now())
        params.append(book_id)
        conn = get_library_connection()
        try:
            conn.execute(
                f"UPDATE books SET {', '.join(updates)}, updated_at = ? WHERE id = ?",
                params,
            )
            conn.commit()
        finally:
            conn.close()

    if tags is not None:
        set_book_tags(book_id, tags)
    if favorited is not None:
        set_favorite(book_id, bool(favorited))
    return get_book_by_id(book_id)


def _like_pattern(query):
    escaped = (
        query.replace('\\', '\\\\')
        .replace('%', '\\%')
        .replace('_', '\\_')
    )
    return f'%{escaped}%'


SEARCH_SCOPES = {'title', 'author', 'category', 'tag', 'note', 'passage'}


def search_library(query, limit=40, scope=None):
    """搜索书名、作者、分类、标签和阅读笔记。不搜索正文。"""
    text = (query or '').strip()
    if not text:
        return []
    if scope and scope not in SEARCH_SCOPES:
        raise ValueError('不支持的搜索范围')
    if scope == 'passage':
        return []
    pattern = _like_pattern(text)
    needle = text.lower()
    results = []
    seen = set()

    def add_book(book, match, snippet=None):
        if book['id'] in seen or len(results) >= limit:
            return
        seen.add(book['id'])
        item = dict(book)
        item['match'] = match
        item['snippet'] = snippet
        results.append(item)

    conn = get_library_connection()
    try:
        if scope in (None, 'title', 'author', 'category'):
            field_sql = {
                'title': "title LIKE ? ESCAPE '\\'",
                'author': "IFNULL(author, '') LIKE ? ESCAPE '\\'",
                'category': "IFNULL(category, '') LIKE ? ESCAPE '\\'",
            }.get(scope, """
                title LIKE ? ESCAPE '\\'
                OR IFNULL(author, '') LIKE ? ESCAPE '\\'
                OR IFNULL(category, '') LIKE ? ESCAPE '\\'
            """)
            params = (pattern, limit) if scope else (pattern, pattern, pattern, limit)
            rows = conn.execute(f"""
                SELECT {BOOK_COLUMNS}
                FROM books
                WHERE {field_sql}
                ORDER BY title
                LIMIT ?
            """, params).fetchall()
            for book in _attach_tags(rows_to_dicts(rows)):
                if scope == 'title' or (scope is None and needle in (book.get('title') or '').lower()):
                    match = '书名'
                elif scope == 'author' or (scope is None and needle in (book.get('author') or '').lower()):
                    match = '作者'
                else:
                    match = '分类'
                add_book(book, match)

        if scope in (None, 'tag'):
            tag_rows = conn.execute(f"""
                SELECT books.id
                FROM books
                JOIN book_tags ON book_tags.book_id = books.id
                JOIN tags ON tags.id = book_tags.tag_id
                WHERE tags.name LIKE ? ESCAPE '\\'
                ORDER BY books.title
                LIMIT ?
            """, (pattern, limit)).fetchall()
            for row in tag_rows:
                book = get_book_by_id(row['id'])
                if book:
                    add_book(book, '标签')

        if scope in (None, 'note'):
            note_rows = conn.execute("""
                SELECT book_id, snippet FROM (
                    SELECT bookmarks.book_id AS book_id, bookmarks.note AS snippet, bookmarks.created_at AS created_at
                    FROM bookmarks
                    WHERE IFNULL(bookmarks.note, '') LIKE ? ESCAPE '\\'
                    UNION ALL
                    SELECT notes.book_id AS book_id,
                           CASE
                             WHEN IFNULL(notes.excerpt, '') LIKE ? ESCAPE '\\' THEN notes.excerpt
                             ELSE notes.content
                           END AS snippet,
                           notes.created_at AS created_at
                    FROM notes
                    WHERE IFNULL(notes.content, '') LIKE ? ESCAPE '\\'
                       OR IFNULL(notes.excerpt, '') LIKE ? ESCAPE '\\'
                )
                ORDER BY created_at DESC
                LIMIT ?
            """, (pattern, pattern, pattern, pattern, limit)).fetchall()
            for row in note_rows:
                book = get_book_by_id(row['book_id'])
                if book:
                    add_book(book, '笔记', row['snippet'])
    finally:
        conn.close()
    return results


def scan_books_directory(books_path, update_existing=False):
    """扫描图书目录，自动添加图书到数据库。

    同一文件内容（SHA-256）只保留一条记录。
    """
    if not os.path.exists(books_path):
        error_msg = f"图书目录不存在：{books_path}"
        print(error_msg)
        return {
            'added': 0,
            'updated': 0,
            'deleted': 0,
            'skipped_duplicates': 0,
            'total': 0,
            'error': error_msg,
        }

    added_count = 0
    updated_count = 0
    skipped_duplicates = 0

    conn = get_library_connection()
    try:
        existing_books = {}
        hashes = {}
        for row in conn.execute("SELECT id, file_path, file_size, file_hash FROM books"):
            path_key = normalize_path(row['file_path'])
            existing_books[path_key] = {
                'id': row['id'],
                'file_size': row['file_size'],
                'file_hash': row['file_hash'],
            }
            if row['file_hash']:
                hashes[row['file_hash']] = row['id']

        scanned_files = set()

        for root, _dirs, files in os.walk(books_path):
            for file in files:
                file_ext = os.path.splitext(file)[1].lower()
                if file_ext not in SUPPORTED_FORMATS:
                    continue
                file_path = normalize_path(os.path.join(root, file))
                scanned_files.add(file_path)

                try:
                    file_size = os.path.getsize(file_path)
                except OSError:
                    print(f"无法访问文件：{file_path}")
                    continue

                category = infer_category(file_path)
                existing = existing_books.get(file_path)

                if existing:
                    size_changed = existing['file_size'] != file_size
                    needs_hash = not existing['file_hash']
                    if update_existing and (size_changed or needs_hash):
                        try:
                            file_hash = file_sha256(file_path)
                        except OSError:
                            print(f"无法计算文件哈希：{file_path}")
                            continue
                        other_id = hashes.get(file_hash)
                        if other_id and other_id != existing['id']:
                            skipped_duplicates += 1
                            print(f"跳过重复图书：{os.path.basename(file_path)}")
                            continue
                        conn.execute("""
                            UPDATE books
                            SET file_size = ?, file_hash = ?, category = COALESCE(category, ?), updated_at = ?
                            WHERE id = ?
                        """, (file_size, file_hash, category, _now(), existing['id']))
                        hashes[file_hash] = existing['id']
                        existing['file_size'] = file_size
                        existing['file_hash'] = file_hash
                        updated_count += 1
                        print(f"已更新图书：{os.path.basename(file_path)}")
                    continue

                try:
                    file_hash = file_sha256(file_path)
                except OSError:
                    print(f"无法计算文件哈希：{file_path}")
                    continue

                if file_hash in hashes:
                    owner_id = hashes[file_hash]
                    owner_path = next(
                        (path for path, item in existing_books.items() if item['id'] == owner_id),
                        None,
                    )
                    if owner_path and owner_path not in scanned_files and not os.path.exists(owner_path):
                        conn.execute("""
                            UPDATE books
                            SET file_path = ?, file_size = ?, file_format = ?, updated_at = ?
                            WHERE id = ?
                        """, (file_path, file_size, file_ext[1:], _now(), owner_id))
                        existing_books.pop(owner_path, None)
                        existing_books[file_path] = {
                            'id': owner_id,
                            'file_size': file_size,
                            'file_hash': file_hash,
                        }
                        updated_count += 1
                        print(f"已更新图书路径：{os.path.basename(file_path)}")
                        continue
                    skipped_duplicates += 1
                    print(f"跳过重复图书：{os.path.basename(file_path)}")
                    continue

                title = os.path.splitext(file)[0]
                now = _now()
                cursor = conn.execute("""
                    INSERT INTO books (
                        title, file_path, file_format, file_hash, file_size,
                        category, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (title, file_path, file_ext[1:], file_hash, file_size, category, now, now))
                hashes[file_hash] = cursor.lastrowid
                existing_books[file_path] = {
                    'id': cursor.lastrowid,
                    'file_size': file_size,
                    'file_hash': file_hash,
                }
                added_count += 1
                print(f"已添加图书：{title}")

        deleted_count = 0
        for file_path, existing in list(existing_books.items()):
            if file_path in scanned_files:
                continue
            if not os.path.exists(file_path):
                from backend.models.text_index_model import remove_book_index
                remove_book_index(existing['id'], conn)
                conn.execute("DELETE FROM books WHERE id = ?", (existing['id'],))
                deleted_count += 1
                print(f"已删除不存在的图书：{os.path.basename(file_path)}")

        conn.commit()
    finally:
        conn.close()

    result = {
        'added': added_count,
        'updated': updated_count,
        'deleted': deleted_count,
        'skipped_duplicates': skipped_duplicates,
        'total': added_count + updated_count + deleted_count,
    }
    print(
        f"扫描完成：新增 {added_count} 本，更新 {updated_count} 本，"
        f"删除 {deleted_count} 本，跳过重复 {skipped_duplicates} 本"
    )
    return result


def import_book_file(source_path, books_path, original_name=None, category=None):
    """把一份文件复制进图书目录并入库。内容重复时不新增记录。"""
    if not os.path.isfile(source_path):
        raise FileNotFoundError('导入文件不存在')

    filename = safe_filename(original_name or os.path.basename(source_path))
    file_ext = os.path.splitext(filename)[1].lower()
    if file_ext not in SUPPORTED_FORMATS:
        raise ValueError(f'不支持的文件格式：{file_ext or "未知"}')

    os.makedirs(books_path, exist_ok=True)
    file_hash = file_sha256(source_path)
    existing = get_book_by_hash(file_hash)
    if existing:
        return {
            'duplicate': True,
            'book': existing,
            'message': f'图书已存在：{existing["title"]}',
        }

    destination = os.path.join(books_path, filename)
    stem, ext = os.path.splitext(filename)
    suffix = 2
    while os.path.exists(destination):
        destination = os.path.join(books_path, f'{stem} ({suffix}){ext}')
        suffix += 1

    shutil.copy2(source_path, destination)
    title = os.path.splitext(os.path.basename(destination))[0]
    book_id = add_book(
        title=title,
        file_path=destination,
        file_format=file_ext[1:],
        category=category or infer_category(destination),
        file_size=os.path.getsize(destination),
        file_hash=file_hash,
    )
    return {
        'duplicate': False,
        'book': get_book_by_id(book_id),
        'message': f'已导入：{title}',
    }
