"""
课程视频管理程序主入口
"""
import tkinter as tk
from tkinter import messagebox
import ttkbootstrap as ttk_bs
from ttkbootstrap.constants import *
import os
import sys
import threading
from typing import Optional

# 添加src目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config import config
from src.gui_interface import CourseListFrame
from src.course_scanner import CourseScanner
from src.media_player import CourseDetailWindow
from src.stable_media_player import StableMediaPlayer

class CourseVideoManager:
    """课程视频管理主应用程序"""
    
    def __init__(self):
        self.root = None
        self.course_list_frame: Optional[CourseListFrame] = None
        self.scanner = CourseScanner()
        self.setup_application()
    
    def setup_application(self):
        """设置应用程序"""
        # 创建主窗口
        self.root = ttk_bs.Window(
            title="课程视频管理系统",
            themename=config.get("ui.theme", "cosmo"),
            size=config.get("ui.window_size", "1200x800").split('x'),
            resizable=(True, True)
        )
        
        # 设置窗口图标（如果有的话）
        try:
            # self.root.iconbitmap("icon.ico")
            pass
        except:
            pass
        
        # 设置窗口关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # 创建菜单栏
        self.create_menu_bar()
        
        # 创建主界面
        self.create_main_interface()
        
        # 初始化数据
        self.initialize_data()
    
    def create_menu_bar(self):
        """创建菜单栏"""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        # 文件菜单
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="扫描课程", command=self.scan_courses)
        file_menu.add_command(label="刷新", command=self.refresh_courses)
        file_menu.add_separator()
        file_menu.add_command(label="导入数据", command=self.import_data)
        file_menu.add_command(label="导出数据", command=self.export_data)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.on_closing)
        
        # 编辑菜单
        edit_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="编辑", menu=edit_menu)
        edit_menu.add_command(label="设置", command=self.open_settings)
        edit_menu.add_command(label="分类管理", command=self.manage_categories)
        
        # 工具菜单
        tools_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="工具", menu=tools_menu)
        tools_menu.add_command(label="批量上传", command=self.batch_upload)
        tools_menu.add_command(label="文件去重", command=self.find_duplicates)
        tools_menu.add_command(label="统计报告", command=self.generate_report)
        
        # 帮助菜单
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="使用说明", command=self.show_help)
        help_menu.add_command(label="关于", command=self.show_about)
    
    def create_main_interface(self):
        """创建主界面"""
        # 创建主框架
        main_frame = ttk_bs.Frame(self.root)
        main_frame.pack(fill=BOTH, expand=True, padx=5, pady=5)
        
        # 创建课程列表框架
        self.course_list_frame = CourseListFrame(main_frame, self)
        self.course_list_frame.pack(fill=BOTH, expand=True)
    
    def initialize_data(self):
        """初始化数据"""
        # 检查课程根目录是否存在
        course_root = config.get_course_root()
        if not course_root or not os.path.exists(course_root):
            self.show_directory_setup_dialog()
        else:
            # 自动扫描课程
            self.auto_scan_courses()
    
    def show_directory_setup_dialog(self):
        """显示目录设置对话框"""
        messagebox.showinfo(
            "设置课程目录",
            "请先设置课程文件根目录。\n\n点击确定后选择课程文件夹。"
        )
        self.open_settings()
    
    def auto_scan_courses(self):
        """自动扫描课程"""
        def scan_thread():
            try:
                course_root = config.get_course_root()
                if course_root and os.path.exists(course_root):
                    self.scanner.set_progress_callback(self.on_scan_progress)
                    courses = self.scanner.scan_courses(course_root)
                    self.root.after(0, lambda: self.on_scan_complete(courses))
            except Exception as e:
                self.root.after(0, lambda: self.on_scan_error(str(e)))
        
        threading.Thread(target=scan_thread, daemon=True).start()
    
    def on_scan_progress(self, course_name: str, file_count: int):
        """扫描进度回调"""
        def update_ui():
            if self.course_list_frame:
                self.course_list_frame.status_label.config(
                    text=f"正在扫描: {course_name} ({file_count} 个文件)"
                )
        self.root.after(0, update_ui)
    
    def on_scan_complete(self, courses):
        """扫描完成"""
        if self.course_list_frame:
            self.course_list_frame.courses = courses
            self.course_list_frame.filtered_courses = courses.copy()
            self.course_list_frame.update_course_table()
            self.course_list_frame.update_category_combo()
            self.course_list_frame.update_status()
    
    def on_scan_error(self, error_msg: str):
        """扫描错误"""
        messagebox.showerror("扫描错误", f"扫描课程时发生错误:\n{error_msg}")
    
    def scan_courses(self):
        """扫描课程"""
        if self.course_list_frame:
            self.course_list_frame.scan_courses()
    
    def refresh_courses(self):
        """刷新课程"""
        if self.course_list_frame:
            self.course_list_frame.refresh_courses()
    
    def open_course_detail(self, course_name: str):
        """打开课程详情"""
        # 查找课程
        course = None
        if self.course_list_frame and self.course_list_frame.courses:
            for c in self.course_list_frame.courses:
                if c.course_name == course_name:
                    course = c
                    break
        
        if course:
            # 打开课程详情窗口
            detail_window = CourseDetailWindow(self.root, course)
            detail_window.transient(self.root)
            detail_window.grab_set()
        else:
            messagebox.showerror("错误", f"未找到课程: {course_name}")
    
    def upload_course(self, course_name: str):
        """上传课程"""
        messagebox.showinfo("上传课程", f"开始上传课程: {course_name}")
    
    def batch_upload(self):
        """批量上传"""
        if self.course_list_frame:
            self.course_list_frame.batch_upload()
    
    def open_settings(self):
        """打开设置窗口"""
        settings_window = SettingsWindow(self.root)
        self.root.wait_window(settings_window)
    
    def manage_categories(self):
        """管理分类"""
        messagebox.showinfo("分类管理", "分类管理功能开发中...")
    
    def import_data(self):
        """导入数据"""
        messagebox.showinfo("导入数据", "数据导入功能开发中...")
    
    def export_data(self):
        """导出数据"""
        messagebox.showinfo("导出数据", "数据导出功能开发中...")
    
    def find_duplicates(self):
        """查找重复文件"""
        messagebox.showinfo("文件去重", "文件去重功能开发中...")
    
    def generate_report(self):
        """生成统计报告"""
        messagebox.showinfo("统计报告", "统计报告功能开发中...")
    
    def show_help(self):
        """显示帮助"""
        help_text = """
课程视频管理系统使用说明

1. 首次使用需要设置课程根目录
2. 点击"扫描课程"按钮扫描课程文件
3. 双击课程名称查看课程详情
4. 右键点击课程可以进行更多操作
5. 支持按分类筛选和搜索课程
6. 支持批量上传课程到服务器

更多功能正在开发中...
        """
        messagebox.showinfo("使用说明", help_text)
    
    def show_about(self):
        """显示关于信息"""
        about_text = """
课程视频管理系统 v1.0

基于Python和ttkbootstrap开发
支持课程文件管理、媒体播放、服务器上传等功能

开发时间: 2024年
        """
        messagebox.showinfo("关于", about_text)
    
    def on_closing(self):
        """程序关闭事件"""
        if messagebox.askokcancel("退出", "确定要退出程序吗？"):
            # 保存配置
            config.save_config()
            self.root.destroy()
    
    def run(self):
        """运行应用程序"""
        self.root.mainloop()

