"""第一阶段第一步：扫描、导入、删除、去重，以及重启后记录仍在。"""
import os
import shutil
import tempfile
import time
import unittest

from backend.config import Config
from backend.models.book_model import (
    search_library,
    delete_book,
    get_all_books,
    get_all_tags,
    get_book_by_id,
    get_books_by_category,
    get_categories,
    get_favorited_books,
    import_book_file,
    scan_books_directory,
    update_book_metadata,
)
from backend.models.bookmark_model import add_bookmark, get_bookmarks_by_book, list_bookmark_excerpts
from backend.models.library_db import get_library_connection, init_library_database
from backend.models.note_model import add_note, delete_note, get_notes_by_book
from backend.models.progress_model import (
    add_reading_seconds,
    get_reading_progress,
    list_recent_reading,
    reading_stats,
    save_reading_progress,
)


class LibraryPhase1Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.books_dir = os.path.join(self.temp_dir, 'books')
        os.makedirs(self.books_dir)
        self.db_path = os.path.join(self.temp_dir, 'library.sqlite')
        self.original_db = Config.LIBRARY_DB_PATH
        Config.LIBRARY_DB_PATH = self.db_path
        init_library_database()

    def tearDown(self):
        Config.LIBRARY_DB_PATH = self.original_db
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _write(self, name, content):
        path = os.path.join(self.books_dir, name)
        with open(path, 'wb') as handle:
            handle.write(content)
        return path

    def test_scan_dedup_delete_and_restart(self):
        self._write('第一本.pdf', b'same-bytes')
        duplicate_dir = os.path.join(self.books_dir, 'copies')
        os.makedirs(duplicate_dir)
        with open(os.path.join(duplicate_dir, '第一本-副本.pdf'), 'wb') as handle:
            handle.write(b'same-bytes')
        self._write('第二本.epub', b'other-bytes')

        result = scan_books_directory(self.books_dir)
        self.assertEqual(result['added'], 2)
        self.assertEqual(result['skipped_duplicates'], 1)
        self.assertEqual(len(get_all_books()), 2)

        first = next(book for book in get_all_books() if book['title'] == '第一本')
        second = next(book for book in get_all_books() if book['title'] == '第二本')
        add_bookmark(first['id'], page_number=3, note='重启后还在')

        os.remove(first['file_path'])
        updated = scan_books_directory(self.books_dir, update_existing=True)
        self.assertEqual(updated['deleted'], 0)
        kept = get_book_by_id(first['id'])
        self.assertIsNotNone(kept)
        self.assertTrue(kept['file_path'].endswith('第一本-副本.pdf'))
        self.assertEqual(get_bookmarks_by_book(first['id'])[0]['note'], '重启后还在')

        os.remove(second['file_path'])
        deleted = scan_books_directory(self.books_dir, update_existing=True)
        self.assertEqual(deleted['deleted'], 1)
        self.assertIsNone(get_book_by_id(second['id']))

        # 关闭连接后重新打开，模拟应用重启
        conn = get_library_connection()
        conn.close()
        reopened = get_all_books()
        self.assertEqual(len(reopened), 1)
        self.assertEqual(reopened[0]['id'], first['id'])
        self.assertEqual(get_bookmarks_by_book(first['id'])[0]['note'], '重启后还在')

    def test_import_skips_duplicate_content(self):
        source = os.path.join(self.temp_dir, '待导入.pdf')
        with open(source, 'wb') as handle:
            handle.write(b'import-me')

        first = import_book_file(source, self.books_dir, original_name='炒股养家心法.pdf')
        self.assertFalse(first['duplicate'])
        self.assertEqual(first['book']['title'], '炒股养家心法')

        second = import_book_file(source, self.books_dir, original_name='另一份.pdf')
        self.assertTrue(second['duplicate'])
        self.assertEqual(second['book']['id'], first['book']['id'])
        self.assertEqual(len(get_all_books()), 1)

        delete_book(first['book']['id'])
        self.assertEqual(get_bookmarks_by_book(first['book']['id']), [])
        self.assertEqual(get_all_books(), [])

    def test_metadata_tags_and_favorite_persist(self):
        self._write('资料.pdf', b'metadata')
        scan_books_directory(self.books_dir)
        book = get_all_books()[0]

        updated = update_book_metadata(book['id'], {
            'title': '炒股养家心法',
            'author': '整理',
            'category': '金融',
            'year': '2020',
            'publisher': '示例出版社',
            'isbn': '9780000000000',
            'language': '中文',
            'description': '阅读重点',
            'country': '中国',
        }, tags=['心理', '交易', '交易'], favorited=True)

        self.assertEqual(updated['title'], '炒股养家心法')
        self.assertEqual(updated['year'], 2020)
        self.assertEqual(sorted(updated['tags']), ['交易', '心理'])
        self.assertIsNotNone(updated['favorited_at'])
        self.assertEqual(get_categories()['金融'], 1)
        self.assertEqual(get_categories()['收藏'], 1)
        self.assertEqual(len(get_books_by_category('金融')), 1)
        self.assertEqual(len(get_favorited_books()), 1)

        connection = get_library_connection()
        connection.close()
        restored = get_book_by_id(book['id'])
        self.assertEqual(restored['publisher'], '示例出版社')
        self.assertEqual(restored['description'], '阅读重点')
        self.assertEqual(sorted(restored['tags']), ['交易', '心理'])
        self.assertIsNotNone(restored['favorited_at'])

        trimmed = update_book_metadata(book['id'], {}, tags=['交易'], favorited=False)
        self.assertEqual(trimmed['tags'], ['交易'])
        self.assertIsNone(trimmed['favorited_at'])
        self.assertEqual(get_all_tags(), [{'name': '交易', 'count': 1}])
        self.assertEqual(get_categories()['收藏'], 0)

        with self.assertRaises(ValueError):
            update_book_metadata(book['id'], {'category': '其他'})

    def test_reading_progress_survives_restart(self):
        self._write('pdf进度.pdf', b'progress')
        self._write('epub进度.epub', b'epub-progress')
        scan_books_directory(self.books_dir)
        books = {book['title']: book for book in get_all_books()}

        pdf = save_reading_progress(books['pdf进度']['id'], {
            'format': 'pdf',
            'page': 9,
            'page_count': 202,
            'chapter': '资金管理',
            'percent': 9 / 202,
        })
        epub = save_reading_progress(books['epub进度']['id'], {
            'format': 'epub',
            'cfi': 'epubcfi(/6/4!/4/2/1:0)',
            'chapter': '第一章',
            'percent': 0.18,
        })
        self.assertEqual(pdf['page'], 9)
        self.assertEqual(pdf['chapter'], '资金管理')
        self.assertEqual(epub['cfi'], 'epubcfi(/6/4!/4/2/1:0)')
        self.assertEqual(epub['chapter'], '第一章')

        connection = get_library_connection()
        connection.close()
        restored_pdf = get_reading_progress(books['pdf进度']['id'])
        restored_epub = get_reading_progress(books['epub进度']['id'])
        self.assertEqual(restored_pdf['page'], 9)
        self.assertEqual(restored_pdf['page_count'], 202)
        self.assertEqual(restored_pdf['chapter'], '资金管理')
        self.assertTrue(restored_pdf['updated_at'])
        self.assertEqual(restored_epub['format'], 'epub')
        self.assertEqual(restored_epub['chapter'], '第一章')
        self.assertGreater(restored_pdf['updated_at_ms'], 0)

        moved = save_reading_progress(books['pdf进度']['id'], {
            'format': 'pdf',
            'page': 20,
            'page_count': 202,
            'percent': 20 / 202,
        })
        self.assertEqual(moved['page'], 20)
        self.assertEqual(get_reading_progress(books['pdf进度']['id'])['page'], 20)

        delete_book(books['pdf进度']['id'])
        self.assertIsNone(get_reading_progress(books['pdf进度']['id']))

    def test_restart_restores_progress_bookmarks_notes_and_home(self):
        self._write('重启验收.pdf', b'restart-book')
        scan_books_directory(self.books_dir)
        book = get_all_books()[0]
        save_reading_progress(book['id'], {
            'format': 'pdf',
            'page': 9,
            'page_count': 80,
            'chapter': '资金管理\x00',
            'percent': 9 / 80,
        })
        add_bookmark(book['id'], page_number=9, chapter='资金管理\x00', position='9')
        add_note(
            book['id'],
            content='单笔亏损不超过总资金的2%',
            excerpt='资金管理原则',
            page_number=9,
            chapter='资金管理',
            position='9',
        )
        add_reading_seconds(book['id'], 20)

        init_library_database()
        connection = get_library_connection()
        connection.close()

        restored = get_reading_progress(book['id'])
        self.assertEqual(restored['page'], 9)
        self.assertEqual(restored['chapter'], '资金管理')
        self.assertTrue(restored['updated_at'])
        self.assertEqual(get_bookmarks_by_book(book['id'])[0]['page_number'], 9)
        self.assertEqual(get_notes_by_book(book['id'])[0]['excerpt'], '资金管理原则')
        self.assertEqual(list_recent_reading()[0]['title'], '重启验收')
        stats = reading_stats()
        self.assertEqual(stats['reading_count'], 1)
        self.assertEqual(stats['reading_seconds'], 20)

        delete_book(book['id'])
        self.assertEqual(get_notes_by_book(book['id']), [])
        self.assertEqual(get_bookmarks_by_book(book['id']), [])

    def test_home_lists_recent_reading_and_bookmarks(self):
        self._write('先读.pdf', b'first-book')
        self._write('后读.epub', b'second-book')
        scan_books_directory(self.books_dir)
        books = {book['title']: book for book in get_all_books()}

        save_reading_progress(books['先读']['id'], {
            'format': 'pdf',
            'page': 4,
            'page_count': 80,
            'percent': 0.05,
        })
        time.sleep(0.02)
        save_reading_progress(books['后读']['id'], {
            'format': 'epub',
            'cfi': 'epubcfi(/6/2)',
            'percent': 0.5,
        })
        add_bookmark(books['先读']['id'], page_number=4, note='这一段要回看')

        recent = list_recent_reading()
        self.assertEqual([item['title'] for item in recent], ['后读', '先读'])
        self.assertEqual(recent[1]['page'], 4)
        self.assertEqual(recent[1]['page_count'], 80)

        excerpts = list_bookmark_excerpts()
        self.assertEqual(excerpts[0]['book_title'], '先读')
        self.assertEqual(excerpts[0]['note'], '这一段要回看')
        self.assertEqual(excerpts[0]['page_number'], 4)

        connection = get_library_connection()
        connection.close()
        self.assertEqual(list_recent_reading()[0]['title'], '后读')

    def test_search_and_reading_time(self):
        self._write('交易心理.pdf', b'search-book')
        scan_books_directory(self.books_dir)
        book = get_all_books()[0]
        update_book_metadata(book['id'], {
            'author': '整理',
            'category': '金融',
        }, tags=['心态'], favorited=True)
        add_bookmark(book['id'], note='仓位管理要回看')

        self.assertEqual(search_library('交易')[0]['match'], '书名')
        self.assertEqual(search_library('整理')[0]['match'], '作者')
        self.assertEqual(search_library('金融')[0]['match'], '分类')
        self.assertEqual(search_library('心态')[0]['match'], '标签')
        note_hit = search_library('仓位')[0]
        self.assertEqual(note_hit['match'], '笔记')
        self.assertIn('仓位', note_hit['snippet'])
        self.assertEqual(search_library('交易', scope='title')[0]['match'], '书名')
        self.assertEqual(search_library('整理', scope='title'), [])
        self.assertEqual(search_library('整理', scope='author')[0]['match'], '作者')
        self.assertEqual(search_library('金融', scope='category')[0]['match'], '分类')
        self.assertEqual(search_library('心态', scope='tag')[0]['match'], '标签')
        self.assertEqual(search_library('仓位', scope='note')[0]['match'], '笔记')
        self.assertEqual(search_library('交易', scope='passage'), [])

        self.assertEqual(add_reading_seconds(book['id'], 30), 30)
        self.assertEqual(add_reading_seconds(book['id'], 15), 45)
        stats = reading_stats()
        self.assertEqual(stats['favorite_count'], 1)
        self.assertEqual(stats['reading_seconds'], 45)
        self.assertEqual(stats['reading_count'], 1)

    def test_bookmarks_and_notes_are_separate(self):
        self._write('炒股养家心法.pdf', b'notes-book')
        scan_books_directory(self.books_dir)
        book = get_all_books()[0]
        bookmark = add_bookmark(book['id'], page_number=9, chapter='资金管理', position='9')
        note = add_note(
            book['id'],
            content='单笔亏损不超过总资金的2%',
            excerpt='资金管理原则',
            page_number=9,
            chapter='资金管理',
            position='9',
        )

        self.assertEqual(bookmark['page_number'], 9)
        self.assertIsNone(bookmark['note'])
        self.assertEqual(get_bookmarks_by_book(book['id'])[0]['chapter'], '资金管理')
        saved_notes = get_notes_by_book(book['id'])
        self.assertEqual(len(saved_notes), 1)
        self.assertEqual(saved_notes[0]['excerpt'], '资金管理原则')
        self.assertEqual(saved_notes[0]['content'], '单笔亏损不超过总资金的2%')

        excerpt_hit = search_library('资金管理原则')[0]
        self.assertEqual(excerpt_hit['match'], '笔记')
        understanding_hit = search_library('总资金')[0]
        self.assertEqual(understanding_hit['match'], '笔记')

        init_library_database()
        self.assertEqual(get_notes_by_book(book['id'])[0]['id'], note['id'])
        self.assertTrue(delete_note(note['id']))
        self.assertEqual(get_notes_by_book(book['id']), [])
        self.assertEqual(len(get_bookmarks_by_book(book['id'])), 1)


if __name__ == '__main__':
    unittest.main()
