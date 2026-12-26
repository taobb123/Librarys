"""
检查新机器是否已经恢复到可运行状态。
用法: .venv\\Scripts\\python.exe check_runtime.py
"""
import os
import shutil
import sqlite3
import sys

project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from backend.config import Config


def ok(message):
    print(f'[OK] {message}')


def fail(message):
    print(f'[缺失] {message}')


def main():
    errors = 0

    venv_python = os.path.join(project_root, '.venv', 'Scripts', 'python.exe')
    if os.path.isfile(venv_python):
        ok(f'虚拟环境: {venv_python}')
    else:
        fail('未找到 library\\.venv，请先运行 setup.bat')
        errors += 1

    for module_name in ('flask', 'flask_cors', 'pymupdf', 'ebooklib', 'bs4'):
        try:
            __import__(module_name)
            ok(f'Python 包: {module_name}')
        except Exception:
            fail(f'Python 包不可用: {module_name}')
            errors += 1

    node = shutil.which('node')
    npm = shutil.which('npm')
    if node and npm:
        ok(f'Node/npm: {node}')
    else:
        fail('未找到 Node.js 或 npm')
        errors += 1

    node_modules = os.path.join(project_root, 'frontend', 'node_modules')
    if os.path.isdir(node_modules):
        ok('前端依赖: frontend\\node_modules')
    else:
        fail('未找到 frontend\\node_modules，请先运行 setup.bat')
        errors += 1

    env_file = os.path.join(project_root, 'frontend', '.env')
    if os.path.isfile(env_file):
        ok('前端接口配置: frontend\\.env')
    else:
        fail('未找到 frontend\\.env')
        errors += 1

    db_path = Config.LIBRARY_DB_PATH
    if os.path.isfile(db_path):
        conn = sqlite3.connect(db_path)
        count = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]
        sample = conn.execute('SELECT file_path FROM books LIMIT 20').fetchall()
        conn.close()
        ok(f'图书数据库: {db_path}（{count} 本）')
        missing = [path for (path,) in sample if path and not os.path.exists(path)]
        if missing:
            fail(f'抽查到 {len(missing)} 个图书文件不存在，请运行 remap_books_path.py')
            errors += 1
        else:
            ok('抽查图书文件路径可用')
    else:
        fail(f'未找到 {db_path}。新机器需要单独复制 library.sqlite')
        errors += 1

    if os.path.isdir(Config.BOOKS_PATH):
        ok(f'书库目录: {Config.BOOKS_PATH}')
    else:
        fail(f'书库目录不存在: {Config.BOOKS_PATH}')
        errors += 1

    print(f'后端地址: http://localhost:{Config.PORT}')
    print('前端地址: http://localhost:5177')
    if errors:
        print(f'检查未通过，共 {errors} 项。')
        return 1
    print('检查通过，可以运行 Librarys.bat 启动项目。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
