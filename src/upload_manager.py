"""
服务器上传管理模块
支持HTTP、FTP、SFTP等多种协议的文件上传
"""
import os
import threading
import time
import hashlib
from typing import List, Dict, Any, Optional, Callable
import requests
import paramiko
from ftplib import FTP, FTP_TLS
import json
from datetime import datetime
import tkinter as tk

from src.config import config
from src.course_scanner import Course, MediaFile

class UploadProgress:
    """上传进度信息"""
    
    def __init__(self, file_path: str, file_size: int):
        self.file_path = file_path
        self.file_name = os.path.basename(file_path)
        self.file_size = file_size
        self.uploaded_size = 0
        self.percentage = 0.0
        self.status = "等待中"  # 等待中、上传中、已完成、失败、暂停
        self.speed = 0  # 上传速度 (bytes/s)
        self.eta = 0  # 预计剩余时间 (秒)
        self.error_message = ""
        self.start_time = None
        self.end_time = None
    
    def update_progress(self, uploaded_size: int):
        """更新上传进度"""
        self.uploaded_size = uploaded_size
        if self.file_size > 0:
            self.percentage = (uploaded_size / self.file_size) * 100
        
        # 计算上传速度
        if self.start_time:
            elapsed_time = time.time() - self.start_time
            if elapsed_time > 0:
                self.speed = uploaded_size / elapsed_time
                
                # 计算预计剩余时间
                remaining_size = self.file_size - uploaded_size
                if self.speed > 0:
                    self.eta = remaining_size / self.speed
    
    def start_upload(self):
        """开始上传"""
        self.start_time = time.time()
        self.status = "上传中"
    
    def complete_upload(self):
        """完成上传"""
        self.end_time = time.time()
        self.status = "已完成"
        self.percentage = 100.0
        self.uploaded_size = self.file_size
    
    def fail_upload(self, error_message: str):
        """上传失败"""
        self.end_time = time.time()
        self.status = "失败"
        self.error_message = error_message
    
    def pause_upload(self):
        """暂停上传"""
        self.status = "暂停"
    
    def resume_upload(self):
        """恢复上传"""
        self.status = "上传中"