class SettingsWindow(tk.Toplevel):
    """设置窗口"""
    
    def __init__(self, parent):
        super().__init__(parent)
        self.setup_ui()
        self.center_window()
    
    def setup_ui(self):
        """设置UI"""
        self.title("设置")
        self.geometry("500x400")
        self.resizable(False, False)
        
        # 创建笔记本控件
        notebook = ttk_bs.Notebook(self)
        notebook.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        # 路径设置标签页
        self.create_path_tab(notebook)
        
        # 服务器设置标签页
        self.create_server_tab(notebook)
        
        # 界面设置标签页
        self.create_ui_tab(notebook)
        
        # 按钮框架
        button_frame = ttk_bs.Frame(self)
        button_frame.pack(fill=X, padx=10, pady=10)
        
        ttk_bs.Button(button_frame, text="确定", command=self.save_settings, bootstyle=SUCCESS).pack(side=RIGHT, padx=(5, 0))
        ttk_bs.Button(button_frame, text="取消", command=self.destroy).pack(side=RIGHT)
        ttk_bs.Button(button_frame, text="应用", command=self.apply_settings).pack(side=RIGHT, padx=(0, 5))
    
    def create_path_tab(self, notebook):
        """创建路径设置标签页"""
        path_frame = ttk_bs.Frame(notebook)
        notebook.add(path_frame, text="路径设置")
        
        # 课程根目录
        ttk_bs.Label(path_frame, text="课程根目录:").grid(row=0, column=0, sticky=W, padx=10, pady=10)
        self.course_root_var = tk.StringVar(value=config.get_course_root())
        course_root_entry = ttk_bs.Entry(path_frame, textvariable=self.course_root_var, width=50)
        course_root_entry.grid(row=0, column=1, padx=10, pady=10)
        ttk_bs.Button(path_frame, text="浏览", command=self.browse_course_root).grid(row=0, column=2, padx=10, pady=10)
        
        # 临时目录
        ttk_bs.Label(path_frame, text="临时目录:").grid(row=1, column=0, sticky=W, padx=10, pady=10)
        self.temp_dir_var = tk.StringVar(value=config.get("paths.temp_dir", "temp"))
        temp_dir_entry = ttk_bs.Entry(path_frame, textvariable=self.temp_dir_var, width=50)
        temp_dir_entry.grid(row=1, column=1, padx=10, pady=10)
        ttk_bs.Button(path_frame, text="浏览", command=self.browse_temp_dir).grid(row=1, column=2, padx=10, pady=10)
        
        # 缓存目录
        ttk_bs.Label(path_frame, text="缓存目录:").grid(row=2, column=0, sticky=W, padx=10, pady=10)
        self.cache_dir_var = tk.StringVar(value=config.get("paths.cache_dir", "data/cache"))
        cache_dir_entry = ttk_bs.Entry(path_frame, textvariable=self.cache_dir_var, width=50)
        cache_dir_entry.grid(row=2, column=1, padx=10, pady=10)
        ttk_bs.Button(path_frame, text="浏览", command=self.browse_cache_dir).grid(row=2, column=2, padx=10, pady=10)
    
    def create_server_tab(self, notebook):
        """创建服务器设置标签页"""
        server_frame = ttk_bs.Frame(notebook)
        notebook.add(server_frame, text="服务器设置")
        
        # 服务器地址
        ttk_bs.Label(server_frame, text="服务器地址:").grid(row=0, column=0, sticky=W, padx=10, pady=10)
        self.server_host_var = tk.StringVar(value=config.get("server.host", "localhost"))
        ttk_bs.Entry(server_frame, textvariable=self.server_host_var, width=30).grid(row=0, column=1, padx=10, pady=10)
        
        # 端口
        ttk_bs.Label(server_frame, text="端口:").grid(row=1, column=0, sticky=W, padx=10, pady=10)
        self.server_port_var = tk.StringVar(value=str(config.get("server.port", 8080)))
        ttk_bs.Entry(server_frame, textvariable=self.server_port_var, width=30).grid(row=1, column=1, padx=10, pady=10)
        
        # 用户名
        ttk_bs.Label(server_frame, text="用户名:").grid(row=2, column=0, sticky=W, padx=10, pady=10)
        self.server_username_var = tk.StringVar(value=config.get("server.username", ""))
        ttk_bs.Entry(server_frame, textvariable=self.server_username_var, width=30).grid(row=2, column=1, padx=10, pady=10)
        
        # 密码
        ttk_bs.Label(server_frame, text="密码:").grid(row=3, column=0, sticky=W, padx=10, pady=10)
        self.server_password_var = tk.StringVar(value=config.get("server.password", ""))
        ttk_bs.Entry(server_frame, textvariable=self.server_password_var, show="*", width=30).grid(row=3, column=1, padx=10, pady=10)
        
        # 协议
        ttk_bs.Label(server_frame, text="协议:").grid(row=4, column=0, sticky=W, padx=10, pady=10)
        self.server_protocol_var = tk.StringVar(value=config.get("server.protocol", "http"))
        protocol_combo = ttk_bs.Combobox(server_frame, textvariable=self.server_protocol_var, 
                                       values=["http", "ftp", "sftp"], state="readonly", width=27)
        protocol_combo.grid(row=4, column=1, padx=10, pady=10)
    
    def create_ui_tab(self, notebook):
        """创建界面设置标签页"""
        ui_frame = ttk_bs.Frame(notebook)
        notebook.add(ui_frame, text="界面设置")
        
        # 主题
        ttk_bs.Label(ui_frame, text="主题:").grid(row=0, column=0, sticky=W, padx=10, pady=10)
        self.ui_theme_var = tk.StringVar(value=config.get("ui.theme", "cosmo"))
        theme_combo = ttk_bs.Combobox(ui_frame, textvariable=self.ui_theme_var,
                                    values=["cosmo", "flatly", "journal", "litera", "lumen", "minty", "pulse", "sandstone", "united", "yeti"],
                                    state="readonly", width=27)
        theme_combo.grid(row=0, column=1, padx=10, pady=10)
        
        # 窗口大小
        ttk_bs.Label(ui_frame, text="窗口大小:").grid(row=1, column=0, sticky=W, padx=10, pady=10)
        self.ui_window_size_var = tk.StringVar(value=config.get("ui.window_size", "1200x800"))
        ttk_bs.Entry(ui_frame, textvariable=self.ui_window_size_var, width=30).grid(row=1, column=1, padx=10, pady=10)
        
        # 每页显示数量
        ttk_bs.Label(ui_frame, text="每页显示数量:").grid(row=2, column=0, sticky=W, padx=10, pady=10)
        self.ui_page_size_var = tk.StringVar(value=str(config.get("ui.table_page_size", 50)))
        ttk_bs.Entry(ui_frame, textvariable=self.ui_page_size_var, width=30).grid(row=2, column=1, padx=10, pady=10)
    
    def center_window(self):
        """居中显示窗口"""
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
    
    def browse_course_root(self):
        """浏览课程根目录"""
        directory = tk.filedialog.askdirectory(title="选择课程根目录")
        if directory:
            self.course_root_var.set(directory)
    
    def browse_temp_dir(self):
        """浏览临时目录"""
        directory = tk.filedialog.askdirectory(title="选择临时目录")
        if directory:
            self.temp_dir_var.set(directory)
    
    def browse_cache_dir(self):
        """浏览缓存目录"""
        directory = tk.filedialog.askdirectory(title="选择缓存目录")
        if directory:
            self.cache_dir_var.set(directory)
    
    def save_settings(self):
        """保存设置"""
        self.apply_settings()
        self.destroy()
    
    def apply_settings(self):
        """应用设置"""
        # 保存路径设置
        config.set_course_root(self.course_root_var.get())
        config.set("paths.temp_dir", self.temp_dir_var.get())
        config.set("paths.cache_dir", self.cache_dir_var.get())
        
        # 保存服务器设置
        config.set("server.host", self.server_host_var.get())
        try:
            config.set("server.port", int(self.server_port_var.get()))
        except ValueError:
            pass
        config.set("server.username", self.server_username_var.get())
        config.set("server.password", self.server_password_var.get())
        config.set("server.protocol", self.server_protocol_var.get())
        
        # 保存界面设置
        config.set("ui.theme", self.ui_theme_var.get())
        config.set("ui.window_size", self.ui_window_size_var.get())
        try:
            config.set("ui.table_page_size", int(self.ui_page_size_var.get()))
        except ValueError:
            pass
        
        # 保存配置
        config.save_config()
        
        messagebox.showinfo("设置", "设置已保存")

def main():
    """主函数"""
    try:
        # 创建必要的目录
        os.makedirs("data", exist_ok=True)
        os.makedirs("temp", exist_ok=True)
        os.makedirs("data/cache", exist_ok=True)
        
        # 创建并运行应用程序
        app = CourseVideoManager()
        app.run()
        
    except Exception as e:
        messagebox.showerror("错误", f"程序启动失败:\n{str(e)}")

if __name__ == "__main__":
    main()
