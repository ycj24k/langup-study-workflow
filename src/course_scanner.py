"""
课程文件扫描器模块
负责扫描课程目录，收集课程和媒体文件信息
"""
import os
import time
import threading
from datetime import datetime
from typing import List, Dict, Any, Optional, Callable
from pathlib import Path
import hashlib
import cv2
from PIL import Image
import mutagen
from src.config import config

class MediaFile:
    """媒体文件信息类"""
    
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.file_name = os.path.basename(file_path)
        self.file_size = 0
        self.duration = 0
        self.creation_time = None
        self.modification_time = None
        self.access_time = None
        self.thumbnail_path = None
        self.importance = "中"  # 高、中、低、无用
        self.notes = ""
        self.upload_status = "未上传"  # 未上传、已上传、部分上传
        self._load_file_info()
    
    def _load_file_info(self):
        """加载文件基本信息"""
        try:
            stat = os.stat(self.file_path)
            self.file_size = stat.st_size
            self.creation_time = datetime.fromtimestamp(stat.st_ctime)
            self.modification_time = datetime.fromtimestamp(stat.st_mtime)
            self.access_time = datetime.fromtimestamp(stat.st_atime)
            
            # 获取媒体文件时长
            self._get_duration()
            
        except Exception as e:
            print(f"加载文件信息失败 {self.file_path}: {e}")
    
    def _get_duration(self):
        """获取音视频文件时长"""
        try:
            if self.file_path.lower().endswith(('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv')):
                # 视频文件
                cap = cv2.VideoCapture(self.file_path)
                if cap.isOpened():
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                    if fps > 0:
                        self.duration = frame_count / fps
                    cap.release()
            elif self.file_path.lower().endswith(('.mp3', '.wav', '.flac', '.aac', '.ogg')):
                # 音频文件
                audio_file = mutagen.File(self.file_path)
                if audio_file is not None and hasattr(audio_file, 'info'):
                    self.duration = audio_file.info.length
        except Exception as e:
            print(f"获取文件时长失败 {self.file_path}: {e}")
    
    def generate_thumbnail(self, thumbnail_dir: str, size: tuple = (200, 150)) -> str:
        """生成视频缩略图"""
        try:
            if not self.file_path.lower().endswith(('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv')):
                return ""
            
            # 创建缩略图目录
            os.makedirs(thumbnail_dir, exist_ok=True)
            
            # 生成稳定的缩略图文件名（使用文件路径 MD5）
            abs_path = os.path.abspath(self.file_path)
            file_hash = hashlib.md5(abs_path.encode('utf-8')).hexdigest()[:12]
            thumbnail_filename = f"thumb_{file_hash}.jpg"
            thumbnail_path = os.path.join(thumbnail_dir, thumbnail_filename)
            
            # 如果缩略图已存在，直接返回
            if os.path.exists(thumbnail_path):
                self.thumbnail_path = thumbnail_path
                return thumbnail_path
            
            # 生成缩略图
            cap = cv2.VideoCapture(self.file_path)
            if cap.isOpened():
                # 跳转到视频的1/4位置
                total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                cap.set(cv2.CAP_PROP_POS_FRAMES, total_frames // 4)
                
                ret, frame = cap.read()
                if ret:
                    # 调整大小
                    frame = cv2.resize(frame, size)
                    # 保存缩略图
                    cv2.imwrite(thumbnail_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    self.thumbnail_path = thumbnail_path
                cap.release()
                return thumbnail_path
        except Exception as e:
            print(f"生成缩略图失败 {self.file_path}: {e}")
        return ""
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "file_path": self.file_path,
            "file_name": self.file_name,
            "file_size": self.file_size,
            "duration": self.duration,
            "creation_time": self.creation_time.isoformat() if self.creation_time else None,
            "modification_time": self.modification_time.isoformat() if self.modification_time else None,
            "access_time": self.access_time.isoformat() if self.access_time else None,
            "thumbnail_path": self.thumbnail_path,
            "importance": self.importance,
            "notes": self.notes,
            "upload_status": self.upload_status
        }

class Course:
    """课程信息类"""
    
    def __init__(self, course_path: str):
        self.course_path = course_path
        self.course_name = os.path.basename(course_path)
        self.media_files: List[MediaFile] = []
        self.total_size = 0
        self.file_count = 0
        self.creation_time = None
        self.modification_time = None
        self.category = "未分类"
        self.upload_status = "未上传"
        self.notes = ""
        self._load_course_info()
    
    def _load_course_info(self):
        """加载课程基本信息"""
        try:
            stat = os.stat(self.course_path)
            self.creation_time = datetime.fromtimestamp(stat.st_ctime)
            self.modification_time = datetime.fromtimestamp(stat.st_mtime)
        except Exception as e:
            print(f"加载课程信息失败 {self.course_path}: {e}")
    
    def scan_media_files(self, supported_formats: List[str], progress_callback: Optional[Callable] = None):
        """扫描课程目录中的媒体文件"""
        self.media_files = []
        self.total_size = 0
        self.file_count = 0
        
        try:
            for root, dirs, files in os.walk(self.course_path):
                for file in files:
                    file_path = os.path.join(root, file)
                    file_ext = os.path.splitext(file)[1].lower()
                    
                    if file_ext in supported_formats:
                        media_file = MediaFile(file_path)
                        self.media_files.append(media_file)
                        self.total_size += media_file.file_size
                        self.file_count += 1
                        
                        if progress_callback:
                            progress_callback(self.course_name, self.file_count)
        except Exception as e:
            print(f"扫描媒体文件失败 {self.course_path}: {e}")
    
    def generate_thumbnails(self, thumbnail_dir: str, progress_callback: Optional[Callable] = None):
        """为所有视频文件生成缩略图"""
        for i, media_file in enumerate(self.media_files):
            if media_file.file_path.lower().endswith(('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv')):
                media_file.generate_thumbnail(thumbnail_dir)
                if progress_callback:
                    progress_callback(self.course_name, i + 1, len(self.media_files))
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "course_path": self.course_path,
            "course_name": self.course_name,
            "total_size": self.total_size,
            "file_count": self.file_count,
            "creation_time": self.creation_time.isoformat() if self.creation_time else None,
            "modification_time": self.modification_time.isoformat() if self.modification_time else None,
            "category": self.category,
            "upload_status": self.upload_status,
            "notes": self.notes,
            "media_files": [media_file.to_dict() for media_file in self.media_files]
        }

