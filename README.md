# 课程视频管理系统

一个基于Python开发的课程视频筛选上传服务器程序，支持课程文件管理、媒体播放、批量上传等功能。

## 功能特性

### 🎯 核心功能
- **课程文件管理**: 自动扫描课程目录，收集课程和媒体文件信息
- **媒体播放**: 内置音视频播放器，支持多种格式预览
- **批量上传**: 支持HTTP、FTP、SFTP等多种协议的文件上传
- **智能分类**: 支持课程分类管理和重要性标记
- **数据管理**: 使用SQLite数据库存储课程信息

### 🎨 界面特性
- **现代化UI**: 基于ttkbootstrap的现代化界面设计
- **响应式布局**: 支持窗口缩放和自适应布局
- **主题支持**: 多种主题可选，支持深色/浅色模式
- **分页显示**: 支持大量课程的分页浏览
- **搜索筛选**: 支持按课程名称、分类等条件搜索

### 📊 数据统计
- **文件统计**: 显示文件数量、总大小等信息
- **分类统计**: 按分类统计课程分布
- **上传统计**: 显示上传进度和历史记录
- **数据导出**: 支持Excel格式的数据导出

## 系统要求

- **Python版本**: Python 3.8+
- **操作系统**: Windows 10/11, macOS, Linux
- **内存**: 建议4GB以上
- **存储**: 根据课程文件大小而定

## 安装说明

### 1. 克隆项目
```bash
git clone <repository-url>
cd course-video-manager
```

### 2. 安装依赖
```bash
pip install -r requirements.txt
```

### 3. 运行程序
```bash
python src/main.py
```

## 使用指南

### 首次使用

1. **设置课程目录**
   - 启动程序后，点击"设置"按钮
   - 在"路径设置"标签页中设置课程根目录
   - 默认路径: `E:\project\sideline\changshashuziyoumin\research-report-list\study`

2. **扫描课程**
   - 点击"扫描课程"按钮开始扫描
   - 程序会自动识别课程文件夹和媒体文件
   - 生成缩略图和文件信息

### 主要功能

#### 课程管理
- **查看课程列表**: 主界面显示所有扫描到的课程
- **课程详情**: 双击课程名称查看详细信息
- **分类管理**: 右键课程可编辑分类
- **搜索筛选**: 使用搜索框和分类下拉框筛选课程

#### 媒体播放
- **文件预览**: 在课程详情窗口中预览媒体文件
- **播放控制**: 支持播放、暂停、进度控制
- **重要性标记**: 播放过程中可标记文件重要性
- **批量操作**: 支持批量选择和标记

#### 文件上传
- **单个上传**: 右键文件选择上传
- **批量上传**: 选择多个文件或整个课程上传
- **上传进度**: 实时显示上传进度和状态
- **断点续传**: 支持上传中断后继续上传

### 配置说明

#### 服务器配置
- **协议**: 支持HTTP、FTP、SFTP
- **地址**: 服务器IP地址或域名
- **端口**: 服务器端口号
- **认证**: 用户名和密码认证

#### 界面配置
- **主题**: 选择界面主题风格
- **窗口大小**: 设置默认窗口大小
- **分页大小**: 设置每页显示的课程数量

## 项目结构

```
course-video-manager/
├── src/                          # 源代码目录
│   ├── main.py                   # 主程序入口
│   ├── gui_interface.py          # GUI界面模块
│   ├── course_scanner.py         # 课程文件扫描器
│   ├── media_player.py           # 媒体播放器模块
│   ├── upload_manager.py         # 上传管理模块
│   ├── database_manager.py       # 数据库管理模块
│   └── config.py                 # 配置文件
├── data/                         # 数据存储目录
│   ├── config.json              # 配置文件
│   ├── courses.db               # SQLite数据库
│   └── cache/                   # 缓存目录
│       └── thumbnails/          # 缩略图缓存
├── temp/                        # 临时文件目录
├── requirements.txt             # 依赖包列表
└── README.md                   # 说明文档
```

## 技术架构

