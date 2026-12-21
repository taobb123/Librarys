"""
图书模块的本地 SQLite 数据库。
元数据、书签、阅读进度都保存在这里，应用重启后可以恢复。
"""
import os
import sqlite3
from datetime import datetime

from backend.config import Config


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def get_library_connection():
    """获取图书库连接。每次调用都读取当前配置，便于测试切换数据库文件。"""
    db_path = Config.LIBRARY_DB_PATH
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA journal_mode = WAL')
    conn.execute('PRAGMA busy_timeout = 8000')
    return conn


def clean_label(value, limit=300):
    """去掉章节名里的空字符和首尾空白。"""
    if value is None:
        return None
    text = str(value).replace('\x00', '').strip()
    if not text:
        return None
    return text[:limit]


def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


def rows_to_dicts(rows):
    return [dict(row) for row in rows]


def init_library_database():
    """创建图书、标签、书签和阅读进度表。"""
    conn = get_library_connection()
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                file_path TEXT NOT NULL UNIQUE,
                file_format TEXT,
                file_hash TEXT,
                file_size INTEGER,
                author TEXT,
                country TEXT,
                year INTEGER,
                publisher TEXT,
                isbn TEXT,
                language TEXT,
                description TEXT,
                category TEXT,
                cover_path TEXT,
                favorited_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_books_category ON books(category);
            CREATE INDEX IF NOT EXISTS idx_books_author ON books(author);
            CREATE INDEX IF NOT EXISTS idx_books_favorited_at ON books(favorited_at);
            CREATE INDEX IF NOT EXISTS idx_books_file_hash ON books(file_hash);

            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS book_tags (
                book_id INTEGER NOT NULL,
                tag_id INTEGER NOT NULL,
                PRIMARY KEY (book_id, tag_id),
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
                FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS bookmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                page_number INTEGER,
                position TEXT,
                chapter TEXT,
                note TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                page_number INTEGER,
                chapter TEXT,
                position TEXT,
                excerpt TEXT,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_notes_book_id ON notes(book_id);

            CREATE INDEX IF NOT EXISTS idx_bookmarks_book_id ON bookmarks(book_id);

            CREATE TABLE IF NOT EXISTS book_text_index (
                book_id INTEGER PRIMARY KEY,
                file_hash TEXT,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                indexed_at TEXT NOT NULL,
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS book_text_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                page_number INTEGER,
                chapter TEXT,
                position TEXT,
                content TEXT NOT NULL,
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_book_text_chunks_book_id ON book_text_chunks(book_id);

            CREATE VIRTUAL TABLE IF NOT EXISTS book_text_fts USING fts5(
                content,
                chapter,
                book_id UNINDEXED,
                chunk_id UNINDEXED,
                page_number UNINDEXED,
                position UNINDEXED,
                tokenize = 'unicode61'
            );

            CREATE TABLE IF NOT EXISTS reading_progress (
                book_id INTEGER PRIMARY KEY,
                format TEXT,
                page INTEGER,
                page_count INTEGER,
                cfi TEXT,
                scroll_top REAL,
                scroll_ratio REAL,
                percent REAL,
                chapter TEXT,
                reading_seconds INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                updated_at_ms INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
            );
        """)
        columns = {
            row['name']
            for row in conn.execute('PRAGMA table_info(reading_progress)')
        }
        if 'updated_at_ms' not in columns:
            conn.execute('ALTER TABLE reading_progress ADD COLUMN updated_at_ms INTEGER NOT NULL DEFAULT 0')
        if 'reading_seconds' not in columns:
            conn.execute('ALTER TABLE reading_progress ADD COLUMN reading_seconds INTEGER NOT NULL DEFAULT 0')
        if 'chapter' not in columns:
            conn.execute('ALTER TABLE reading_progress ADD COLUMN chapter TEXT')
        bookmark_columns = {
            row['name']
            for row in conn.execute('PRAGMA table_info(bookmarks)')
        }
        if 'chapter' not in bookmark_columns:
            conn.execute('ALTER TABLE bookmarks ADD COLUMN chapter TEXT')
        for table, key in (
            ('reading_progress', 'book_id'),
            ('bookmarks', 'id'),
            ('notes', 'id'),
        ):
            rows = conn.execute(
                f"SELECT {key} AS row_id, chapter FROM {table} WHERE chapter IS NOT NULL"
            ).fetchall()
            for row in rows:
                cleaned = clean_label(row['chapter'])
                if cleaned != row['chapter']:
                    conn.execute(
                        f"UPDATE {table} SET chapter = ? WHERE {key} = ?",
                        (cleaned, row['row_id']),
                    )
        conn.execute("""
            INSERT INTO notes (
                book_id, page_number, chapter, position, excerpt, content, created_at, updated_at
            )
            SELECT book_id, page_number, chapter, position, NULL, note, created_at, updated_at
            FROM bookmarks
            WHERE note IS NOT NULL AND TRIM(note) != ''
              AND NOT EXISTS (
                SELECT 1 FROM notes
                WHERE notes.book_id = bookmarks.book_id
                  AND notes.content = bookmarks.note
                  AND notes.created_at = bookmarks.created_at
              )
        """)
        conn.execute("DELETE FROM book_text_chunks WHERE book_id NOT IN (SELECT id FROM books)")
        conn.execute("DELETE FROM book_text_index WHERE book_id NOT IN (SELECT id FROM books)")
        conn.execute("DELETE FROM book_text_fts WHERE book_id NOT IN (SELECT id FROM books)")
        conn.commit()
    finally:
        conn.close()


def migrate_books_from_mysql_if_empty():
    """SQLite 还没有图书时，尽量把旧 MySQL 里的图书和书签迁过来。"""
    conn = get_library_connection()
    try:
        count = conn.execute('SELECT COUNT(*) AS n FROM books').fetchone()['n']
    finally:
        conn.close()
    if count:
        return {'migrated_books': 0, 'migrated_bookmarks': 0, 'skipped': True}

    try:
        from backend.models.db import get_db_connection
        mysql = get_db_connection()
    except Exception as exc:
        print(f'未从 MySQL 迁移图书数据：{exc}')
        return {'migrated_books': 0, 'migrated_bookmarks': 0, 'error': str(exc)}

    migrated_books = 0
    migrated_bookmarks = 0
    try:
        with mysql.cursor() as cursor:
            cursor.execute("""
                SELECT id, title, file_path, file_format, author, country, year,
                       category, file_size, favorited_at, created_at, updated_at
                FROM books
            """)
            books = cursor.fetchall()
            cursor.execute("""
                SELECT id, book_id, page_number, position, note, created_at, updated_at
                FROM bookmarks
            """)
            bookmarks = cursor.fetchall()
    except Exception as exc:
        print(f'读取 MySQL 图书数据失败：{exc}')
        return {'migrated_books': 0, 'migrated_bookmarks': 0, 'error': str(exc)}
    finally:
        mysql.close()

    def as_text(value):
        if value is None:
            return None
        if hasattr(value, 'strftime'):
            return value.strftime('%Y-%m-%d %H:%M:%S')
        return str(value)

    conn = get_library_connection()
    try:
        id_map = {}
        for book in books:
            cursor = conn.execute("""
                INSERT INTO books (
                    title, file_path, file_format, file_size, author, country, year,
                    category, favorited_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                book.get('title') or os.path.splitext(os.path.basename(book.get('file_path') or ''))[0],
                book.get('file_path'),
                book.get('file_format'),
                book.get('file_size'),
                book.get('author'),
                book.get('country'),
                book.get('year'),
                book.get('category'),
                as_text(book.get('favorited_at')),
                as_text(book.get('created_at')) or _now(),
                as_text(book.get('updated_at')) or _now(),
            ))
            id_map[book['id']] = cursor.lastrowid
            migrated_books += 1

        for bookmark in bookmarks:
            new_book_id = id_map.get(bookmark.get('book_id'))
            if not new_book_id:
                continue
            conn.execute("""
                INSERT INTO bookmarks (
                    book_id, page_number, position, note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                new_book_id,
                bookmark.get('page_number'),
                bookmark.get('position'),
                bookmark.get('note'),
                as_text(bookmark.get('created_at')) or _now(),
                as_text(bookmark.get('updated_at')) or _now(),
            ))
            migrated_bookmarks += 1
        conn.commit()
    except Exception as exc:
        conn.rollback()
        print(f'写入 SQLite 迁移数据失败：{exc}')
        return {'migrated_books': 0, 'migrated_bookmarks': 0, 'error': str(exc)}
    finally:
        conn.close()

    print(f'已从 MySQL 迁移 {migrated_books} 本图书、{migrated_bookmarks} 条书签')
    return {'migrated_books': migrated_books, 'migrated_bookmarks': migrated_bookmarks}
