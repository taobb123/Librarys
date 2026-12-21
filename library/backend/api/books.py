"""
图书相关API
"""
from flask import Blueprint, jsonify, request, send_file
from backend.models.book_model import get_all_books, get_books_by_category, get_book_by_id, scan_books_directory, delete_book, get_favorited_books, toggle_favorite, is_favorited, import_book_file, update_book_metadata, get_all_tags, search_library, SEARCH_SCOPES
from backend.models.bookmark_model import add_bookmark, get_bookmarks_by_book, update_bookmark, delete_bookmark, list_bookmark_excerpts
from backend.models.note_model import add_note, get_notes_by_book, delete_note
from backend.models.progress_model import get_reading_progress, save_reading_progress, delete_reading_progress, list_recent_reading, add_reading_seconds, reading_stats
from backend.models.cover_model import get_book_cover
from backend.models.text_index_model import (
    ensure_book_indexed,
    index_status,
    search_notes,
    search_passages,
    start_background_index,
)
from backend.config import Config
import os

# 尝试导入可选的依赖
try:
    from bs4 import BeautifulSoup
    HAS_BEAUTIFULSOUP = True
except ImportError:
    HAS_BEAUTIFULSOUP = False
    print("警告: BeautifulSoup4未安装，EPUB转换功能可能受限")

books_bp = Blueprint('books', __name__, url_prefix='/api/books')

@books_bp.route('/list', methods=['GET'])
def list_books():
    """获取图书列表"""
    category = request.args.get('category')
    # 如果category是'收藏'，返回收藏的图书列表
    if category == '收藏':
        books = get_favorited_books()
    elif category:
        books = get_books_by_category(category)
    else:
        books = get_all_books()
    tag = (request.args.get('tag') or '').strip()
    if tag:
        books = [book for book in books if tag in (book.get('tags') or [])]
    return jsonify({'success': True, 'data': books})

@books_bp.route('/categories', methods=['GET'])
def get_categories():
    """获取分类列表"""
    from backend.models.book_model import get_categories
    categories = get_categories()
    return jsonify({'success': True, 'data': categories})

@books_bp.route('/home', methods=['GET'])
def library_home():
    """首页：继续阅读、最近阅读、书签摘录和分类数量。"""
    from backend.models.book_model import get_categories
    from backend.models.library_db import get_library_connection
    recent = list_recent_reading(limit=12)
    categories = get_categories()
    stats = reading_stats()
    conn = get_library_connection()
    try:
        book_count = conn.execute('SELECT COUNT(*) AS n FROM books').fetchone()['n']
    finally:
        conn.close()
    return jsonify({
        'success': True,
        'data': {
            'book_count': book_count,
            'favorite_count': stats['favorite_count'],
            'reading_count': stats['reading_count'],
            'reading_seconds': stats['reading_seconds'],
            'categories': categories,
            'continue_reading': recent[0] if recent else None,
            'recent_reading': recent,
            'bookmarks': list_bookmark_excerpts(limit=20),
        },
    })


@books_bp.route('/search', methods=['GET'])
def search_books():
    """按指定范围搜索。未指定范围时保持原来的全库搜索。"""
    query = request.args.get('q', '')
    scope = (request.args.get('scope') or '').strip() or None
    if scope and scope not in SEARCH_SCOPES:
        return jsonify({'success': False, 'message': '不支持的搜索范围'}), 400

    books = []
    passages = []
    notes = []
    if scope in (None, 'title', 'author', 'category', 'tag', 'note'):
        books = search_library(query, scope=scope)
    if scope in (None, 'passage'):
        start_background_index()
        passages = search_passages(query)
    if scope in (None, 'note'):
        notes = search_notes(query)
    return jsonify({
        'success': True,
        'data': {
            'books': books,
            'passages': passages,
            'notes': notes,
            'index': index_status(),
        },
    })


@books_bp.route('/index-status', methods=['GET'])
def get_index_status():
    """正文索引进度。"""
    start_background_index()
    return jsonify({'success': True, 'data': index_status()})


@books_bp.route('/<int:book_id>/passages', methods=['GET'])
def search_book_passages(book_id):
    """在一本书的正文里搜索，并带回相关笔记。"""
    if not get_book_by_id(book_id):
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    query = request.args.get('q', '')
    indexed = ensure_book_indexed(book_id)
    return jsonify({
        'success': True,
        'data': {
            'passages': search_passages(query, book_id=book_id),
            'index': indexed,
        },
    })


