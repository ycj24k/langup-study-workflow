"""
数据库管理模块
使用SQLite存储课程和文件信息
"""
import sqlite3
import json
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
import threading

from src.config import config
from src.course_scanner import Course, MediaFile

class DatabaseManager:
    """数据库管理器"""
    
    def __init__(self, db_path: str = "data/courses.db"):
        self.db_path = db_path
        self.lock = threading.Lock()
        self.init_database()
    
    def init_database(self):
        """初始化数据库"""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 创建课程表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS courses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    course_name TEXT UNIQUE NOT NULL,
                    course_path TEXT NOT NULL,
                    total_size INTEGER DEFAULT 0,
                    file_count INTEGER DEFAULT 0,
                    creation_time TEXT,
                    modification_time TEXT,
                    category TEXT DEFAULT '未分类',
                    upload_status TEXT DEFAULT '未上传',
                    notes TEXT DEFAULT '',
                    last_scan_time TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建媒体文件表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS media_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    course_id INTEGER NOT NULL,
                    file_path TEXT UNIQUE NOT NULL,
                    file_name TEXT NOT NULL,
                    file_size INTEGER DEFAULT 0,
                    duration REAL DEFAULT 0,
                    creation_time TEXT,
                    modification_time TEXT,
                    access_time TEXT,
                    thumbnail_path TEXT,
                    importance TEXT DEFAULT '中',
                    notes TEXT DEFAULT '',
                    upload_status TEXT DEFAULT '未上传',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (course_id) REFERENCES courses (id) ON DELETE CASCADE
                )
            ''')
            
            # 创建分类表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT DEFAULT '',
                    color TEXT DEFAULT '#007bff',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建上传历史表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS upload_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT NOT NULL,
                    upload_time TEXT NOT NULL,
                    upload_status TEXT NOT NULL,
                    server_info TEXT,
                    error_message TEXT,
                    file_size INTEGER,
                    upload_duration REAL
                )
            ''')
            
            # 创建索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_courses_name ON courses (course_name)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_media_files_course_id ON media_files (course_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_media_files_path ON media_files (file_path)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_upload_history_time ON upload_history (upload_time)')
            
            # 插入默认分类
            cursor.execute('''
                INSERT OR IGNORE INTO categories (name, description, color) VALUES
                ('未分类', '默认分类', '#6c757d'),
                ('编程课程', '编程相关课程', '#007bff'),
                ('设计课程', '设计相关课程', '#28a745'),
                ('语言学习', '语言学习课程', '#ffc107'),
                ('职业技能', '职业技能培训', '#dc3545'),
                ('兴趣爱好', '兴趣爱好相关', '#6f42c1')
            ''')
            
            conn.commit()
            conn.close()
    
    def save_course(self, course: Course) -> int:
        """保存课程信息"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                # 检查课程是否已存在
                cursor.execute('SELECT id FROM courses WHERE course_name = ?', (course.course_name,))
                result = cursor.fetchone()
                
                if result:
                    # 更新现有课程
                    course_id = result[0]
                    cursor.execute('''
                        UPDATE courses SET
                            course_path = ?, total_size = ?, file_count = ?,
                            creation_time = ?, modification_time = ?,
                            category = ?, upload_status = ?, notes = ?,
                            last_scan_time = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    ''', (
                        course.course_path, course.total_size, course.file_count,
                        course.creation_time.isoformat() if course.creation_time else None,
                        course.modification_time.isoformat() if course.modification_time else None,
                        course.category, course.upload_status, course.notes,
                        datetime.now().isoformat(), course_id
                    ))
                else:
                    # 插入新课程
                    cursor.execute('''
                        INSERT INTO courses (
                            course_name, course_path, total_size, file_count,
                            creation_time, modification_time, category,
                            upload_status, notes, last_scan_time
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        course.course_name, course.course_path, course.total_size, course.file_count,
                        course.creation_time.isoformat() if course.creation_time else None,
                        course.modification_time.isoformat() if course.modification_time else None,
                        course.category, course.upload_status, course.notes,
                        datetime.now().isoformat()
                    ))
                    course_id = cursor.lastrowid
                
                # 保存媒体文件
                self._save_media_files(cursor, course_id, course.media_files)
                
                conn.commit()
                return course_id
                
            except Exception as e:
                conn.rollback()
                raise e
            finally:
                conn.close()
    
    def _save_media_files(self, cursor, course_id: int, media_files: List[MediaFile]):
        """保存媒体文件信息"""
        # 删除旧的媒体文件记录
        cursor.execute('DELETE FROM media_files WHERE course_id = ?', (course_id,))
        
        # 插入新的媒体文件记录
        for media_file in media_files:
            cursor.execute('''
                INSERT INTO media_files (
                    course_id, file_path, file_name, file_size, duration,
                    creation_time, modification_time, access_time,
                    thumbnail_path, importance, notes, upload_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                course_id, media_file.file_path, media_file.file_name, media_file.file_size,
                media_file.duration,
                media_file.creation_time.isoformat() if media_file.creation_time else None,
                media_file.modification_time.isoformat() if media_file.modification_time else None,
                media_file.access_time.isoformat() if media_file.access_time else None,
                media_file.thumbnail_path, media_file.importance, media_file.notes,
                media_file.upload_status
            ))
    
    def load_course(self, course_name: str) -> Optional[Course]:
        """加载课程信息"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                # 查询课程信息
                cursor.execute('''
                    SELECT id, course_name, course_path, total_size, file_count,
                           creation_time, modification_time, category,
                           upload_status, notes, last_scan_time
                    FROM courses WHERE course_name = ?
                ''', (course_name,))
                
                result = cursor.fetchone()
                if not result:
                    return None
                
                # 创建课程对象
                course = Course(result[2])  # course_path
                course.course_name = result[1]
                course.total_size = result[3]
                course.file_count = result[4]
                course.creation_time = datetime.fromisoformat(result[5]) if result[5] else None
                course.modification_time = datetime.fromisoformat(result[6]) if result[6] else None
                course.category = result[7]
                course.upload_status = result[8]
                course.notes = result[9]
                
                # 加载媒体文件
                course.media_files = self._load_media_files(cursor, result[0])
                
                return course
                
            except Exception as e:
                print(f"加载课程失败: {e}")
                return None
            finally:
                conn.close()
    
    def _load_media_files(self, cursor, course_id: int) -> List[MediaFile]:
        """加载媒体文件信息"""
        cursor.execute('''
            SELECT file_path, file_name, file_size, duration,
                   creation_time, modification_time, access_time,
                   thumbnail_path, importance, notes, upload_status
            FROM media_files WHERE course_id = ?
        ''', (course_id,))
        
        media_files = []
        for row in cursor.fetchall():
            media_file = MediaFile(row[0])  # file_path
            media_file.file_name = row[1]
            media_file.file_size = row[2]
            media_file.duration = row[3]
            media_file.creation_time = datetime.fromisoformat(row[4]) if row[4] else None
            media_file.modification_time = datetime.fromisoformat(row[5]) if row[5] else None
            media_file.access_time = datetime.fromisoformat(row[6]) if row[6] else None
            media_file.thumbnail_path = row[7]
            media_file.importance = row[8]
            media_file.notes = row[9]
            media_file.upload_status = row[10]
            
            media_files.append(media_file)
        
        return media_files
    
    def load_all_courses(self) -> List[Course]:
        """加载所有课程"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    SELECT id, course_name, course_path, total_size, file_count,
                           creation_time, modification_time, category,
                           upload_status, notes, last_scan_time
                    FROM courses ORDER BY course_name
                ''')
                
                courses = []
                for row in cursor.fetchall():
                    course = Course(row[2])  # course_path
                    course.course_name = row[1]
                    course.total_size = row[3]
                    course.file_count = row[4]
                    course.creation_time = datetime.fromisoformat(row[5]) if row[5] else None
                    course.modification_time = datetime.fromisoformat(row[6]) if row[6] else None
                    course.category = row[7]
                    course.upload_status = row[8]
                    course.notes = row[9]
                    
                    # 加载媒体文件
                    course.media_files = self._load_media_files(cursor, row[0])
                    
                    courses.append(course)
                
                return courses
                
            except Exception as e:
                print(f"加载所有课程失败: {e}")
                return []
            finally:
                conn.close()
    
    def delete_course(self, course_name: str) -> bool:
        """删除课程"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('DELETE FROM courses WHERE course_name = ?', (course_name,))
                conn.commit()
                return cursor.rowcount > 0
            except Exception as e:
                conn.rollback()
                print(f"删除课程失败: {e}")
                return False
            finally:
                conn.close()
    
    def update_course_category(self, course_name: str, category: str) -> bool:
        """更新课程分类"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    UPDATE courses SET category = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE course_name = ?
                ''', (category, course_name))
                conn.commit()
                return cursor.rowcount > 0
            except Exception as e:
                conn.rollback()
                print(f"更新课程分类失败: {e}")
                return False
            finally:
                conn.close()
    
    def update_media_importance(self, file_path: str, importance: str) -> bool:
        """更新媒体文件重要性"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    UPDATE media_files SET importance = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE file_path = ?
                ''', (importance, file_path))
                conn.commit()
                return cursor.rowcount > 0
            except Exception as e:
                conn.rollback()
                print(f"更新媒体文件重要性失败: {e}")
                return False
            finally:
                conn.close()
    
    def get_categories(self) -> List[Dict[str, Any]]:
        """获取所有分类"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('SELECT name, description, color FROM categories ORDER BY name')
                return [{"name": row[0], "description": row[1], "color": row[2]} for row in cursor.fetchall()]
            except Exception as e:
                print(f"获取分类失败: {e}")
                return []
            finally:
                conn.close()
    
    def add_category(self, name: str, description: str = "", color: str = "#007bff") -> bool:
        """添加分类"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    INSERT INTO categories (name, description, color)
                    VALUES (?, ?, ?)
                ''', (name, description, color))
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                return False  # 分类已存在
            except Exception as e:
                conn.rollback()
                print(f"添加分类失败: {e}")
                return False
            finally:
                conn.close()
    
    def delete_category(self, name: str) -> bool:
        """删除分类"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                # 将使用该分类的课程改为"未分类"
                cursor.execute('''
                    UPDATE courses SET category = '未分类', updated_at = CURRENT_TIMESTAMP
                    WHERE category = ?
                ''', (name,))
                
                # 删除分类
                cursor.execute('DELETE FROM categories WHERE name = ?', (name,))
                conn.commit()
                return cursor.rowcount > 0
            except Exception as e:
                conn.rollback()
                print(f"删除分类失败: {e}")
                return False
            finally:
                conn.close()
    
    def save_upload_record(self, file_path: str, upload_status: str, 
                          server_info: str = "", error_message: str = "",
                          file_size: int = 0, upload_duration: float = 0):
        """保存上传记录"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    INSERT INTO upload_history (
                        file_path, upload_time, upload_status, server_info,
                        error_message, file_size, upload_duration
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    file_path, datetime.now().isoformat(), upload_status,
                    server_info, error_message, file_size, upload_duration
                ))
                conn.commit()
            except Exception as e:
                conn.rollback()
                print(f"保存上传记录失败: {e}")
            finally:
                conn.close()
    
    def get_upload_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """获取上传历史"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    SELECT file_path, upload_time, upload_status, server_info,
                           error_message, file_size, upload_duration
                    FROM upload_history
                    ORDER BY upload_time DESC
                    LIMIT ?
                ''', (limit,))
                
                return [
                    {
                        "file_path": row[0],
                        "upload_time": row[1],
                        "upload_status": row[2],
                        "server_info": row[3],
                        "error_message": row[4],
                        "file_size": row[5],
                        "upload_duration": row[6]
                    }
                    for row in cursor.fetchall()
                ]
            except Exception as e:
                print(f"获取上传历史失败: {e}")
                return []
            finally:
                conn.close()
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            try:
                # 课程统计
                cursor.execute('SELECT COUNT(*) FROM courses')
                total_courses = cursor.fetchone()[0]
                
                cursor.execute('SELECT SUM(total_size), SUM(file_count) FROM courses')
                result = cursor.fetchone()
                total_size = result[0] or 0
                total_files = result[1] or 0
                
                # 分类统计
                cursor.execute('''
                    SELECT category, COUNT(*) FROM courses
                    GROUP BY category ORDER BY COUNT(*) DESC
                ''')
                category_stats = {row[0]: row[1] for row in cursor.fetchall()}
                
                # 上传统计
                cursor.execute('SELECT COUNT(*) FROM upload_history WHERE upload_status = "已完成"')
                completed_uploads = cursor.fetchone()[0]
                
                cursor.execute('SELECT COUNT(*) FROM upload_history WHERE upload_status = "失败"')
                failed_uploads = cursor.fetchone()[0]
                
                return {
                    "total_courses": total_courses,
                    "total_files": total_files,
                    "total_size": total_size,
                    "category_stats": category_stats,
                    "completed_uploads": completed_uploads,
                    "failed_uploads": failed_uploads
                }
            except Exception as e:
                print(f"获取统计信息失败: {e}")
                return {}
            finally:
                conn.close()
    
    def export_data(self, export_path: str) -> bool:
        """导出数据"""
        try:
            import pandas as pd
            
            with self.lock:
                conn = sqlite3.connect(self.db_path)
                
                # 导出课程数据
                courses_df = pd.read_sql_query('''
                    SELECT course_name, course_path, total_size, file_count,
                           creation_time, modification_time, category,
                           upload_status, notes, last_scan_time
                    FROM courses ORDER BY course_name
                ''', conn)
                
                # 导出媒体文件数据
                media_files_df = pd.read_sql_query('''
                    SELECT c.course_name, mf.file_path, mf.file_name, mf.file_size,
                           mf.duration, mf.creation_time, mf.modification_time,
                           mf.importance, mf.notes, mf.upload_status
                    FROM media_files mf
                    JOIN courses c ON mf.course_id = c.id
                    ORDER BY c.course_name, mf.file_name
                ''', conn)
                
                conn.close()
            
            # 保存到Excel文件
            with pd.ExcelWriter(export_path, engine='openpyxl') as writer:
                courses_df.to_excel(writer, sheet_name='课程信息', index=False)
                media_files_df.to_excel(writer, sheet_name='媒体文件', index=False)
            
            return True
            
        except Exception as e:
            print(f"导出数据失败: {e}")
            return False
    
    def import_data(self, import_path: str) -> bool:
        """导入数据"""
        try:
            import pandas as pd
            
            # 读取Excel文件
            courses_df = pd.read_excel(import_path, sheet_name='课程信息')
            media_files_df = pd.read_excel(import_path, sheet_name='媒体文件')
            
            with self.lock:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                
                # 清空现有数据
                cursor.execute('DELETE FROM media_files')
                cursor.execute('DELETE FROM courses')
                
                # 导入课程数据
                for _, row in courses_df.iterrows():
                    cursor.execute('''
                        INSERT INTO courses (
                            course_name, course_path, total_size, file_count,
                            creation_time, modification_time, category,
                            upload_status, notes, last_scan_time
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        row['course_name'], row['course_path'], row['total_size'], row['file_count'],
                        row['creation_time'], row['modification_time'], row['category'],
                        row['upload_status'], row['notes'], row['last_scan_time']
                    ))
                    course_id = cursor.lastrowid
                    
                    # 导入对应的媒体文件
                    course_media_files = media_files_df[media_files_df['course_name'] == row['course_name']]
                    for _, media_row in course_media_files.iterrows():
                        cursor.execute('''
                            INSERT INTO media_files (
                                course_id, file_path, file_name, file_size, duration,
                                creation_time, modification_time, importance, notes, upload_status
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            course_id, media_row['file_path'], media_row['file_name'],
                            media_row['file_size'], media_row['duration'],
                            media_row['creation_time'], media_row['modification_time'],
                            media_row['importance'], media_row['notes'], media_row['upload_status']
                        ))
                
                conn.commit()
                conn.close()
            
            return True
            
        except Exception as e:
            print(f"导入数据失败: {e}")
            return False

# 全局数据库管理器实例
db_manager = DatabaseManager()
