"""
阅读笔记。笔记保存摘录和自己的理解，与用于定位的书签分开。
"""
from datetime import datetime

from backend.models.library_db import clean_label, get_library_connection, row_to_dict, rows_to_dicts


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def add_note(book_id, content, excerpt=None, page_number=None, chapter=None, position=None):
    text = (content or '').strip()
    if not text:
        raise ValueError('笔记内容不能为空')
    now = _now()
    conn = get_library_connection()
    try:
        exists = conn.execute('SELECT id FROM books WHERE id = ?', (book_id,)).fetchone()
        if not exists:
            return None
        cursor = conn.execute("""
            INSERT INTO notes (
                book_id, page_number, chapter, position, excerpt, content, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            book_id,
            page_number,
            clean_label(chapter),
            (position or '').strip() or None,
            (excerpt or '').strip() or None,
            text,
            now,
            now,
        ))
        note_id = cursor.lastrowid
        conn.commit()
        row = conn.execute("""
            SELECT id, book_id, page_number, chapter, position, excerpt, content, created_at
            FROM notes WHERE id = ?
        """, (note_id,)).fetchone()
        note = row_to_dict(row)
        if note:
            note['chapter'] = clean_label(note.get('chapter'))
        return note
    finally:
        conn.close()


def get_notes_by_book(book_id):
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT id, book_id, page_number, chapter, position, excerpt, content, created_at
            FROM notes
            WHERE book_id = ?
            ORDER BY created_at DESC, id DESC
        """, (book_id,)).fetchall()
        notes = rows_to_dicts(rows)
        for note in notes:
            note['chapter'] = clean_label(note.get('chapter'))
        return notes
    finally:
        conn.close()


def delete_note(note_id):
    conn = get_library_connection()
    try:
        cursor = conn.execute('DELETE FROM notes WHERE id = ?', (note_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()
