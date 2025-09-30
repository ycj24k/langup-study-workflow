"""
GUI界面模块
使用ttkbootstrap创建现代化的课程管理界面
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import ttkbootstrap as ttk_bs
from ttkbootstrap.constants import *
import threading
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
import json

from src.config import config
from src.course_scanner import CourseScanner, Course, MediaFile

class CourseListFrame(ttk.Frame):
    """课程列表框架"""
    
    def __init__(self, parent, main_app):
        super().__init__(parent)
        self.main_app = main_app
        self.courses: List[Course] = []
        self.filtered_courses: List[Course] = []
        self.current_page = 1
        self.page_size = config.get("ui.table_page_size", 50)
        self.sort_column = "course_name"
        self.sort_reverse = False
        
        self.setup_ui()
        self.setup_bindings()
    
    def setup_ui(self):
        """设置UI界面"""
        # 顶部工具栏
        toolbar_frame = ttk.Frame(self)
        toolbar_frame.pack(fill=X, padx=10, pady=5)
        
        # 扫描按钮
        self.scan_btn = ttk.Button(
            toolbar_frame, 
            text="扫描课程", 
            command=self.scan_courses,
            bootstyle=PRIMARY
        )
        self.scan_btn.pack(side=LEFT, padx=(0, 5))
        
        # 刷新按钮
        self.refresh_btn = ttk.Button(
            toolbar_frame,
            text="刷新",
            command=self.refresh_courses,
            bootstyle=SECONDARY
        )
        self.refresh_btn.pack(side=LEFT, padx=(0, 5))
        
        # 上传按钮
        self.upload_btn = ttk.Button(
            toolbar_frame,
            text="批量上传",
            command=self.batch_upload,
            bootstyle=SUCCESS
        )
        self.upload_btn.pack(side=LEFT, padx=(0, 5))
        
        # 设置按钮
        self.settings_btn = ttk.Button(
            toolbar_frame,
            text="设置",
            command=self.open_settings,
            bootstyle=INFO
        )
        self.settings_btn.pack(side=LEFT, padx=(0, 5))
        
        # 分隔符
        ttk.Separator(toolbar_frame, orient=VERTICAL).pack(side=LEFT, fill=Y, padx=10)
        
        # 搜索框
        ttk.Label(toolbar_frame, text="搜索:").pack(side=LEFT, padx=(0, 5))
        self.search_var = tk.StringVar()
        self.search_var.trace('w', self.on_search_change)
        self.search_entry = ttk.Entry(toolbar_frame, textvariable=self.search_var, width=20)
        self.search_entry.pack(side=LEFT, padx=(0, 5))
        
        # 分类筛选
        ttk.Label(toolbar_frame, text="分类:").pack(side=LEFT, padx=(10, 5))
        self.category_var = tk.StringVar(value="全部")
        self.category_combo = ttk.Combobox(
            toolbar_frame, 
            textvariable=self.category_var,
            width=15,
            state="readonly"
        )
        self.category_combo.pack(side=LEFT, padx=(0, 5))
        self.category_var.trace('w', self.on_category_change)
        
        # 主内容区域
        content_frame = ttk.Frame(self)
        content_frame.pack(fill=BOTH, expand=True, padx=10, pady=5)
        
        # 课程列表表格
        self.setup_course_table(content_frame)
        
        # 底部状态栏
        self.setup_status_bar()
    
    def setup_course_table(self, parent):
        """设置课程列表表格"""
        # 表格框架
        table_frame = ttk.Frame(parent)
        table_frame.pack(fill=BOTH, expand=True)
        
        # 创建Treeview
        columns = ("课程名称", "文件数量", "总大小", "创建时间", "修改时间", "分类", "状态")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=20)
        
        # 设置列标题和宽度
        column_widths = {
            "课程名称": 200,
            "文件数量": 80,
            "总大小": 100,
            "创建时间": 120,
            "修改时间": 120,
            "分类": 100,
            "状态": 80
        }
        
        for col in columns:
            self.tree.heading(col, text=col, command=lambda c=col: self.sort_by_column(c))
            self.tree.column(col, width=column_widths.get(col, 100), anchor=CENTER)
        
        # 滚动条
        v_scrollbar = ttk.Scrollbar(table_frame, orient=VERTICAL, command=self.tree.yview)
        h_scrollbar = ttk.Scrollbar(table_frame, orient=HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set)
        
        # 布局
        self.tree.grid(row=0, column=0, sticky=NSEW)
        v_scrollbar.grid(row=0, column=1, sticky=NS)
        h_scrollbar.grid(row=1, column=0, sticky=EW)
        
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        
        # 双击事件
        self.tree.bind("<Double-1>", self.on_course_double_click)
        self.tree.bind("<Button-3>", self.on_course_right_click)
    
    def setup_status_bar(self):
        """设置状态栏"""
        status_frame = ttk.Frame(self)
        status_frame.pack(fill=X, padx=10, pady=5)
        
        # 统计信息
        self.status_label = ttk.Label(status_frame, text="就绪")
        self.status_label.pack(side=LEFT)
        
        # 分页控件
        page_frame = ttk.Frame(status_frame)
        page_frame.pack(side=RIGHT)
        
        ttk.Label(page_frame, text="第").pack(side=LEFT)
        self.page_var = tk.StringVar()
        self.page_entry = ttk.Entry(page_frame, textvariable=self.page_var, width=5)
        self.page_entry.pack(side=LEFT, padx=2)
        ttk.Label(page_frame, text="页").pack(side=LEFT)
        
        self.total_pages_label = ttk.Label(page_frame, text="/ 1")
        self.total_pages_label.pack(side=LEFT, padx=2)
        
        self.prev_btn = ttk.Button(page_frame, text="上一页", command=self.prev_page)
        self.prev_btn.pack(side=LEFT, padx=2)
        
        self.next_btn = ttk.Button(page_frame, text="下一页", command=self.next_page)
        self.next_btn.pack(side=LEFT, padx=2)
    
    def setup_bindings(self):
        """设置事件绑定"""
        self.page_var.trace('w', self.on_page_change)
    
    def scan_courses(self):
        """扫描课程"""
        course_root = config.get_course_root()
        if not course_root or not os.path.exists(course_root):
            messagebox.showerror("错误", "请先设置有效的课程根目录")
            return
        
        self.scan_btn.config(state=DISABLED, text="扫描中...")
        self.status_label.config(text="正在扫描课程...")
        
        def scan_thread():
            try:
                scanner = CourseScanner()
                scanner.set_progress_callback(self.on_scan_progress)
                self.courses = scanner.scan_courses(course_root)
                self.filtered_courses = self.courses.copy()
                
                # 更新UI
                self.after(0, self.on_scan_complete)
            except Exception as e:
                self.after(0, lambda: self.on_scan_error(str(e)))
        
        threading.Thread(target=scan_thread, daemon=True).start()
    
    def on_scan_progress(self, course_name: str, file_count: int):
        """扫描进度回调"""
        self.after(0, lambda: self.status_label.config(
            text=f"正在扫描: {course_name} ({file_count} 个文件)"
        ))
    
    def on_scan_complete(self):
        """扫描完成"""
        self.scan_btn.config(state=NORMAL, text="扫描课程")
        self.update_course_table()
        self.update_category_combo()
        self.update_status()
    
    def on_scan_error(self, error_msg: str):
        """扫描错误"""
        self.scan_btn.config(state=NORMAL, text="扫描课程")
        self.status_label.config(text="扫描失败")
        messagebox.showerror("扫描错误", f"扫描课程时发生错误:\n{error_msg}")
    
    def refresh_courses(self):
        """刷新课程列表"""
        self.scan_courses()
    
    def update_course_table(self):
        """更新课程表格"""
        # 清空表格
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # 计算分页
        total_items = len(self.filtered_courses)
        total_pages = max(1, (total_items + self.page_size - 1) // self.page_size)
        self.current_page = min(self.current_page, total_pages)
        
        start_idx = (self.current_page - 1) * self.page_size
        end_idx = min(start_idx + self.page_size, total_items)
        
        # 添加数据
        for i in range(start_idx, end_idx):
            course = self.filtered_courses[i]
            self.tree.insert("", "end", values=(
                course.course_name,
                course.file_count,
                self.format_file_size(course.total_size),
                course.creation_time.strftime("%Y-%m-%d %H:%M") if course.creation_time else "",
                course.modification_time.strftime("%Y-%m-%d %H:%M") if course.modification_time else "",
                course.category,
                course.upload_status
            ))
        
        # 更新分页信息
        self.total_pages_label.config(text=f"/ {total_pages}")
        self.page_var.set(str(self.current_page))
        self.prev_btn.config(state=NORMAL if self.current_page > 1 else DISABLED)
        self.next_btn.config(state=NORMAL if self.current_page < total_pages else DISABLED)
    
    def update_category_combo(self):
        """更新分类下拉框"""
        categories = ["全部"]
        for course in self.courses:
            if course.category not in categories:
                categories.append(course.category)
        
        self.category_combo.config(values=categories)
        if self.category_var.get() not in categories:
            self.category_var.set("全部")
    
    def update_status(self):
        """更新状态栏"""
        stats = self.get_statistics()
        status_text = f"共 {stats['total_courses']} 个课程, {stats['total_files']} 个文件, 总大小 {self.format_file_size(stats['total_size'])}"
        self.status_label.config(text=status_text)
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        total_courses = len(self.filtered_courses)
        total_files = sum(course.file_count for course in self.filtered_courses)
        total_size = sum(course.total_size for course in self.filtered_courses)
        
        return {
            "total_courses": total_courses,
            "total_files": total_files,
            "total_size": total_size
        }
    
    def format_file_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        if size_bytes == 0:
            return "0 B"
        
        size_names = ["B", "KB", "MB", "GB", "TB"]
        i = 0
        while size_bytes >= 1024 and i < len(size_names) - 1:
            size_bytes /= 1024.0
            i += 1
        
        return f"{size_bytes:.1f} {size_names[i]}"
    
    def sort_by_column(self, column: str):
        """按列排序"""
        column_map = {
            "课程名称": "course_name",
            "文件数量": "file_count",
            "总大小": "total_size",
            "创建时间": "creation_time",
            "修改时间": "modification_time",
            "分类": "category",
            "状态": "upload_status"
        }
        
        sort_key = column_map.get(column, "course_name")
        
        if self.sort_column == sort_key:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = sort_key
            self.sort_reverse = False
        
        self.filtered_courses.sort(
            key=lambda x: getattr(x, sort_key, ""),
            reverse=self.sort_reverse
        )
        self.update_course_table()
    
    def on_search_change(self, *args):
        """搜索内容变化"""
        keyword = self.search_var.get().lower()
        if not keyword:
            self.filtered_courses = self.courses.copy()
        else:
            self.filtered_courses = [
                course for course in self.courses
                if keyword in course.course_name.lower() or
                   keyword in course.category.lower() or
                   keyword in course.notes.lower()
            ]
        
        self.current_page = 1
        self.update_course_table()
        self.update_status()
    
    def on_category_change(self, *args):
        """分类筛选变化"""
        category = self.category_var.get()
        if category == "全部":
            self.filtered_courses = self.courses.copy()
        else:
            self.filtered_courses = [course for course in self.courses if course.category == category]
        
        self.current_page = 1
        self.update_course_table()
        self.update_status()
    
    def on_course_double_click(self, event):
        """课程双击事件"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            course_name = item['values'][0]
            self.main_app.open_course_detail(course_name)
    
    def on_course_right_click(self, event):
        """课程右键菜单"""
        selection = self.tree.selection()
        if selection:
            self.show_context_menu(event)
    
    def show_context_menu(self, event):
        """显示右键菜单"""
        context_menu = tk.Menu(self, tearoff=0)
        context_menu.add_command(label="查看详情", command=self.view_course_detail)
        context_menu.add_command(label="编辑分类", command=self.edit_course_category)
        context_menu.add_command(label="上传课程", command=self.upload_course)
        context_menu.add_separator()
        context_menu.add_command(label="删除课程", command=self.delete_course)
        
        try:
            context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            context_menu.grab_release()
    
    def view_course_detail(self):
        """查看课程详情"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            course_name = item['values'][0]
            self.main_app.open_course_detail(course_name)
    
    def edit_course_category(self):
        """编辑课程分类"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            course_name = item['values'][0]
            current_category = item['values'][5]
            
            new_category = simpledialog.askstring(
                "编辑分类", 
                f"请输入课程 '{course_name}' 的新分类:",
                initialvalue=current_category
            )
            
            if new_category and new_category != current_category:
                # 更新课程分类
                for course in self.courses:
                    if course.course_name == course_name:
                        course.category = new_category
                        break
                
                self.update_course_table()
                self.update_category_combo()
    
    def upload_course(self):
        """上传课程"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            course_name = item['values'][0]
            self.main_app.upload_course(course_name)
    
    def delete_course(self):
        """删除课程"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            course_name = item['values'][0]
            
            if messagebox.askyesno("确认删除", f"确定要删除课程 '{course_name}' 吗？"):
                # 从列表中移除课程
                self.courses = [course for course in self.courses if course.course_name != course_name]
                self.filtered_courses = [course for course in self.filtered_courses if course.course_name != course_name]
                
                self.update_course_table()
                self.update_category_combo()
                self.update_status()
    
    def batch_upload(self):
        """批量上传"""
        if not self.courses:
            messagebox.showwarning("警告", "没有可上传的课程")
            return
        
        # 选择要上传的课程
        upload_window = BatchUploadWindow(self, self.courses)
        self.wait_window(upload_window)
    
    def open_settings(self):
        """打开设置窗口"""
        self.main_app.open_settings()
    
    def prev_page(self):
        """上一页"""
        if self.current_page > 1:
            self.current_page -= 1
            self.update_course_table()
    
    def next_page(self):
        """下一页"""
        total_items = len(self.filtered_courses)
        total_pages = max(1, (total_items + self.page_size - 1) // self.page_size)
        if self.current_page < total_pages:
            self.current_page += 1
            self.update_course_table()
    
    def on_page_change(self, *args):
        """页码变化"""
        try:
            page = int(self.page_var.get())
            total_items = len(self.filtered_courses)
            total_pages = max(1, (total_items + self.page_size - 1) // self.page_size)
            
            if 1 <= page <= total_pages:
                self.current_page = page
                self.update_course_table()
            else:
                self.page_var.set(str(self.current_page))
        except ValueError:
            self.page_var.set(str(self.current_page))

class BatchUploadWindow(tk.Toplevel):
    """批量上传窗口"""
    
    def __init__(self, parent, courses: List[Course]):
        super().__init__(parent)
        self.courses = courses
        self.selected_courses = []
        
        self.setup_ui()
        self.center_window()
    
    def setup_ui(self):
        """设置UI"""
        self.title("批量上传课程")
        self.geometry("600x400")
        
        # 课程选择列表
        frame = ttk.Frame(self)
        frame.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        ttk.Label(frame, text="选择要上传的课程:").pack(anchor=W, pady=(0, 5))
        
        # 创建Treeview用于选择
        columns = ("选择", "课程名称", "文件数量", "总大小", "状态")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings", height=15)
        
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=100, anchor=CENTER)
        
        # 添加课程数据
        for course in self.courses:
            self.tree.insert("", "end", values=(
                "☐",  # 复选框
                course.course_name,
                course.file_count,
                self.format_file_size(course.total_size),
                course.upload_status
            ))
        
        # 滚动条
        scrollbar = ttk.Scrollbar(frame, orient=VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.pack(side=RIGHT, fill=Y)
        
        # 绑定点击事件
        self.tree.bind("<Button-1>", self.on_item_click)
        
        # 按钮框架
        button_frame = ttk.Frame(self)
        button_frame.pack(fill=X, padx=10, pady=10)
        
        ttk.Button(button_frame, text="全选", command=self.select_all).pack(side=LEFT, padx=(0, 5))
        ttk.Button(button_frame, text="全不选", command=self.select_none).pack(side=LEFT, padx=(0, 5))
        ttk.Button(button_frame, text="反选", command=self.invert_selection).pack(side=LEFT, padx=(0, 5))
        
        ttk.Button(button_frame, text="开始上传", command=self.start_upload, bootstyle=SUCCESS).pack(side=RIGHT, padx=(5, 0))
        ttk.Button(button_frame, text="取消", command=self.destroy).pack(side=RIGHT)
    
    def center_window(self):
        """居中显示窗口"""
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
    
    def on_item_click(self, event):
        """项目点击事件"""
        item = self.tree.identify_row(event.y)
        if item:
            values = list(self.tree.item(item, "values"))
            if values[0] == "☐":
                values[0] = "☑"
            else:
                values[0] = "☐"
            self.tree.item(item, values=values)
    
    def select_all(self):
        """全选"""
        for item in self.tree.get_children():
            values = list(self.tree.item(item, "values"))
            values[0] = "☑"
            self.tree.item(item, values=values)
    
    def select_none(self):
        """全不选"""
        for item in self.tree.get_children():
            values = list(self.tree.item(item, "values"))
            values[0] = "☐"
            self.tree.item(item, values=values)
    
    def invert_selection(self):
        """反选"""
        for item in self.tree.get_children():
            values = list(self.tree.item(item, "values"))
            values[0] = "☑" if values[0] == "☐" else "☐"
            self.tree.item(item, values=values)
    
    def start_upload(self):
        """开始上传"""
        selected_courses = []
        for item in self.tree.get_children():
            values = self.tree.item(item, "values")
            if values[0] == "☑":
                course_name = values[1]
                for course in self.courses:
                    if course.course_name == course_name:
                        selected_courses.append(course)
                        break
        
        if not selected_courses:
            messagebox.showwarning("警告", "请选择要上传的课程")
            return
        
        self.destroy()
        # 这里应该调用上传功能
        messagebox.showinfo("提示", f"已选择 {len(selected_courses)} 个课程进行上传")
    
    def format_file_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        if size_bytes == 0:
            return "0 B"
        
        size_names = ["B", "KB", "MB", "GB", "TB"]
        i = 0
        while size_bytes >= 1024 and i < len(size_names) - 1:
            size_bytes /= 1024.0
            i += 1
        
        return f"{size_bytes:.1f} {size_names[i]}"
