"""
封面缓存。EPUB 从文件里取封面；PDF 绘制第一页后写入缓存。
"""
import os
import threading

from backend.config import Config
from backend.models.book_model import get_book_by_id

_generation_locks = {}
_generation_guard = threading.Lock()


def _cover_dir():
    path = os.path.join(Config.DATA_DIR, 'covers')
    os.makedirs(path, exist_ok=True)
    return path


def _cached_cover(book_id):
    folder = _cover_dir()
    for ext, mime in (('.jpg', 'image/jpeg'), ('.jpeg', 'image/jpeg'), ('.png', 'image/png'), ('.webp', 'image/webp'), ('.gif', 'image/gif')):
        path = os.path.join(folder, f'{book_id}{ext}')
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path, mime
    return None, None


def _save_cover(book_id, content, media_type):
    ext = {
        'image/jpeg': '.jpg',
        'image/jpg': '.jpg',
        'image/png': '.png',
        'image/webp': '.webp',
        'image/gif': '.gif',
    }.get((media_type or '').lower(), '.jpg')
    path = os.path.join(_cover_dir(), f'{book_id}{ext}')
    with open(path, 'wb') as handle:
        handle.write(content)
    return path, media_type or 'image/jpeg'


def _lock_for(book_id):
    with _generation_guard:
        lock = _generation_locks.get(book_id)
        if lock is None:
            lock = threading.Lock()
            _generation_locks[book_id] = lock
        return lock


def _epub_cover_bytes(file_path):
    import ebooklib
    from ebooklib import epub

    book = epub.read_epub(file_path)
    for item in book.get_items():
        if item.get_type() == ebooklib.ITEM_COVER:
            return item.get_content(), item.media_type

    cover_meta = book.get_metadata('OPF', 'cover')
    cover_id = cover_meta[0][1].get('content') if cover_meta else None
    if cover_id:
        item = book.get_item_with_id(cover_id)
        if item:
            return item.get_content(), item.media_type

    for item in book.get_items_of_type(ebooklib.ITEM_IMAGE):
        name = (item.get_name() or '').lower()
        if 'cover' in name:
            return item.get_content(), item.media_type
    return None, None


def _pdf_cover_bytes(file_path):
    try:
        import pymupdf
    except ImportError:
        return None, None

    doc = pymupdf.open(file_path)
    try:
        if doc.page_count < 1:
            return None, None
        page = doc[0]
        width = max(page.rect.width, 1)
        scale = 240 / width
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        return pix.tobytes('jpeg'), 'image/jpeg'
    finally:
        doc.close()


def get_book_cover(book_id):
    """返回 (文件路径, MIME)。没有可用封面时返回 (None, None)。"""
    cached_path, cached_mime = _cached_cover(book_id)
    if cached_path:
        return cached_path, cached_mime

    with _lock_for(book_id):
        cached_path, cached_mime = _cached_cover(book_id)
        if cached_path:
            return cached_path, cached_mime

        book = get_book_by_id(book_id)
        if not book or not book.get('file_path') or not os.path.isfile(book['file_path']):
            return None, None

        file_format = (book.get('file_format') or '').lower()
        try:
            if file_format == 'epub':
                content, media_type = _epub_cover_bytes(book['file_path'])
            elif file_format == 'pdf':
                content, media_type = _pdf_cover_bytes(book['file_path'])
            else:
                return None, None
        except Exception as exc:
            print(f'提取封面失败：{book_id} {exc}')
            return None, None
        if not content:
            return None, None
        return _save_cover(book_id, content, media_type)
