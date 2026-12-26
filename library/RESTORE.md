# 新机器复原说明

目标：在新机器上恢复到当前这台电脑已经能运行的状态。  
本项目图书模块使用本地 SQLite，**不需要安装或启动 MySQL**。

## 需要准备的软件

按 `runtime.txt` 安装：

1. Python 3.12.x
2. Node.js 22.12 或更高版本

不需要 MySQL、Docker。

## 需要单独拷贝的数据

代码仓库不包含下面两份大数据，必须从原机器复制：

1. 图书数据库：`library\data\library.sqlite`
2. 电子书目录：当前默认是 `F:\Books`

封面缓存 `library\data\covers` 已随仓库保存。  
数据库备份 `*.bak-path-*` 不用拷贝。

## 复原步骤

1. 把项目放到新机器，例如 `E:\Codeing\Library-1.0\Librarys\Librarys`
2. 复制 `library.sqlite` 到 `library\data\`
3. 复制书库到 `F:\Books`。如果放到其他目录，后面要改路径
4. 在 `library` 目录运行：

```bat
setup.bat
```

`setup.bat` 会：

- 创建 `library\.venv`
- 按 `requirements.txt` 安装后端依赖
- 按 `package-lock.json` 安装前端依赖
- 在桌面创建快捷方式“图书天堂”
- 如果发现 `F:\Books`，自动校正数据库中的图书路径
- 运行 `check_runtime.py` 做启动前检查

5. 如果书库不在 `F:\Books`：

```bat
.venv\Scripts\python.exe remap_books_path.py --books-path "D:\Books"
```

然后把 `backend\config.py` 里的 `BOOKS_PATH`，或环境变量 `BOOKS_PATH`，改成同一目录。

6. 启动：

- 双击桌面“图书天堂”，或
- 运行 `Librarys.bat`

启动后访问：

- 前端：http://localhost:5177
- 后端：http://localhost:5001

## 只检查、不重装

```bat
.venv\Scripts\python.exe check_runtime.py
```

## 不要提交到 Git 的内容

- `library\.venv\`
- `library\frontend\node_modules\`
- `library\data\library.sqlite`
- `library\data\library.sqlite.bak-path-*`
