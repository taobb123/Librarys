"""
阅读进度数据模型。进度保存在 SQLite，应用重启后可以恢复。
"""
import time
from datetime import datetime

from backend.models.library_db import clean_label, get_library_connection, row_to_dict, rows_to_dicts

FORMATS = {'pdf', 'epub', 'text'}


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _now_ms():
    return int(time.time() * 1000)


def _optional_int(value, label):
    if value in (None, ''):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}必须是数字')


def _optional_float(value, label):
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}必须是数字')


def get_reading_progress(book_id):
    conn = get_library_connection()
    try:
        row = conn.execute("""
            SELECT book_id, format, page, page_count, cfi, chapter, scroll_top, scroll_ratio,
                   percent, updated_at, updated_at_ms
            FROM reading_progress
            WHERE book_id = ?
        """, (book_id,)).fetchone()
        data = row_to_dict(row)
        if data and data.get('chapter'):
            data['chapter'] = clean_label(data['chapter'])
        return data
    finally:
        conn.close()


def save_reading_progress(book_id, data):
    """保存一本书的阅读位置。同一本书只保留最新一条。"""
    if not isinstance(data, dict):
        raise ValueError('进度数据无效')
    file_format = str(data.get('format') or '').strip().lower()
    if file_format not in FORMATS:
        raise ValueError('阅读格式无效')

    page = _optional_int(data.get('page'), '页码')
    page_count = _optional_int(
        data.get('page_count', data.get('pageCount')),
        '总页数',
    )
    if page is not None and page < 1:
        raise ValueError('页码无效')
    if page_count is not None and page_count < 1:
        raise ValueError('总页数无效')
    if page is not None and page_count is not None and page > page_count:
        page = page_count

    cfi = data.get('cfi')
    if cfi is not None:
        cfi = str(cfi).strip() or None
        if cfi and len(cfi) > 1000:
            raise ValueError('位置信息过长')
    chapter = clean_label(data.get('chapter'))

    scroll_top = _optional_float(data.get('scroll_top', data.get('scrollTop')), '滚动位置')
    scroll_ratio = _optional_float(data.get('scroll_ratio', data.get('scrollRatio')), '滚动比例')
    percent = _optional_float(data.get('percent'), '阅读百分比')
    if scroll_ratio is not None:
        scroll_ratio = min(1, max(0, scroll_ratio))
    if percent is not None:
        if percent > 1:
            percent = percent / 100
        percent = min(1, max(0, percent))

    now = _now()
    now_ms = _now_ms()
    conn = get_library_connection()
    try:
        exists = conn.execute('SELECT id FROM books WHERE id = ?', (book_id,)).fetchone()
        if not exists:
            return None
        conn.execute("""
            INSERT INTO reading_progress (
                book_id, format, page, page_count, cfi, chapter, scroll_top, scroll_ratio,
                percent, updated_at, updated_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(book_id) DO UPDATE SET
                format = excluded.format,
                page = excluded.page,
                page_count = excluded.page_count,
                cfi = excluded.cfi,
                chapter = excluded.chapter,
                scroll_top = excluded.scroll_top,
                scroll_ratio = excluded.scroll_ratio,
                percent = excluded.percent,
                updated_at = excluded.updated_at,
                updated_at_ms = excluded.updated_at_ms
        """, (
            book_id, file_format, page, page_count, cfi, chapter, scroll_top, scroll_ratio,
            percent, now, now_ms,
        ))
        conn.commit()
    finally:
        conn.close()
    return get_reading_progress(book_id)


def list_recent_reading(limit=8):
    """按最近阅读时间返回图书和进度。"""
    conn = get_library_connection()
    try:
        rows = conn.execute("""
            SELECT b.id, b.title, b.author, b.category, b.file_format,
                   p.format AS progress_format, p.page, p.page_count, p.percent,
                   p.cfi, p.updated_at
            FROM reading_progress p
            JOIN books b ON b.id = p.book_id
            ORDER BY p.updated_at_ms DESC, p.book_id DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return rows_to_dicts(rows)
    finally:
        conn.close()


def add_reading_seconds(book_id, seconds):
    """累加一本书的阅读时长。没有进度记录时先建一条。"""
    try:
        seconds = int(seconds)
    except (TypeError, ValueError):
        raise ValueError('阅读时长必须是数字')
    if seconds < 1 or seconds > 120:
        raise ValueError('单次阅读时长无效')

    conn = get_library_connection()
    try:
        book = conn.execute(
            'SELECT id, file_format FROM books WHERE id = ?',
            (book_id,),
        ).fetchone()
        if not book:
            return None
        file_format = (book['file_format'] or 'pdf').lower()
        if file_format not in FORMATS:
            file_format = 'text'
        now = _now()
        conn.execute("""
            INSERT INTO reading_progress (
                book_id, format, reading_seconds, updated_at, updated_at_ms
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(book_id) DO UPDATE SET
                reading_seconds = reading_seconds + excluded.reading_seconds
        """, (book_id, file_format, seconds, now, _now_ms()))
        conn.commit()
        row = conn.execute(
            'SELECT reading_seconds FROM reading_progress WHERE book_id = ?',
            (book_id,),
        ).fetchone()
        return row['reading_seconds']
    finally:
        conn.close()


def reading_stats():
    """首页统计：收藏、正在阅读、累计阅读时长。"""
    conn = get_library_connection()
    try:
        favorites = conn.execute(
            'SELECT COUNT(*) AS n FROM books WHERE favorited_at IS NOT NULL'
        ).fetchone()['n']
        reading = conn.execute("""
            SELECT COUNT(*) AS n FROM reading_progress
            WHERE percent IS NULL OR percent < 0.99
        """).fetchone()['n']
        seconds = conn.execute(
            'SELECT COALESCE(SUM(reading_seconds), 0) AS n FROM reading_progress'
        ).fetchone()['n']
        return {
            'favorite_count': favorites,
            'reading_count': reading,
            'reading_seconds': seconds,
        }
    finally:
        conn.close()


def delete_reading_progress(book_id):
    conn = get_library_connection()
    try:
        cursor = conn.execute('DELETE FROM reading_progress WHERE book_id = ?', (book_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()