@books_bp.route('/tags', methods=['GET'])
def list_tags():
    """获取标签及对应图书数量"""
    return jsonify({'success': True, 'data': get_all_tags()})


@books_bp.route('/<int:book_id>', methods=['PUT'])
def update_book(book_id):
    """更新图书元数据、标签和收藏状态"""
    if not get_book_by_id(book_id):
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    data = request.get_json(silent=True) or {}
    fields = {}
    for key in ('title', 'author', 'country', 'year', 'publisher', 'isbn', 'language', 'description', 'category'):
        if key in data:
            fields[key] = data[key]
    try:
        book = update_book_metadata(
            book_id,
            fields,
            tags=data.get('tags') if 'tags' in data else None,
            favorited=data.get('favorited') if 'favorited' in data else None,
        )
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    return jsonify({'success': True, 'data': book, 'message': '资料已保存'})


@books_bp.route('/<int:book_id>', methods=['GET'])
def get_book(book_id):
    """获取图书详情"""
    book = get_book_by_id(book_id)
    if book:
        return jsonify({'success': True, 'data': book})
    return jsonify({'success': False, 'message': '图书不存在'}), 404

@books_bp.route('/<int:book_id>/file', methods=['GET'])
def get_book_file(book_id):
    """获取图书文件（用于在线阅读）"""
    book = get_book_by_id(book_id)
    if not book:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    
    file_path = book['file_path']
    if not os.path.exists(file_path):
        return jsonify({'success': False, 'message': '文件不存在'}), 404
    
    # 根据文件类型返回不同的处理方式
    file_format = book.get('file_format', '').lower()
    
    # 定义MIME类型映射
    mimetypes = {
        'pdf': 'application/pdf',
        'epub': 'application/epub+zip',
        'txt': 'text/plain; charset=utf-8',
        'azw': 'application/vnd.amazon.ebook',
        'azw3': 'application/x-mobi8-ebook',
        'azw4': 'application/vnd.amazon.ebook',
        'mobi': 'application/x-mobipocket-ebook',
        'html': 'text/html; charset=utf-8',
        'htm': 'text/html; charset=utf-8',
    }
    
    mimetype = mimetypes.get(file_format, 'application/octet-stream')
    response = send_file(file_path, mimetype=mimetype, conditional=True)
    response.headers['Access-Control-Expose-Headers'] = (
        'Accept-Ranges, Content-Encoding, Content-Length, Content-Range'
    )
    return response

@books_bp.route('/<int:book_id>/text', methods=['GET'])
def get_book_text(book_id):
    """获取图书文本内容（用于TXT、HTML等格式，以及EPUB等转换为文本）"""
    book = get_book_by_id(book_id)
    if not book:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    
    file_path = book['file_path']
    if not os.path.exists(file_path):
        return jsonify({'success': False, 'message': '文件不存在'}), 404
    
    file_format = book.get('file_format', '').lower()
    
    try:
        # 处理纯文本格式（TXT、MD等）
        if file_format in ['txt', 'md', 'markdown']:
            content = read_text_file(file_path)
            return jsonify({
                'success': True,
                'content': content,
                'format': file_format,
                'type': 'text'
            })
        
        # 处理HTML格式
        elif file_format in ['html', 'htm']:
            content = read_text_file(file_path)
            return jsonify({
                'success': True,
                'content': content,
                'format': file_format,
                'type': 'html'
            })
        
        # 处理EPUB格式 - 转换为HTML
        elif file_format == 'epub':
            html_content = convert_epub_to_html(file_path)
            return jsonify({
                'success': True,
                'content': html_content,
                'format': 'html',
                'type': 'html',
                'original_format': 'epub'
            })
        
        else:
            return jsonify({'success': False, 'message': f'不支持将 {file_format.upper()} 格式转换为文本'}), 400
    
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"读取文件错误：{error_detail}")
        return jsonify({'success': False, 'message': f'读取文件失败: {str(e)}'}), 500