class CourseScanner:
    """课程扫描器"""
    
    def __init__(self):
        self.courses: List[Course] = []
        self.is_scanning = False
        self.scan_progress_callback: Optional[Callable] = None
        self.thumbnail_progress_callback: Optional[Callable] = None
    
    def set_progress_callback(self, scan_callback: Optional[Callable] = None, 
                            thumbnail_callback: Optional[Callable] = None):
        """设置进度回调函数"""
        self.scan_progress_callback = scan_callback
        self.thumbnail_progress_callback = thumbnail_callback
    
    def scan_courses(self, course_root: str, force_rescan: bool = False) -> List[Course]:
        """扫描课程目录"""
        if self.is_scanning:
            return self.courses
        
        self.is_scanning = True
        self.courses = []
        
        try:
            if not os.path.exists(course_root):
                print(f"课程根目录不存在: {course_root}")
                return self.courses
            
            supported_formats = config.get_supported_formats()
            
            # 扫描课程目录
            for item in os.listdir(course_root):
                item_path = os.path.join(course_root, item)
                if os.path.isdir(item_path):
                    course = Course(item_path)
                    course.scan_media_files(supported_formats, self.scan_progress_callback)
                    if course.file_count > 0:  # 只添加包含媒体文件的课程
                        self.courses.append(course)
            
            # 生成缩略图
            self._generate_thumbnails()
            
        except Exception as e:
            print(f"扫描课程失败: {e}")
        finally:
            self.is_scanning = False
        
        return self.courses
    
    def _generate_thumbnails(self):
        """生成所有课程的缩略图"""
        thumbnail_dir = os.path.join(config.get("paths.cache_dir", "data/cache"), "thumbnails")
        
        for course in self.courses:
            course.generate_thumbnails(thumbnail_dir, self.thumbnail_progress_callback)
    
    def get_course_by_name(self, course_name: str) -> Optional[Course]:
        """根据课程名称获取课程"""
        for course in self.courses:
            if course.course_name == course_name:
                return course
        return None
    
    def update_course_category(self, course_name: str, category: str):
        """更新课程分类"""
        course = self.get_course_by_name(course_name)
        if course:
            course.category = category
    
    def update_media_importance(self, course_name: str, file_path: str, importance: str):
        """更新媒体文件重要性"""
        course = self.get_course_by_name(course_name)
        if course:
            for media_file in course.media_files:
                if media_file.file_path == file_path:
                    media_file.importance = importance
                    break
    
    def get_courses_by_category(self, category: str) -> List[Course]:
        """根据分类获取课程列表"""
        if category == "全部":
            return self.courses
        return [course for course in self.courses if course.category == category]
    
    def search_courses(self, keyword: str) -> List[Course]:
        """搜索课程"""
        keyword = keyword.lower()
        return [course for course in self.courses 
                if keyword in course.course_name.lower() or 
                   keyword in course.notes.lower()]
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        total_courses = len(self.courses)
        total_files = sum(course.file_count for course in self.courses)
        total_size = sum(course.total_size for course in self.courses)
        
        categories = {}
        for course in self.courses:
            category = course.category
            if category not in categories:
                categories[category] = 0
            categories[category] += 1
        
        return {
            "total_courses": total_courses,
            "total_files": total_files,
            "total_size": total_size,
            "categories": categories
        }
