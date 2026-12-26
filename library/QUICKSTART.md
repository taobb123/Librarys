# 快速启动指南

新机器完整复原请先看 [RESTORE.md](RESTORE.md)。

## 前置要求

1. Python 3.12.x
2. Node.js 20.19+ 或 22.12+
3. 不需要 MySQL

版本记录见 `runtime.txt`。

## 快速开始

### 1. 安装环境

在 `library` 目录运行：

```bat
setup.bat
```

它会创建虚拟环境、安装前后端依赖，并在桌面创建“图书天堂”快捷方式。

如果已经安装过，只需确认：

- 图书数据库位于 `library\data\library.sqlite`
- 书库目录存在，默认 `F:\Books`

### 2. 启动

推荐双击桌面“图书天堂”，或运行：

```bat
Librarys.bat
```

也可以手动启动：

```bat
.venv\Scripts\python.exe run.py
```

```bat
cd frontend
npm run dev
```

- 后端：http://localhost:5001
- 前端：http://localhost:5177

### 3. 使用

1. 浏览器打开 http://localhost:5177
2. 从首页或书库选择图书开始阅读
3. 如需重新扫描书库，确认 `BOOKS_PATH` 指向实际目录后再点“扫描图书”

## 故障排查

### 后端无法启动

- 先运行 `setup.bat`
- 确认使用的是 `.venv\Scripts\python.exe`，不要用未安装依赖的全局 Python
- 运行 `.venv\Scripts\python.exe check_runtime.py`

### 能看到书单，但打不开正文

- 确认电子书文件还在
- 运行 `.venv\Scripts\python.exe remap_books_path.py --books-path "实际书库目录"`

### 前端无法连接后端

- 确认后端已启动：http://localhost:5001/api/health
- 确认 `frontend\.env` 中是 `VITE_API_BASE_URL=http://localhost:5001`