def read_text_file(file_path):
    """读取文本文件，自动检测编码"""
    encodings = ['utf-8', 'gbk', 'gb2312', 'latin-1']
    content = None
    used_encoding = None
    
    for encoding in encodings:
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                content = f.read()
                used_encoding = encoding
                break
        except UnicodeDecodeError:
            continue
    
    if content is None:
        # 如果所有编码都失败，使用二进制模式读取
        with open(file_path, 'rb') as f:
            raw_data = f.read()
            try:
                content = raw_data.decode('utf-8', errors='replace')
            except:
                content = raw_data.decode('latin-1', errors='replace')
    
    return content


def convert_epub_to_html(file_path):
    """将EPUB文件转换为HTML格式"""
    try:
        import ebooklib
        from ebooklib import epub
        
        # 读取EPUB文件
        book = epub.read_epub(file_path)
        
        # 提取所有章节内容
        html_parts = []
        
        # 添加基本样式
        html_parts.append("""
        <style>
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Microsoft YaHei', Arial, sans-serif;
                line-height: 1.8;
                max-width: 800px;
                margin: 0 auto;
                padding: 20px;
                color: #333;
            }
            h1, h2, h3, h4, h5, h6 {
                margin-top: 24px;
                margin-bottom: 12px;
            }
            p {
                margin: 12px 0;
                text-align: justify;
            }
        </style>
        """)
        
        # 尝试使用BeautifulSoup解析（如果可用）
        if HAS_BEAUTIFULSOUP:
            try:
                from bs4 import BeautifulSoup
                for item in book.get_items():
                    if item.get_type() == ebooklib.ITEM_DOCUMENT:
                        # 解析HTML内容
                        soup = BeautifulSoup(item.get_content(), 'html.parser')
                        
                        # 移除脚本和样式标签
                        for script in soup(["script", "style"]):
                            script.decompose()
                        
                        # 提取文本内容
                        html_content = str(soup)
                        html_parts.append(html_content)
                
                if len(html_parts) > 1:  # 有实际内容
                    return '\n'.join(html_parts)
            except Exception:
                pass  # 如果BeautifulSoup失败，使用备用方案
        
        # 备用方案：简单的文本提取
        for item in book.get_items():
            if item.get_type() == ebooklib.ITEM_DOCUMENT:
                content = item.get_content()
                try:
                    # 尝试直接解码
                    text = content.decode('utf-8')
                    # 简单的HTML清理
                    import re
                    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL | re.IGNORECASE)
                    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
                    html_parts.append(f'<div>{text}</div>')
                except:
                    pass
        
        # 如果提取失败，返回基本信息
        if len(html_parts) == 1:  # 只有style
            return f"<div>无法解析EPUB文件内容。文件路径：{file_path}</div>"
        
        return '\n'.join(html_parts)
    
    except ImportError:
        raise Exception('ebooklib库未安装，无法转换EPUB文件')
    except Exception as e:
        raise Exception(f'EPUB转换失败: {str(e)}')

@books_bp.route('/scan', methods=['POST'])
def scan_books():
    """扫描图书目录并更新数据库"""
    try:
        # 检查是否启用更新模式
        update_mode = request.get_json().get('update', False) if request.is_json else False
        result = scan_books_directory(Config.BOOKS_PATH, update_existing=update_mode)
        start_background_index()
        
        # 确保返回的是字典格式
        if not isinstance(result, dict):
            result = {'added': 0, 'updated': 0, 'deleted': 0, 'total': 0, 'error': '扫描返回异常结果'}
        
        # 确保所有必需的字段存在
        result.setdefault('added', 0)
        result.setdefault('updated', 0)
        result.setdefault('deleted', 0)
        result.setdefault('skipped_duplicates', 0)
        result.setdefault('total', result.get('added', 0) + result.get('updated', 0) + result.get('deleted', 0))
        
        message = f"扫描完成：新增 {result.get('added', 0)} 本"
        if result.get('updated', 0) > 0:
            message += f"，更新 {result.get('updated', 0)} 本"
        if result.get('deleted', 0) > 0:
            message += f"，删除 {result.get('deleted', 0)} 本"
        if result.get('skipped_duplicates', 0) > 0:
            message += f"，跳过重复 {result.get('skipped_duplicates', 0)} 本"
        
        return jsonify({
            'success': True,
            'message': message,
            'data': result
        })
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"扫描错误：{error_detail}")
        return jsonify({
            'success': False,
            'message': f'扫描失败：{str(e)}',
            'error': str(e)
        }), 500

