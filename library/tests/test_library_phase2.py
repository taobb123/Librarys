"""第二阶段：正文全文搜索，并能从原文找到摘录和笔记。"""
import os
import shutil
import tempfile
import unittest

from backend.config import Config
from backend.models.book_model import get_all_books, scan_books_directory
from backend.models.library_db import get_library_connection, init_library_database
from backend.models.note_model import add_note
from backend.models.text_index_model import (
    index_book,
    search_notes,
    search_passages,
    stop_background_index,
)


def write_text_pdf(path, text):
    content = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET"
    objects = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(content)} >> stream\n{content}\nendstream endobj\n",
        "5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    body = "%PDF-1.4\n"
    offsets = [0]
    for obj in objects:
        offsets.append(len(body))
        body += obj
    xref = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    for offset in offsets[1:]:
        body += f"{offset:010d} 00000 n \n"
    body += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    with open(path, 'wb') as handle:
        handle.write(body.encode('latin-1'))


class LibraryPhase2Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.books_dir = os.path.join(self.temp_dir, 'books')
        os.makedirs(self.books_dir)
        self.db_path = os.path.join(self.temp_dir, 'library.sqlite')
        self.original_db = Config.LIBRARY_DB_PATH
        Config.LIBRARY_DB_PATH = self.db_path
        init_library_database()

    def tearDown(self):
        stop_background_index()
        Config.LIBRARY_DB_PATH = self.original_db
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_fulltext_search_finds_passage_and_related_notes(self):
        txt_path = os.path.join(self.books_dir, '炒股养家心法.txt')
        with open(txt_path, 'w', encoding='utf-8') as handle:
            handle.write('交易最重要的是资金管理原则。单笔亏损要受控。')
        pdf_path = os.path.join(self.books_dir, 'capital.pdf')
        write_text_pdf(pdf_path, 'capital management rule')

        scan_books_directory(self.books_dir)
        books = {book['title']: book for book in get_all_books()}
        txt_book = books['炒股养家心法']
        pdf_book = books['capital']

        add_note(
            txt_book['id'],
            content='单笔亏损不超过总资金的2%',
            excerpt='资金管理原则',
            chapter='炒股养家心法',
        )
        index_book(txt_book['id'])
        index_book(pdf_book['id'])

        passages = search_passages('资金管理')
        self.assertTrue(passages)
        self.assertEqual(passages[0]['book_id'], txt_book['id'])
        self.assertIn('资金管理', passages[0]['snippet'])
        self.assertEqual(passages[0]['notes'][0]['excerpt'], '资金管理原则')

        pdf_hits = search_passages('capital', book_id=pdf_book['id'])
        self.assertTrue(pdf_hits)
        self.assertEqual(pdf_hits[0]['page_number'], 1)

        notes = search_notes('总资金')
        self.assertEqual(notes[0]['content'], '单笔亏损不超过总资金的2%')

        connection = get_library_connection()
        connection.close()
        restored = search_passages('资金管理', book_id=txt_book['id'])
        self.assertTrue(restored)
        self.assertEqual(restored[0]['notes'][0]['content'], '单笔亏损不超过总资金的2%')


if __name__ == '__main__':
    unittest.main()