class UploadManager:
    """上传管理器"""
    
    def __init__(self):
        self.upload_queue: List[UploadProgress] = []
        self.current_uploads: Dict[str, UploadProgress] = {}
        self.upload_threads: Dict[str, threading.Thread] = {}
        self.is_uploading = False
        self.max_concurrent_uploads = 3
        self.progress_callback: Optional[Callable] = None
        self.completion_callback: Optional[Callable] = None
        
        # 上传配置
        self.server_config = config.get_server_config()
        self.retry_count = 3
        self.chunk_size = 8192  # 8KB
    
    def set_progress_callback(self, callback: Callable):
        """设置进度回调函数"""
        self.progress_callback = callback
    
    def set_completion_callback(self, callback: Callable):
        """设置完成回调函数"""
        self.completion_callback = callback
    
    def add_upload_task(self, file_path: str) -> UploadProgress:
        """添加上传任务"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")
        
        file_size = os.path.getsize(file_path)
        progress = UploadProgress(file_path, file_size)
        self.upload_queue.append(progress)
        
        return progress
    
    def add_course_upload(self, course: Course) -> List[UploadProgress]:
        """添加课程上传任务"""
        progress_list = []
        for media_file in course.media_files:
            if os.path.exists(media_file.file_path):
                progress = self.add_upload_task(media_file.file_path)
                progress_list.append(progress)
        
        return progress_list
    
    def start_upload(self, progress: UploadProgress):
        """开始上传单个文件"""
        if progress.file_path in self.current_uploads:
            return
        
        self.current_uploads[progress.file_path] = progress
        
        # 根据协议选择上传方法
        protocol = self.server_config.get("protocol", "http")
        
        if protocol == "http":
            thread = threading.Thread(target=self._upload_http, args=(progress,), daemon=True)
        elif protocol == "ftp":
            thread = threading.Thread(target=self._upload_ftp, args=(progress,), daemon=True)
        elif protocol == "sftp":
            thread = threading.Thread(target=self._upload_sftp, args=(progress,), daemon=True)
        else:
            progress.fail_upload(f"不支持的协议: {protocol}")
            return
        
        self.upload_threads[progress.file_path] = thread
        thread.start()
    
    def start_batch_upload(self):
        """开始批量上传"""
        if self.is_uploading:
            return
        
        self.is_uploading = True
        
        def upload_worker():
            while self.upload_queue and self.is_uploading:
                # 检查并发上传数量
                active_uploads = len([p for p in self.current_uploads.values() if p.status == "上传中"])
                if active_uploads >= self.max_concurrent_uploads:
                    time.sleep(0.1)
                    continue
                
                # 获取下一个上传任务
                progress = None
                for p in self.upload_queue:
                    if p.status == "等待中":
                        progress = p
                        break
                
                if progress:
                    self.start_upload(progress)
                else:
                    time.sleep(0.1)
            
            # 等待所有上传完成
            while self.current_uploads:
                time.sleep(0.1)
            
            self.is_uploading = False
            if self.completion_callback:
                self.completion_callback()
        
        threading.Thread(target=upload_worker, daemon=True).start()
    
    def pause_upload(self, progress: UploadProgress):
        """暂停上传"""
        progress.pause_upload()
    
    def resume_upload(self, progress: UploadProgress):
        """恢复上传"""
        progress.resume_upload()
    
    def cancel_upload(self, progress: UploadProgress):
        """取消上传"""
        if progress.file_path in self.current_uploads:
            del self.current_uploads[progress.file_path]
        
        if progress.file_path in self.upload_threads:
            del self.upload_threads[progress.file_path]
        
        if progress in self.upload_queue:
            self.upload_queue.remove(progress)
    
    def _upload_http(self, progress: UploadProgress):
        """HTTP上传"""
        try:
            progress.start_upload()
            
            url = f"{self.server_config['protocol']}://{self.server_config['host']}:{self.server_config['port']}{self.server_config.get('upload_path', '/upload')}"
            
            # 准备上传数据
            with open(progress.file_path, 'rb') as f:
                files = {'file': (progress.file_name, f, 'application/octet-stream')}
                data = {
                    'filename': progress.file_name,
                    'path': progress.file_path
                }
                
                # 认证信息
                auth = None
                if self.server_config.get('username') and self.server_config.get('password'):
                    auth = (self.server_config['username'], self.server_config['password'])
                
                # 发送请求
                response = requests.post(url, files=files, data=data, auth=auth, stream=True)
                
                if response.status_code == 200:
                    progress.complete_upload()
                else:
                    progress.fail_upload(f"HTTP错误: {response.status_code}")
        
        except Exception as e:
            progress.fail_upload(f"上传失败: {str(e)}")
        finally:
            if progress.file_path in self.current_uploads:
                del self.current_uploads[progress.file_path]
            if progress.file_path in self.upload_threads:
                del self.upload_threads[progress.file_path]
            
            if self.progress_callback:
                self.progress_callback(progress)
    
    def _upload_ftp(self, progress: UploadProgress):
        """FTP上传"""
        try:
            progress.start_upload()
            
            # 连接FTP服务器
            if self.server_config.get('protocol') == 'ftps':
                ftp = FTP_TLS()
            else:
                ftp = FTP()
            
            ftp.connect(self.server_config['host'], self.server_config['port'])
            ftp.login(self.server_config.get('username', ''), self.server_config.get('password', ''))
            
            if self.server_config.get('protocol') == 'ftps':
                ftp.prot_p()
            
            # 切换到上传目录
            upload_path = self.server_config.get('upload_path', '/')
            if upload_path != '/':
                try:
                    ftp.cwd(upload_path)
                except:
                    # 如果目录不存在，尝试创建
                    ftp.mkd(upload_path)
                    ftp.cwd(upload_path)
            
            # 上传文件
            with open(progress.file_path, 'rb') as f:
                def callback(data):
                    progress.update_progress(progress.uploaded_size + len(data))
                    if self.progress_callback:
                        self.progress_callback(progress)
                    return data
                
                ftp.storbinary(f'STOR {progress.file_name}', f, callback=callback, blocksize=self.chunk_size)
            
            ftp.quit()
            progress.complete_upload()
        
        except Exception as e:
            progress.fail_upload(f"FTP上传失败: {str(e)}")
        finally:
            if progress.file_path in self.current_uploads:
                del self.current_uploads[progress.file_path]
            if progress.file_path in self.upload_threads:
                del self.upload_threads[progress.file_path]
            
            if self.progress_callback:
                self.progress_callback(progress)
    
    def _upload_sftp(self, progress: UploadProgress):
        """SFTP上传"""
        try:
            progress.start_upload()
            
            # 连接SFTP服务器
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            ssh.connect(
                hostname=self.server_config['host'],
                port=self.server_config['port'],
                username=self.server_config.get('username', ''),
                password=self.server_config.get('password', '')
            )
            
            sftp = ssh.open_sftp()
            
            # 切换到上传目录
            upload_path = self.server_config.get('upload_path', '/')
            try:
                sftp.chdir(upload_path)
            except:
                # 如果目录不存在，尝试创建
                sftp.mkdir(upload_path)
                sftp.chdir(upload_path)
            
            # 上传文件
            remote_file = f"{upload_path}/{progress.file_name}"
            
            with open(progress.file_path, 'rb') as local_file:
                with sftp.open(remote_file, 'wb') as remote_file:
                    while True:
                        if progress.status == "暂停":
                            time.sleep(0.1)
                            continue
                        
                        chunk = local_file.read(self.chunk_size)
                        if not chunk:
                            break
                        
                        remote_file.write(chunk)
                        progress.update_progress(progress.uploaded_size + len(chunk))
                        
                        if self.progress_callback:
                            self.progress_callback(progress)
            
            sftp.close()
            ssh.close()
            progress.complete_upload()
        
        except Exception as e:
            progress.fail_upload(f"SFTP上传失败: {str(e)}")
        finally:
            if progress.file_path in self.current_uploads:
                del self.current_uploads[progress.file_path]
            if progress.file_path in self.upload_threads:
                del self.upload_threads[progress.file_path]
            
            if self.progress_callback:
                self.progress_callback(progress)
    
    def get_upload_statistics(self) -> Dict[str, Any]:
        """获取上传统计信息"""
        total_files = len(self.upload_queue)
        completed_files = len([p for p in self.upload_queue if p.status == "已完成"])
        failed_files = len([p for p in self.upload_queue if p.status == "失败"])
        uploading_files = len([p for p in self.upload_queue if p.status == "上传中"])
        waiting_files = len([p for p in self.upload_queue if p.status == "等待中"])
        
        total_size = sum(p.file_size for p in self.upload_queue)
        uploaded_size = sum(p.uploaded_size for p in self.upload_queue)
        
        return {
            "total_files": total_files,
            "completed_files": completed_files,
            "failed_files": failed_files,
            "uploading_files": uploading_files,
            "waiting_files": waiting_files,
            "total_size": total_size,
            "uploaded_size": uploaded_size,
            "progress_percentage": (uploaded_size / total_size * 100) if total_size > 0 else 0
        }
    
    def clear_completed_uploads(self):
        """清除已完成的上传任务"""
        self.upload_queue = [p for p in self.upload_queue if p.status != "已完成"]
    
    def retry_failed_uploads(self):
        """重试失败的上传"""
        for progress in self.upload_queue:
            if progress.status == "失败":
                progress.status = "等待中"
                progress.error_message = ""
                progress.uploaded_size = 0
                progress.percentage = 0.0

class UploadProgressWindow(tk.Toplevel):
    """上传进度窗口"""
    
    def __init__(self, parent, upload_manager: UploadManager):
        super().__init__(parent)
        self.upload_manager = upload_manager
        self.progress_items = {}
        
        self.setup_ui()
        self.center_window()
        self.start_monitoring()
    
    def setup_ui(self):
        """设置UI"""
        self.title("上传进度")
        self.geometry("800x600")
        self.resizable(True, True)
        
        # 主框架
        main_frame = ttk_bs.Frame(self)
        main_frame.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        # 统计信息
        self.create_statistics_panel(main_frame)
        
        # 上传列表
        self.create_upload_list(main_frame)
        
        # 控制按钮
        self.create_control_buttons(main_frame)
    
    def create_statistics_panel(self, parent):
        """创建统计信息面板"""
        stats_frame = ttk_bs.LabelFrame(parent, text="上传统计", padding=10)
        stats_frame.pack(fill=X, pady=(0, 10))
        
        # 统计信息标签
        self.stats_labels = {}
        stats_items = [
            ("总文件数", "total_files"),
            ("已完成", "completed_files"),
            ("上传中", "uploading_files"),
            ("等待中", "waiting_files"),
            ("失败", "failed_files"),
            ("总进度", "progress_percentage")
        ]
        
        for i, (label_text, key) in enumerate(stats_items):
            row = i // 3
            col = (i % 3) * 2
            
            ttk_bs.Label(stats_frame, text=f"{label_text}:").grid(row=row, column=col, sticky=W, padx=(0, 5), pady=2)
            label = ttk_bs.Label(stats_frame, text="0", foreground="blue")
            label.grid(row=row, column=col+1, sticky=W, padx=(0, 20), pady=2)
            self.stats_labels[key] = label
    
    def create_upload_list(self, parent):
        """创建上传列表"""
        # 列表框架
        list_frame = ttk_bs.Frame(parent)
        list_frame.pack(fill=BOTH, expand=True, pady=(0, 10))
        
        # 创建Treeview
        columns = ("文件名", "大小", "进度", "状态", "速度", "剩余时间")
        self.upload_tree = ttk_bs.Treeview(list_frame, columns=columns, show="headings", height=15)
        
        # 设置列标题和宽度
        column_widths = {
            "文件名": 200,
            "大小": 100,
            "进度": 150,
            "状态": 80,
            "速度": 100,
            "剩余时间": 100
        }
        
        for col in columns:
            self.upload_tree.heading(col, text=col)
            self.upload_tree.column(col, width=column_widths.get(col, 100), anchor=CENTER)
        
        # 滚动条
        v_scrollbar = ttk_bs.Scrollbar(list_frame, orient=VERTICAL, command=self.upload_tree.yview)
        self.upload_tree.configure(yscrollcommand=v_scrollbar.set)
        
        # 布局
        self.upload_tree.grid(row=0, column=0, sticky=NSEW)
        v_scrollbar.grid(row=0, column=1, sticky=NS)
        
        list_frame.grid_rowconfigure(0, weight=1)
        list_frame.grid_columnconfigure(0, weight=1)
        
        # 绑定右键菜单
        self.upload_tree.bind("<Button-3>", self.show_context_menu)
    
    def create_control_buttons(self, parent):
        """创建控制按钮"""
        button_frame = ttk_bs.Frame(parent)
        button_frame.pack(fill=X)
        
        ttk_bs.Button(button_frame, text="开始上传", command=self.start_upload, bootstyle=SUCCESS).pack(side=LEFT, padx=(0, 5))
        ttk_bs.Button(button_frame, text="暂停上传", command=self.pause_upload).pack(side=LEFT, padx=(0, 5))
        ttk_bs.Button(button_frame, text="重试失败", command=self.retry_failed).pack(side=LEFT, padx=(0, 5))
        ttk_bs.Button(button_frame, text="清除已完成", command=self.clear_completed).pack(side=LEFT, padx=(0, 5))
        
        ttk_bs.Button(button_frame, text="关闭", command=self.destroy).pack(side=RIGHT)
    
    def center_window(self):
        """居中显示窗口"""
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
    
    def start_monitoring(self):
        """开始监控上传进度"""
        self.update_display()
        self.after(1000, self.start_monitoring)  # 每秒更新一次
    
    def update_display(self):
        """更新显示"""
        # 更新统计信息
        stats = self.upload_manager.get_upload_statistics()
        for key, label in self.stats_labels.items():
            if key == "progress_percentage":
                label.config(text=f"{stats[key]:.1f}%")
            else:
                label.config(text=str(stats[key]))
        
        # 更新上传列表
        self.update_upload_list()
    
    def update_upload_list(self):
        """更新上传列表"""
        # 清空现有项目
        for item in self.upload_tree.get_children():
            self.upload_tree.delete(item)
        
        # 添加上传项目
        for progress in self.upload_manager.upload_queue:
            # 创建进度条
            progress_bar = self.create_progress_bar(progress.percentage)
            
            item = self.upload_tree.insert("", "end", values=(
                progress.file_name,
                self.format_file_size(progress.file_size),
                progress_bar,
                progress.status,
                self.format_speed(progress.speed),
                self.format_time(progress.eta)
            ))
            
            self.progress_items[progress.file_path] = item
    
    def create_progress_bar(self, percentage: float) -> str:
        """创建进度条文本"""
        bar_length = 20
        filled_length = int(bar_length * percentage / 100)
        bar = "█" * filled_length + "░" * (bar_length - filled_length)
        return f"[{bar}] {percentage:.1f}%"
    
    def show_context_menu(self, event):
        """显示右键菜单"""
        item = self.upload_tree.identify_row(event.y)
        if item:
            # 找到对应的上传进度
            progress = None
            for p in self.upload_manager.upload_queue:
                if p.file_path in self.progress_items and self.progress_items[p.file_path] == item:
                    progress = p
                    break
            
            if progress:
                context_menu = tk.Menu(self, tearoff=0)
                if progress.status == "上传中":
                    context_menu.add_command(label="暂停", command=lambda: self.pause_single_upload(progress))
                elif progress.status == "暂停":
                    context_menu.add_command(label="恢复", command=lambda: self.resume_single_upload(progress))
                elif progress.status == "失败":
                    context_menu.add_command(label="重试", command=lambda: self.retry_single_upload(progress))
                
                context_menu.add_command(label="取消", command=lambda: self.cancel_single_upload(progress))
                
                try:
                    context_menu.tk_popup(event.x_root, event.y_root)
                finally:
                    context_menu.grab_release()
    
    def start_upload(self):
        """开始上传"""
        self.upload_manager.start_batch_upload()
    
    def pause_upload(self):
        """暂停上传"""
        for progress in self.upload_manager.upload_queue:
            if progress.status == "上传中":
                self.upload_manager.pause_upload(progress)
    
    def retry_failed(self):
        """重试失败的上传"""
        self.upload_manager.retry_failed_uploads()
    
    def clear_completed(self):
        """清除已完成的上传"""
        self.upload_manager.clear_completed_uploads()
    
    def pause_single_upload(self, progress: UploadProgress):
        """暂停单个上传"""
        self.upload_manager.pause_upload(progress)
    
    def resume_single_upload(self, progress: UploadProgress):
        """恢复单个上传"""
        self.upload_manager.resume_upload(progress)
    
    def retry_single_upload(self, progress: UploadProgress):
        """重试单个上传"""
        progress.status = "等待中"
        progress.error_message = ""
        progress.uploaded_size = 0
        progress.percentage = 0.0
    
    def cancel_single_upload(self, progress: UploadProgress):
        """取消单个上传"""
        self.upload_manager.cancel_upload(progress)
    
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
    
    def format_speed(self, speed: float) -> str:
        """格式化速度"""
        if speed == 0:
            return "0 B/s"
        
        size_names = ["B/s", "KB/s", "MB/s", "GB/s"]
        i = 0
        while speed >= 1024 and i < len(size_names) - 1:
            speed /= 1024.0
            i += 1
        
        return f"{speed:.1f} {size_names[i]}"
    
    def format_time(self, seconds: float) -> str:
        """格式化时间"""
        if seconds == 0:
            return "--:--"
        
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = int(seconds % 60)
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes:02d}:{seconds:02d}"