@books_bp.route('/import', methods=['POST'])
def import_book():
    """导入一本图书文件。内容相同的文件不会重复入库。"""
    upload = request.files.get('file')
    if not upload or not upload.filename:
        return jsonify({'success': False, 'message': '请选择要导入的文件'}), 400

    category = request.form.get('category') or None
    temp_dir = os.path.join(Config.DATA_DIR, 'imports')
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, f'import-{os.getpid()}-{os.urandom(4).hex()}')
    try:
        upload.save(temp_path)
        result = import_book_file(
            temp_path,
            Config.BOOKS_PATH,
            original_name=upload.filename,
            category=category,
        )
        if result.get('book') and not result.get('duplicate'):
            start_background_index()
        return jsonify({
            'success': True,
            'message': result['message'],
            'data': result,
        })
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        return jsonify({'success': False, 'message': f'导入失败：{exc}'}), 500
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


@books_bp.route('/<int:book_id>/open-location', methods=['POST'])
def open_file_location(book_id):
    """在资源管理器中打开文件位置（Windows）"""
    import platform
    import subprocess
    
    book = get_book_by_id(book_id)
    if not book:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    
    file_path = book['file_path']
    if not os.path.exists(file_path):
        return jsonify({'success': False, 'message': '文件不存在'}), 404
    
    try:
        system = platform.system()
        
        if system == 'Windows':
            # Windows: 使用explorer打开并选中文件
            subprocess.Popen(f'explorer /select,"{file_path}"', shell=True)
        elif system == 'Darwin':  # macOS
            # macOS: 使用open命令
            subprocess.Popen(['open', '-R', file_path])
        elif system == 'Linux':
            # Linux: 使用xdg-open打开文件管理器
            file_dir = os.path.dirname(file_path)
            subprocess.Popen(['xdg-open', file_dir])
        else:
            return jsonify({'success': False, 'message': f'不支持的操作系统: {system}'}), 400
        
        return jsonify({
            'success': True,
            'message': '已在资源管理器中打开文件位置'
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'打开文件位置失败: {str(e)}'}), 500

@books_bp.route('/<int:book_id>/cover', methods=['GET'])
def get_cover(book_id):
    """返回已缓存封面。没有缓存时从 EPUB 提取，或绘制 PDF 第一页。"""
    if not get_book_by_id(book_id):
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    path, mime = get_book_cover(book_id)
    if not path:
        return jsonify({'success': False, 'message': '没有封面'}), 404
    response = send_file(path, mimetype=mime, conditional=True)
    response.headers['Cache-Control'] = 'public, max-age=86400'
    return response


@books_bp.route('/<int:book_id>/reading-time', methods=['POST'])
def add_reading_time(book_id):
    """累加阅读时长"""
    data = request.get_json(silent=True) or {}
    try:
        total = add_reading_seconds(book_id, data.get('seconds'))
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    if total is None:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    return jsonify({'success': True, 'data': {'reading_seconds': total}})


@books_bp.route('/<int:book_id>/progress', methods=['GET'])
def get_progress(book_id):
    """获取图书阅读进度"""
    if not get_book_by_id(book_id):
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    return jsonify({'success': True, 'data': get_reading_progress(book_id)})


@books_bp.route('/<int:book_id>/progress', methods=['PUT'])
def save_progress(book_id):
    """保存图书阅读进度"""
    data = request.get_json(silent=True) or {}
    try:
        saved = save_reading_progress(book_id, data)
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    if not saved:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    return jsonify({'success': True, 'data': saved})


@books_bp.route('/<int:book_id>/progress', methods=['DELETE'])
def delete_progress(book_id):
    """删除图书阅读进度"""
    delete_reading_progress(book_id)
    return jsonify({'success': True, 'message': '进度已删除'})


@books_bp.route('/<int:book_id>/bookmarks', methods=['GET'])
def get_bookmarks(book_id):
    """获取图书的书签列表"""
    bookmarks = get_bookmarks_by_book(book_id)
    return jsonify({'success': True, 'data': bookmarks})