### 前端技术
- **GUI框架**: ttkbootstrap (基于tkinter)
- **界面设计**: 现代化Material Design风格
- **响应式布局**: 支持多分辨率显示

### 后端技术
- **数据处理**: pandas (数据分析和导出)
- **媒体处理**: opencv-python, PIL (视频缩略图生成)
- **播放器**: tkinter + opencv (内置播放器)
- **网络上传**: requests, paramiko (HTTP/FTP/SFTP上传)
- **数据库**: SQLite (本地数据存储)

### 核心模块

#### 1. 课程扫描器 (course_scanner.py)
- 扫描课程目录结构
- 提取媒体文件信息
- 生成视频缩略图
- 计算文件统计信息

#### 2. 媒体播放器 (media_player.py)
- 支持多种音视频格式
- 播放控制和进度显示
- 文件信息展示
- 重要性标记功能

#### 3. 上传管理器 (upload_manager.py)
- 多协议上传支持
- 批量上传和断点续传
- 上传进度监控
- 错误处理和重试机制

#### 4. 数据库管理器 (database_manager.py)
- SQLite数据库操作
- 课程和文件信息存储
- 分类管理
- 数据导入导出

## 支持的媒体格式

### 视频格式
- MP4 (.mp4)
- AVI (.avi)
- MOV (.mov)
- MKV (.mkv)
- FLV (.flv)
- WMV (.wmv)

### 音频格式
- MP3 (.mp3)
- WAV (.wav)
- FLAC (.flac)
- AAC (.aac)
- OGG (.ogg)

## 配置示例

### 配置文件 (data/config.json)
```json
{
  "paths": {
    "course_root": "E:\\project\\sideline\\changshashuziyoumin\\research-report-list\\study",
    "temp_dir": "temp",
    "cache_dir": "data/cache",
    "data_dir": "data"
  },
  "server": {
    "host": "localhost",
    "port": 8080,
    "username": "admin",
    "password": "password",
    "protocol": "http",
    "upload_path": "/uploads"
  },
  "ui": {
    "theme": "cosmo",
    "window_size": "1200x800",
    "table_page_size": 50,
    "thumbnail_size": [200, 150]
  },
  "media": {
    "supported_video_formats": [".mp4", ".avi", ".mov", ".mkv", ".flv", ".wmv"],
    "supported_audio_formats": [".mp3", ".wav", ".flac", ".aac", ".ogg"],
    "thumbnail_quality": 85,
    "max_file_size_mb": 5000
  }
}
```

## 常见问题

### Q: 程序启动失败怎么办？
A: 请检查Python版本是否为3.8+，并确保所有依赖包已正确安装。

### Q: 扫描课程时很慢怎么办？
A: 可以调整扫描线程数量，或在设置中减少缩略图生成质量。

### Q: 上传失败怎么办？
A: 请检查服务器配置是否正确，网络连接是否正常，并查看错误信息。

### Q: 如何备份数据？
A: 可以导出Excel格式的数据文件，或直接备份`data/courses.db`数据库文件。

## 开发计划

### 已实现功能
- ✅ 课程文件扫描和管理
- ✅ 媒体播放和预览
- ✅ 批量上传功能
- ✅ 数据管理和导出
- ✅ 现代化GUI界面

### 计划功能
- 🔄 在线分类同步
- 🔄 文件去重检测
- 🔄 播放历史记录
- 🔄 课程评分系统
- 🔄 多语言支持

## 贡献指南

欢迎提交Issue和Pull Request来改进这个项目。

### 开发环境设置
1. Fork项目到你的GitHub账户
2. 克隆你的Fork到本地
3. 创建新的功能分支
4. 提交你的更改
5. 推送到你的Fork
6. 创建Pull Request

## 许可证

本项目采用MIT许可证，详情请查看LICENSE文件。

## 联系方式

如有问题或建议，请通过以下方式联系：
- 提交GitHub Issue
- 发送邮件至开发者邮箱

---

**注意**: 本程序仅供学习和个人使用，请遵守相关法律法规和版权规定。
