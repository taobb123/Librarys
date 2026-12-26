"""
把 SQLite 中的图书路径改到当前书库目录。
用法:
  python remap_books_path.py
  python remap_books_path.py --books-path F:\\Books
  python remap_books_path.py --from D:\\Books --to F:\\Books
"""
import argparse
import os
import sqlite3
import sys

project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from backend.config import Config


def parse_args():
    parser = argparse.ArgumentParser(description='修复图书文件路径')
    parser.add_argument('--books-path', default=Config.BOOKS_PATH, help='当前书库目录')
    parser.add_argument('--from', dest='from_prefix', default='', help='旧路径前缀，例如 D:\\Books')
    parser.add_argument('--to', dest='to_prefix', default='', help='新路径前缀，默认等于 --books-path')
    parser.add_argument('--dry-run', action='store_true', help='只检查，不写数据库')
    return parser.parse_args()


def detect_prefix(paths):
    prefixes = {}
    for path in paths:
        drive, tail = os.path.splitdrive(path)
        parts = tail.lstrip('\\/').split('\\') if '\\' in tail or '/' in tail else tail.lstrip('\\/').split('/')
        if not drive or not parts:
            continue
        prefix = drive + '\\' + parts[0]
        prefixes[prefix] = prefixes.get(prefix, 0) + 1
    if not prefixes:
        return ''
    return max(prefixes.items(), key=lambda item: item[1])[0]


def remap_path(path, from_prefix, to_prefix):
    normalized = path.replace('/', '\\')
    old = from_prefix.replace('/', '\\').rstrip('\\')
    new = to_prefix.replace('/', '\\').rstrip('\\')
    if normalized.lower().startswith(old.lower() + '\\') or normalized.lower() == old.lower():
        return new + normalized[len(old):]
    return path


def main():
    args = parse_args()
    db_path = Config.LIBRARY_DB_PATH
    books_path = os.path.abspath(args.books_path)
    to_prefix = os.path.abspath(args.to_prefix or books_path)

    if not os.path.isfile(db_path):
        print(f'未找到图书数据库: {db_path}')
        print('请先把 library.sqlite 复制到 library\\data\\ 后再运行。')
        return 1

    conn = sqlite3.connect(db_path)
    rows = conn.execute('SELECT id, file_path FROM books').fetchall()
    if not rows:
        print('数据库中还没有图书记录。')
        conn.close()
        return 0

    from_prefix = args.from_prefix or detect_prefix([path for _, path in rows])
    if not from_prefix:
        print('无法识别旧的书库路径前缀。')
        conn.close()
        return 1

    print(f'数据库: {db_path}')
    print(f'旧前缀: {from_prefix}')
    print(f'新前缀: {to_prefix}')

    updated = 0
    exist = 0
    missing = []
    for book_id, path in rows:
        new_path = remap_path(path, from_prefix, to_prefix)
        if new_path != path:
            if not args.dry_run:
                conn.execute('UPDATE books SET file_path = ? WHERE id = ?', (new_path, book_id))
            updated += 1
        check_path = new_path
        if os.path.exists(check_path):
            exist += 1
        elif len(missing) < 10:
            missing.append(check_path)

    if not args.dry_run:
        conn.commit()
    conn.close()

    print(f'记录总数: {len(rows)}')
    print(f'路径更新: {updated}')
    print(f'文件存在: {exist}/{len(rows)}')
    if missing:
        print('缺失示例:')
        for item in missing:
            print(f'  {item}')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
