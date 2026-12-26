# 本地图书阅览系统

## 技术栈
- 后端：Python Flask
- 数据库：本地 SQLite（图书、书签、笔记、进度）
- 前端：Vue.js 3 + TypeScript
- 运行环境：见 `runtime.txt`、`RESTORE.md`

## 功能特性
- ✅ 图书分类管理（文学、金融、科技、历史、艺术）
- ✅ 在线阅读支持（PDF、EPUB）
- ✅ 书签和笔记功能
- ⏳ 问题追踪管理（待实现）

## 项目结构
```
library/
├── backend/          # Flask后端
│   ├── app.py       # Flask应用入口
│   ├── config.py    # 配置文件
│   ├── models/      # 数据库模型
│   │   ├── db.py    # 数据库连接
│   │   ├── book_model.py
│   │   └── bookmark_model.py
│   └── api/         # API路由
│       └── books.py
├── frontend/        # Vue.js前端
│   ├── src/
│   │   ├── api/     # API服务
│   │   ├── components/ # 组件
│   │   ├── stores/  # Pinia状态管理
│   │   └── views/   # 页面视图
│   └── package.json
├── requirements.txt # Python依赖
└── README.md
```

## 安装说明

新机器复原请看 [RESTORE.md](RESTORE.md)。本机快速安装：

```bat
setup.bat
```

默认配置：

- 不安装、不启动 MySQL
- 图书数据库：`data\library.sqlite`（需单独复制，不进 Git）
- 书库路径：`F:\Books`
- 后端：http://localhost:5001
- 前端：http://localhost:5177

启动：双击桌面“图书天堂”，或运行 `Librarys.bat`。

## 使用说明

1. **扫描图书**：
   - 点击左侧"扫描图书"按钮
   - 系统会自动扫描 `F:\Books` 目录下的PDF、EPUB、AZW3、MOBI文件
   - 扫描的图书会自动添加到数据库

2. **浏览图书**：
   - 左侧显示所有图书列表
   - 可以按分类筛选（文学、金融、科技、历史、艺术）
   - 点击图书即可在右侧打开阅读

3. **阅读图书**：
   - PDF格式：使用浏览器原生PDF阅读器
   - EPUB格式：使用EPUB.js在线阅读
   - 其他格式：提供下载链接

4. **书签和笔记**：
   - 点击"添加书签"按钮可以保存当前阅读位置
   - 可以为书签添加笔记
   - 在书签面板中可以查看、跳转和删除书签

## 数据库表结构

### categories（分类表）
- 文学、金融、科技、历史、艺术字段

### books（图书表）
- id, title, file_path, file_format
- author, country, year, category
- file_size, created_at, updated_at

### bookmarks（书签表）
- id, book_id, page_number, position
- note, created_at, updated_at

### questions（问题表，待实现）
- 数据源、热度、趋势、兴趣、待办、已完成

## 注意事项

- 不需要启动 MySQL
- 确保图书目录路径正确（默认：`F:\Books`）
- 确保已复制 `data\library.sqlite`
- EPUB格式需要后端支持CORS
- PDF格式建议使用现代浏览器

## 待实现功能

- [ ] 问题管理功能
- [ ] 社交平台API集成（微博、Twitter、Reddit）
- [ ] AZW3和MOBI格式的在线阅读支持
- [ ] 图书搜索功能
- [ ] 阅读进度保存
- [ ] 更多格式转换支持
