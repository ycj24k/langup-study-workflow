"""
配置文件模块
管理应用程序的各种配置参数
"""
import os
import json
from typing import Dict, Any, List

class Config:
    """配置管理类"""
    
    def __init__(self, config_file: str = "data/config.json"):
        self.config_file = config_file
        self.config = self._load_default_config()
        self.load_config()
    
    def _load_default_config(self) -> Dict[str, Any]:
        """加载默认配置"""
        return {
            "paths": {
                "course_root": "",
                "temp_dir": "temp",
                "cache_dir": "data/cache",
                "data_dir": "data"
            },
            "server": {
                "host": "localhost",
                "port": 8080,
                "username": "",
                "password": "",
                "protocol": "http",  # http, ftp, sftp
                "upload_path": "/uploads"
            },
            "ui": {
                "theme": "cosmo",  # ttkbootstrap主题
                "window_size": "1200x800",
                "table_page_size": 50,
                "thumbnail_size": (200, 150)
            },
            "media": {
                "supported_video_formats": [".mp4", ".avi", ".mov", ".mkv", ".flv", ".wmv"],
                "supported_audio_formats": [".mp3", ".wav", ".flac", ".aac", ".ogg"],
                "thumbnail_quality": 85,
                "max_file_size_mb": 5000
            },
            "scan": {
                "auto_scan_interval": 300,  # 5分钟
                "scan_threads": 4,
                "cache_duration": 3600  # 1小时
            }
        }
    
    def load_config(self):
        """从文件加载配置"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    loaded_config = json.load(f)
                    self._merge_config(self.config, loaded_config)
            except Exception as e:
                print(f"加载配置文件失败: {e}")
    
    def save_config(self):
        """保存配置到文件"""
        os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存配置文件失败: {e}")
    
    def _merge_config(self, default: Dict, loaded: Dict):
        """递归合并配置"""
        for key, value in loaded.items():
            if key in default:
                if isinstance(default[key], dict) and isinstance(value, dict):
                    self._merge_config(default[key], value)
                else:
                    default[key] = value
    
    def get(self, key_path: str, default=None):
        """获取配置值，支持点号分隔的路径"""
        keys = key_path.split('.')
        value = self.config
        try:
            for key in keys:
                value = value[key]
            return value
        except (KeyError, TypeError):
            return default
    
    def set(self, key_path: str, value: Any):
        """设置配置值"""
        keys = key_path.split('.')
        config = self.config
        for key in keys[:-1]:
            if key not in config:
                config[key] = {}
            config = config[key]
        config[keys[-1]] = value
    
    def get_course_root(self) -> str:
        """获取课程根目录"""
        return self.get("paths.course_root", "")
    
    def set_course_root(self, path: str):
        """设置课程根目录"""
        self.set("paths.course_root", path)
    
    def get_supported_formats(self) -> List[str]:
        """获取支持的媒体格式"""
        video_formats = self.get("media.supported_video_formats", [])
        audio_formats = self.get("media.supported_audio_formats", [])
        return video_formats + audio_formats
    
    def get_server_config(self) -> Dict[str, Any]:
        """获取服务器配置"""
        return self.get("server", {})
    
    def get_ui_config(self) -> Dict[str, Any]:
        """获取UI配置"""
        return self.get("ui", {})

# 全局配置实例
config = Config()