@books_bp.route('/<int:book_id>/bookmarks', methods=['POST'])
def create_bookmark(book_id):
    """创建书签，返回完整的书签对象"""
    data = request.get_json()
    bookmark = add_bookmark(
        book_id=book_id,
        page_number=data.get('page_number'),
        position=data.get('position'),
        note=data.get('note'),
        chapter=data.get('chapter'),
    )
    return jsonify({'success': True, 'data': bookmark})

@books_bp.route('/<int:book_id>/notes', methods=['GET'])
def get_notes(book_id):
    """获取图书笔记"""
    if not get_book_by_id(book_id):
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    return jsonify({'success': True, 'data': get_notes_by_book(book_id)})


@books_bp.route('/<int:book_id>/notes', methods=['POST'])
def create_note(book_id):
    """创建笔记：摘录和自己的理解分开保存"""
    data = request.get_json(silent=True) or {}
    try:
        note = add_note(
            book_id=book_id,
            content=data.get('content'),
            excerpt=data.get('excerpt'),
            page_number=data.get('page_number'),
            chapter=data.get('chapter'),
            position=data.get('position'),
        )
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    if not note:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    return jsonify({'success': True, 'data': note})


@books_bp.route('/notes/<int:note_id>', methods=['DELETE'])
def delete_note_api(note_id):
    """删除笔记"""
    if delete_note(note_id):
        return jsonify({'success': True, 'message': '删除成功'})
    return jsonify({'success': False, 'message': '删除失败'}), 404


@books_bp.route('/bookmarks/<int:bookmark_id>', methods=['PUT'])
def update_bookmark_api(bookmark_id):
    """更新书签"""
    data = request.get_json()
    result = update_bookmark(
        bookmark_id=bookmark_id,
        page_number=data.get('page_number'),
        position=data.get('position'),
        note=data.get('note')
    )
    if result:
        return jsonify({'success': True, 'message': '更新成功'})
    return jsonify({'success': False, 'message': '更新失败'}), 400

@books_bp.route('/bookmarks/<int:bookmark_id>', methods=['DELETE'])
def delete_bookmark_api(bookmark_id):
    """删除书签"""
    result = delete_bookmark(bookmark_id)
    if result:
        return jsonify({'success': True, 'message': '删除成功'})
    return jsonify({'success': False, 'message': '删除失败'}), 404

@books_bp.route('/<int:book_id>', methods=['DELETE'])
def delete_book_api(book_id):
    """删除图书（从文件夹删除文件和数据库记录）"""
    book = get_book_by_id(book_id)
    if not book:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    
    file_path = book['file_path']
    
    try:
        # 删除文件
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # 删除数据库记录
        result = delete_book(book_id)
        if result:
            return jsonify({
                'success': True,
                'message': '图书已从文件夹删除'
            })
        else:
            return jsonify({'success': False, 'message': '删除数据库记录失败'}), 500
    
    except OSError as e:
        # 文件删除失败，但仍尝试删除数据库记录
        delete_book(book_id)
        return jsonify({
            'success': False,
            'message': f'删除文件失败: {str(e)}，但已从数据库中移除'
        }), 500
    
    except Exception as e:
        return jsonify({'success': False, 'message': f'删除失败: {str(e)}'}), 500

@books_bp.route('/<int:book_id>/favorite', methods=['POST'])
def toggle_favorite_api(book_id):
    """切换图书的收藏状态"""
    book = get_book_by_id(book_id)
    if not book:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    
    try:
        is_favorited_result = toggle_favorite(book_id)
        if is_favorited_result is None:
            return jsonify({'success': False, 'message': '操作失败'}), 500
        
        return jsonify({
            'success': True,
            'data': {
                'is_favorited': is_favorited_result
            },
            'message': '已收藏' if is_favorited_result else '已取消收藏'
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'操作失败: {str(e)}'}), 500

@books_bp.route('/<int:book_id>/favorite', methods=['GET'])
def get_favorite_status_api(book_id):
    """获取图书的收藏状态"""
    book = get_book_by_id(book_id)
    if not book:
        return jsonify({'success': False, 'message': '图书不存在'}), 404
    
    try:
        is_favorited_result = is_favorited(book_id)
        return jsonify({
            'success': True,
            'data': {
                'is_favorited': is_favorited_result
            }
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'获取状态失败: {str(e)}'}), 500

