"""
项目启动脚本 - 从项目根目录运行
用法: python run.py
"""
import os
import sys

# 确保项目根目录在Python路径中
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

# 导入并运行Flask应用
if __name__ == '__main__':
    from backend.app import app
    
    # 图书数据使用本地 SQLite，启动时不连接 MySQL。
    print("正在初始化图书数据库...")
    try:
        from backend.models.library_db import init_library_database
        init_library_database()
    except Exception as e:
        print(f"图书数据库初始化失败：{str(e)}")

    # 启动Flask应用
    from backend.config import Config
    app.run(host='0.0.0.0', port=Config.PORT, debug=Config.DEBUG)

