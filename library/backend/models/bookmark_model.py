"""
书签数据模型（SQLite）
"""
from datetime import datetime

from backend.models.library_db import clean_label, get_library_connection, row_to_dict, rows_to_dicts


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def add_bookmark(book_id, page_number=None, position=None, note=None, chapter=None):
    """添加书签，返回完整的书签对象。书签只负责定位。"""
    now = _now()
    conn = get_library_connection()
    try:
        cursor = conn.execute("""
            INSERT INTO bookmarks (book_id, page_number, position, chapter, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (book_id, page_number, position, clean_label(chapter), note, now, now))
        bookmark_id = cursor.lastrowid
        conn.commit()
        bookmark = conn.execute("""
            SELECT id, book_id, page_number, position, chapter, note, created_at
            FROM bookmarks
            WHERE id = ?
        """, (bookmark_id,)).fetchone()
        saved = row_to_dict(bookmark)
        if saved:
            saved['chapter'] = clean_label(saved.get('chapter'))
        return saved
    finally:
        conn.close()


def get_bookmarks_by_book(book_id):
    """获取指定图书的所有书签"""
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT id, book_id, page_number, position, chapter, note, created_at
            FROM bookmarks
            WHERE book_id = ?
            ORDER BY created_at DESC, id DESC
        """, (book_id,)).fetchall()
        bookmarks = rows_to_dicts(rows)
        for bookmark in bookmarks:
            bookmark['chapter'] = clean_label(bookmark.get('chapter'))
        return bookmarks
    finally:
        conn.close()


def update_bookmark(bookmark_id, page_number=None, position=None, note=None):
    """更新书签"""
    conn = get_library_connection()
    try:
        updates = []
        params = []

        if page_number is not None:
            updates.append("page_number = ?")
            params.append(page_number)
        if position is not None:
            updates.append("position = ?")
            params.append(position)
        if note is not None:
            updates.append("note = ?")
            params.append(note)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(_now())
        params.append(bookmark_id)
        cursor = conn.execute(f"""
            UPDATE bookmarks
            SET {', '.join(updates)}
            WHERE id = ?
        """, params)
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def list_bookmark_excerpts(limit=20):
    """跨书籍列出最近的书签摘录。"""
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT bm.id, bm.book_id, bm.page_number, bm.position, bm.note, bm.created_at,
                   b.title AS book_title, b.author AS book_author
            FROM bookmarks bm
            JOIN books b ON b.id = bm.book_id
            ORDER BY bm.created_at DESC, bm.id DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return rows_to_dicts(rows)
    finally:
        conn.close()


def delete_bookmark(bookmark_id):
    """删除书签"""
    conn = get_library_connection()
    try:
        cursor = conn.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()
