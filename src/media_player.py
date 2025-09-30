"""
媒体播放器模块
支持音视频文件的播放和预览
"""
import tkinter as tk
from tkinter import ttk
import ttkbootstrap as ttk_bs
from ttkbootstrap.constants import *
import cv2
import threading
import time
from typing import Optional, Callable
import os
import subprocess
import platform
from PIL import Image, ImageTk
try:
    import vlc  # python-vlc 后端
except Exception:
    vlc = None

class MediaPlayer:
    """媒体播放器类"""
    
    def __init__(self, parent_frame):
        self.parent_frame = parent_frame
        self.video_capture = None
        self.current_file = None
        self.is_playing = False
        self.is_paused = False
        self.current_frame = 0
        self.total_frames = 0
        self.fps = 30
        self.play_thread = None
        self.stop_event = threading.Event()
        self.play_lock = threading.Lock()
        self.playback_speed = 1.0
        self.is_fullscreen = False
        self.last_frame_bgr = None
        self.position_callback: Optional[Callable] = None
        # VLC 后端（优先使用）
        self.use_vlc = vlc is not None
        self.vlc_instance = None
        self.vlc_player = None
        self.vlc_ui_timer = None
        # 音频播放进程
        self.audio_process = None
        # 音量控制
        self.volume = 50  # 默认音量 50%
        
        self.setup_ui()
    
    def setup_ui(self):
        """设置播放器UI"""
        # 视频显示区域
        self.video_frame = ttk_bs.Frame(self.parent_frame)
        self.video_frame.pack(fill=BOTH, expand=True, padx=5, pady=5)
        
        # 视频画布
        self.canvas = tk.Canvas(self.video_frame, bg="black", width=640, height=480)
        self.canvas.pack(fill=BOTH, expand=True)
        
        # 控制面板
        self.setup_control_panel()
    
    def setup_control_panel(self):
        """设置控制面板"""
        control_frame = ttk_bs.Frame(self.parent_frame)
        control_frame.pack(fill=X, padx=5, pady=5)
        
        # 播放/暂停按钮
        self.play_btn = ttk_bs.Button(
            control_frame, 
            text="播放", 
            command=self.toggle_play_pause,
            bootstyle=SUCCESS,
            width=8
        )
        self.play_btn.pack(side=LEFT, padx=(0, 5))
        
        # 停止按钮
        self.stop_btn = ttk_bs.Button(
            control_frame,
            text="停止",
            command=self.stop,
            bootstyle=DANGER,
            width=8
        )
        self.stop_btn.pack(side=LEFT, padx=(0, 5))
        
        # 快退 / 快进
        ttk_bs.Button(
            control_frame,
            text="⏪ -10s",
            command=lambda: self.seek_seconds(-10),
            width=8
        ).pack(side=LEFT, padx=(0, 5))
        ttk_bs.Button(
            control_frame,
            text="+10s ⏩",
            command=lambda: self.seek_seconds(10),
            width=8
        ).pack(side=LEFT, padx=(0, 5))
        
        # 进度条
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk_bs.Scale(
            control_frame,
            from_=0,
            to=100,
            variable=self.progress_var,
            orient=HORIZONTAL,
            command=self.on_progress_change,
            length=300
        )
        self.progress_bar.pack(side=LEFT, padx=10, fill=X, expand=True)
        
        # 时间标签
        self.time_label = ttk_bs.Label(control_frame, text="00:00 / 00:00")
        self.time_label.pack(side=LEFT, padx=(5, 0))
        
        # 音量控制
        ttk_bs.Label(control_frame, text="音量:").pack(side=LEFT, padx=(10, 5))
        self.volume_var = tk.DoubleVar(value=50)
        self.volume_scale = ttk_bs.Scale(
            control_frame,
            from_=0,
            to=100,
            variable=self.volume_var,
            orient=HORIZONTAL,
            length=100
        )
        self.volume_scale.pack(side=LEFT, padx=(0, 5))
        self.volume_scale.config(command=self.on_volume_change)
        
        # 倍速
        ttk_bs.Label(control_frame, text="倍速:").pack(side=LEFT, padx=(10, 5))
        speed_frame = ttk_bs.Frame(control_frame)
        speed_frame.pack(side=LEFT)
        for spd in [0.5, 1.0, 1.5, 2.0]:
            ttk_bs.Button(
                speed_frame,
                text=f"{spd}x",
                command=lambda s=spd: self.set_playback_speed(s),
                width=5
            ).pack(side=LEFT, padx=2)
        
        # 音频状态显示
        self.audio_status_label = ttk_bs.Label(control_frame, text="🔇", font=("Arial", 12))
        self.audio_status_label.pack(side=RIGHT, padx=(5, 0))
        
        # 截图 & 全屏
        ttk_bs.Button(control_frame, text="截图", command=self.take_screenshot).pack(side=RIGHT, padx=(5, 0))
        ttk_bs.Button(control_frame, text="全屏", command=self.toggle_fullscreen).pack(side=RIGHT, padx=(5, 0))
    
    def load_file(self, file_path: str):
        """加载媒体文件"""
        if not os.path.exists(file_path):
            return False
        
        # 停止当前播放
        self.stop()
        
        self.current_file = file_path
        
        # 检查文件类型
        if self.is_video_file(file_path):
            return self.load_video(file_path)
        elif self.is_audio_file(file_path):
            return self.load_audio(file_path)
        else:
            return False
    
    def is_video_file(self, file_path: str) -> bool:
        """检查是否为视频文件"""
        video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv']
        return any(file_path.lower().endswith(ext) for ext in video_extensions)
    
    def is_audio_file(self, file_path: str) -> bool:
        """检查是否为音频文件"""
        audio_extensions = ['.mp3', '.wav', '.flac', '.aac', '.ogg']
        return any(file_path.lower().endswith(ext) for ext in audio_extensions)
    
    def _vlc_load(self, file_path: str) -> bool:
        """使用 VLC 加载视频文件（支持音频）"""
        try:
            if not vlc:
                print("VLC 库不可用")
                return False
            
            # 尝试创建 VLC 实例
            try:
                self.vlc_instance = vlc.Instance(['--intf', 'dummy', '--no-video-title-show', '--quiet'])
                self.vlc_player = self.vlc_instance.media_player_new()
                media = self.vlc_instance.media_new(file_path)
                self.vlc_player.set_media(media)
                
                # 获取视频信息
                self.vlc_player.play()
                time.sleep(1.0)  # 增加等待时间
                
                length_ms = self.vlc_player.get_length()
                if length_ms and length_ms > 0:
                    self.total_frames = int(length_ms * 30 / 1000)  # 假设30fps
                    self.current_frame = 0
                    print(f"VLC 加载成功: {file_path}, 时长: {length_ms/1000:.1f}秒 (支持音频)")
                    # 设置初始音量
                    try:
                        self.vlc_player.audio_set_volume(int(self.volume))
                    except Exception as e:
                        print(f"设置 VLC 初始音量失败: {e}")
                    # 初始化音频状态
                    self.update_audio_status()
                    return True
                else:
                    print("VLC 无法获取媒体信息，回退到 OpenCV")
                    self.vlc_player.stop()
                    self.vlc_player = None
                    self.vlc_instance = None
                    return False
            except Exception as vlc_error:
                print(f"VLC 初始化失败: {vlc_error}")
                self.use_vlc = False
                return False
                
        except Exception as e:
            print(f"VLC 加载失败: {e}")
            self.use_vlc = False
            return False

    def _start_audio_background(self, file_path: str):
        """启动后台音频播放（系统播放器）"""
        try:
            if self.audio_process:
                self._stop_audio_background()
            
            # 根据操作系统选择合适的播放器
            system = platform.system().lower()
            if system == "windows":
                # Windows 使用 Windows Media Player
                cmd = ["wmplayer", file_path]
            elif system == "darwin":  # macOS
                cmd = ["afplay", file_path]
            else:  # Linux
                cmd = ["ffplay", "-nodisp", "-autoexit", file_path]
            
            # 启动后台音频播放
            self.audio_process = subprocess.Popen(
                cmd, 
                stdout=subprocess.DEVNULL, 
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if system == "windows" else 0
            )
            print(f"后台音频播放已启动: {file_path}")
            return True
        except Exception as e:
            print(f"启动后台音频播放失败: {e}")
            return False
    
    def _stop_audio_background(self):
        """停止后台音频播放"""
        try:
            if self.audio_process:
                self.audio_process.terminate()
                self.audio_process = None
                print("后台音频播放已停止")
        except Exception as e:
            print(f"停止后台音频播放失败: {e}")

    def load_video(self, file_path: str) -> bool:
        """加载视频文件"""
        try:
            # 优先 VLC（支持音频）
            if self.use_vlc and vlc:
                if self._vlc_load(file_path):
                    return True
                print("VLC 加载失败，回退到 OpenCV + 系统音频")
            
            # OpenCV 兜底 + 系统音频播放
            if self.video_capture:
                self.video_capture.release()
                
            self.video_capture = cv2.VideoCapture(file_path)
            if not self.video_capture.isOpened():
                return False
            self.total_frames = int(self.video_capture.get(cv2.CAP_PROP_FRAME_COUNT))
            self.fps = self.video_capture.get(cv2.CAP_PROP_FPS)
            ret, frame = self.video_capture.read()
            if ret:
                self.display_frame(frame)
            
            # 启动后台音频播放
            self._start_audio_background(file_path)
            print(f"OpenCV 加载成功: {file_path} (视频) + 系统音频播放")
            # 初始化音频状态
            self.update_audio_status()
            return True
        except Exception as e:
            print(f"加载视频文件失败: {e}")
            return False
    
    def load_audio(self, file_path: str) -> bool:
        """加载音频文件"""
        # 音频文件暂时显示占位符
        self.canvas.delete("all")
        self.canvas.create_text(
            self.canvas.winfo_width() // 2,
            self.canvas.winfo_height() // 2,
            text=f"音频文件: {os.path.basename(file_path)}",
            fill="white",
            font=("Arial", 16)
        )
        return True
    
    def display_frame(self, frame):
        """显示视频帧"""
        try:
            # 调整画布大小
            canvas_width = self.canvas.winfo_width()
            canvas_height = self.canvas.winfo_height()
            
            if canvas_width <= 1 or canvas_height <= 1:
                return
            
            # 计算缩放比例
            frame_height, frame_width = frame.shape[:2]
            scale_x = canvas_width / frame_width
            scale_y = canvas_height / frame_height
            scale = min(scale_x, scale_y)
            
            new_width = int(frame_width * scale)
            new_height = int(frame_height * scale)
            
            # 调整帧大小
            resized_frame = cv2.resize(frame, (new_width, new_height))
            # 记录最近帧（用于截图）
            self.last_frame_bgr = resized_frame.copy()
            
            # 转换为RGB
            rgb_frame = cv2.cvtColor(resized_frame, cv2.COLOR_BGR2RGB)
            
            # 转换为PIL图像
            pil_image = Image.fromarray(rgb_frame)
            photo = ImageTk.PhotoImage(pil_image)
            
            # 显示图像
            self.canvas.delete("all")
            x = (canvas_width - new_width) // 2
            y = (canvas_height - new_height) // 2
            self.canvas.create_image(x, y, anchor=NW, image=photo)
            
            # 保持引用
            self.canvas.image = photo
            
        except Exception as e:
            print(f"显示帧失败: {e}")
    
    def toggle_play_pause(self):
        """切换播放/暂停"""
        if not self.current_file:
            return
        
        if self.is_playing:
            self.pause()
        else:
            self.play()
    
    def play(self):
        """播放"""
        if not self.current_file:
            return
            
        with self.play_lock:
            # 优先使用 VLC（支持音频）
            if self.use_vlc and self.vlc_player:
                try:
                    self.vlc_player.play()
                    self.is_playing = True
                    self.is_paused = False
                    self.play_btn.config(text="暂停")
                    # 启动进度更新线程
                    if not self.vlc_ui_timer or not self.vlc_ui_timer.is_alive():
                        self.vlc_ui_timer = threading.Thread(target=self.update_vlc_progress, daemon=True)
                        self.vlc_ui_timer.start()
                    return
                except Exception as e:
                    print(f"VLC 播放失败: {e}")
                    self.use_vlc = False
            
            # 回退到 OpenCV（仅视频）
            if not self.video_capture:
                return
                
            # 已有线程则仅恢复
            if self.play_thread and self.play_thread.is_alive():
                self.is_paused = False
                self.is_playing = True
                self.play_btn.config(text="暂停")
                return
            self.stop_event.clear()
            self.is_playing = True
            self.is_paused = False
            self.play_btn.config(text="暂停")
            self.play_thread = threading.Thread(target=self.play_video, daemon=True)
            self.play_thread.start()
    
    def pause(self):
        """暂停"""
        if self.use_vlc and self.vlc_player:
            try:
                self.vlc_player.pause()
                self.is_paused = True
                self.play_btn.config(text="播放")
                return
            except Exception as e:
                print(f"VLC 暂停失败: {e}")
        
        # 暂停后台音频播放
        if self.audio_process:
            try:
                system = platform.system().lower()
                if system == "windows":
                    self.audio_process.send_signal(subprocess.signal.CTRL_BREAK_EVENT)
                else:
                    self.audio_process.send_signal(subprocess.signal.SIGSTOP)
            except Exception as e:
                print(f"暂停音频播放失败: {e}")
        
        self.is_playing = False
        self.is_paused = True
        self.play_btn.config(text="播放")
    
    def stop(self):
        """停止"""
        if self.use_vlc and self.vlc_player:
            try:
                self.vlc_player.stop()
                self.vlc_player.set_time(0)  # 重置到开始位置
            except Exception as e:
                print(f"VLC 停止失败: {e}")
        
        # 停止后台音频播放
        self._stop_audio_background()
        
        self.is_playing = False
        self.is_paused = False
        self.current_frame = 0
        self.play_btn.config(text="播放")
        self.stop_event.set()
        
        # 等待播放线程结束，避免资源竞争
        if self.play_thread and self.play_thread.is_alive():
            try:
                self.play_thread.join(timeout=0.5)
            except Exception:
                pass
                
        if self.video_capture:
            try:
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.video_capture.read()
                if ret:
                    self.display_frame(frame)
            except Exception:
                pass
    
    def update_vlc_progress(self):
        """更新 VLC 播放进度"""
        try:
            while self.is_playing and self.vlc_player and not self.stop_event.is_set():
                try:
                    # 获取当前播放时间
                    current_time = self.vlc_player.get_time()
                    total_time = self.vlc_player.get_length()
                    
                    if total_time > 0:
                        # 更新进度条
                        progress = (current_time / total_time) * 100
                        self.canvas.after(0, lambda: self.progress_var.set(progress))
                        
                        # 更新时间显示
                        current_str = self.format_duration(current_time / 1000)
                        total_str = self.format_duration(total_time / 1000)
                        self.canvas.after(0, lambda: self.time_label.config(text=f"{current_str} / {total_str}"))
                        
                        # 检查播放是否结束
                        state = self.vlc_player.get_state()
                        if state == vlc.State.Ended:
                            self.canvas.after(0, lambda: self.stop())
                            break
                    
                    time.sleep(0.1)  # 更新频率
                except Exception as e:
                    print(f"VLC 进度更新失败: {e}")
                    break
        except Exception as e:
            print(f"VLC 进度线程异常: {e}")
    
    def play_video(self):
        """播放视频线程"""
        try:
            while self.is_playing and self.video_capture and not self.stop_event.is_set():
                if self.is_paused:
                    time.sleep(0.1)
                    continue
                try:
                    ret, frame = self.video_capture.read()
                except cv2.error as e:
                    print(f"OpenCV 读取失败: {e}")
                    self.is_playing = False
                    break
                except Exception as e:
                    print(f"读取帧异常: {e}")
                    self.is_playing = False
                    break
                if not ret:
                    # 视频结束或读取失败
                    self.is_playing = False
                    self.canvas.after(0, lambda: self.play_btn.config(text="播放"))
                    break
                # 显示帧
                self.canvas.after(0, lambda f=frame: self.display_frame(f))
                # 更新进度
                self.current_frame += 1
                if self.total_frames > 0:
                    progress = (self.current_frame / self.total_frames) * 100
                    self.canvas.after(0, lambda p=progress: self.progress_var.set(p))
                    current_time = self.current_frame / self.fps if self.fps > 0 else 0
                    total_time = self.total_frames / self.fps if self.fps > 0 else 0
                    time_text = f"{self.format_time(current_time)} / {self.format_time(total_time)}"
                    self.canvas.after(0, lambda t=time_text: self.time_label.config(text=t))
                if self.position_callback:
                    self.canvas.after(0, lambda: self.position_callback(self.current_frame, self.total_frames))
                time.sleep((1.0 / self.fps if self.fps > 0 else 0.033) / max(self.playback_speed, 0.1))
        finally:
            # 线程退出时复位按钮文本
            self.canvas.after(0, lambda: self.play_btn.config(text="播放"))
    
    def on_progress_change(self, value):
        """进度条变化事件"""
        if not self.video_capture:
            return
        
        try:
            progress = float(value)
            if self.total_frames > 0:
                frame_number = int((progress / 100) * self.total_frames)
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
                self.current_frame = frame_number
                # 若暂停或未播放时拖动，立即刷新一帧
                if not self.is_playing or self.is_paused:
                    ret, frame = self.video_capture.read()
                    if ret:
                        self.display_frame(frame)
        except Exception as e:
            print(f"进度条变化处理失败: {e}")
    
    def on_volume_change(self, value):
        """音量变化回调"""
        try:
            self.volume = float(value)
            print(f"音量设置为: {self.volume}%")
            
            # 更新 VLC 音量
            if self.use_vlc and self.vlc_player:
                try:
                    vlc_volume = int(self.volume)  # VLC 音量范围 0-100
                    self.vlc_player.audio_set_volume(vlc_volume)
                    print(f"VLC 音量已设置为: {vlc_volume}")
                except Exception as e:
                    print(f"设置 VLC 音量失败: {e}")
            
            # 更新音频状态显示
            self.update_audio_status()
        except Exception as e:
            print(f"音量设置失败: {e}")
    
    def update_audio_status(self):
        """更新音频状态显示"""
        try:
            if self.use_vlc and self.vlc_player:
                self.audio_status_label.config(text="🔊" if self.volume > 0 else "🔇")
            elif self.audio_process:
                self.audio_status_label.config(text="🔊" if self.volume > 0 else "🔇")
            else:
                self.audio_status_label.config(text="🔇")
        except Exception as e:
            print(f"更新音频状态失败: {e}")
    
    def format_time(self, seconds: float) -> str:
        """格式化时间"""
        minutes = int(seconds // 60)
        seconds = int(seconds % 60)
        return f"{minutes:02d}:{seconds:02d}"
    
    def set_position_callback(self, callback: Callable):
        """设置位置回调函数"""
        self.position_callback = callback
    
    def set_playback_speed(self, speed: float):
        """设置播放倍速"""
        try:
            self.playback_speed = max(0.1, float(speed))
        except Exception:
            self.playback_speed = 1.0

    def seek_seconds(self, seconds: int):
        """按秒快退/快进"""
        try:
            # 优先使用 VLC
            if self.use_vlc and self.vlc_player is not None:
                try:
                    total_ms = self.vlc_player.get_length()
                    cur_ms = self.vlc_player.get_time()
                    
                    if total_ms and total_ms > 0 and cur_ms is not None:
                        target = int(cur_ms + seconds * 1000)
                        target = max(0, min(total_ms - 100, target))  # 留一点余量
                        self.vlc_player.set_time(target)
                        print(f"VLC 快进/快退: {seconds}秒, 目标位置: {target/1000:.1f}秒")
                        return
                    else:
                        print("VLC 无法获取时间信息，回退到 OpenCV")
                except Exception as e:
                    print(f"VLC 快进/快退失败: {e}")
                    self.use_vlc = False
            
            # 回退到 OpenCV（增强错误处理）
            if not self.video_capture:
                print("视频捕获对象不存在")
                return
                
            if self.total_frames <= 0 or self.fps <= 0:
                print("视频信息不完整，无法快进")
                return
                
            target = int(self.current_frame + seconds * self.fps)
            target = max(0, min(self.total_frames - 1, target))
            
            try:
                # 设置帧位置
                success = self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, target)
                if not success:
                    print("设置帧位置失败")
                    return
                    
                self.current_frame = target
                ret, frame = self.video_capture.read()
                
                if ret and frame is not None:
                    self.display_frame(frame)
                    if self.total_frames > 0:
                        progress = (self.current_frame / self.total_frames) * 100
                        self.progress_var.set(progress)
                    print(f"OpenCV 快进/快退: {seconds}秒, 帧: {self.current_frame}")
                else:
                    print("读取帧失败")
                    
            except cv2.error as cv_error:
                print(f"OpenCV 快进/快退失败: {cv_error}")
            except Exception as e:
                print(f"快进/快退异常: {e}")
                
        except Exception as e:
            print(f"快进/快退总体失败: {e}")

    def take_screenshot(self):
        """截图当前帧到 data/cache/snapshots"""
        try:
            os.makedirs("data/cache/snapshots", exist_ok=True)
            frame = self.last_frame_bgr
            if frame is None and self.video_capture:
                ret, f = self.video_capture.read()
                if ret:
                    frame = f
            if frame is None:
                return
            ts = time.strftime("%Y%m%d_%H%M%S")
            fname = os.path.join("data/cache/snapshots", f"snap_{ts}.jpg")
            cv2.imwrite(fname, frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            try:
                ttk_bs.Messagebox.ok("截图已保存", f"路径: {fname}")
            except Exception:
                pass
        except Exception as e:
            print(f"截图失败: {e}")

    def toggle_fullscreen(self):
        """切换全屏"""
        try:
            top = self.parent_frame.winfo_toplevel()
            self.is_fullscreen = not self.is_fullscreen
            try:
                top.attributes("-fullscreen", self.is_fullscreen)
            except Exception:
                top.wm_attributes("-fullscreen", self.is_fullscreen)
        except Exception as e:
            print(f"切换全屏失败: {e}")

    def cleanup(self):
        """清理资源"""
        self.stop()
        if self.video_capture:
            self.video_capture.release()
            self.video_capture = None
        
        # 清理 VLC 资源
        if self.vlc_player:
            try:
                self.vlc_player.stop()
                self.vlc_player = None
            except Exception:
                pass
        
        if self.vlc_instance:
            try:
                self.vlc_instance = None
            except Exception:
                pass
        
        # 清理音频进程
        self._stop_audio_background()

class CourseDetailWindow(tk.Toplevel):
    """课程详情窗口"""
    
    def __init__(self, parent, course):
        super().__init__(parent)
        self.course = course
        self.media_player = None
        self.selected_files = []
        
        self.setup_ui()
        self.center_window()
        self.load_course_data()
    
    def setup_ui(self):
        """设置UI"""
        self.title(f"课程详情 - {self.course.course_name}")
        self.geometry("1000x700")
        self.resizable(True, True)
        # 整窗体黑色背景，避免主题默认底色露出
        try:
            self.configure(bg="#000000")
        except Exception:
            pass
        
        # 创建主框架（黑色背景，去除外边距，避免白边）
        main_frame = tk.Frame(self, bg="#000000")
        main_frame.pack(fill=BOTH, expand=True, padx=0, pady=0)
        
        # 左侧文件列表
        self.create_file_list(main_frame)
        
        # 右侧预览区域
        self.create_preview_area(main_frame)
        
        # 底部工具栏
        self.create_toolbar()
    
    def create_file_list(self, parent):
        """创建文件列表"""
        # 左侧框架 - 调整宽度比例
        left_frame = ttk_bs.Frame(parent)
        left_frame.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 5))
        left_frame.configure(width=350)  # 减小左侧宽度，给右侧更多空间
        
        # 文件列表标题
        title_frame = ttk_bs.Frame(left_frame)
        title_frame.pack(fill=X, pady=(0, 5))
        
        ttk_bs.Label(title_frame, text="媒体文件列表", font=("Arial", 12, "bold")).pack(side=LEFT)
        
        # 统计信息
        stats_text = f"共 {len(self.course.media_files)} 个文件"
        ttk_bs.Label(title_frame, text=stats_text).pack(side=RIGHT)
        
        # 文件列表表格
        self.create_file_table(left_frame)
        
        # 批量操作按钮
        batch_frame = ttk_bs.Frame(left_frame)
        batch_frame.pack(fill=X, pady=(5, 0))
        
        ttk_bs.Button(batch_frame, text="全选", command=self.select_all_files).pack(side=LEFT, padx=(0, 5))
        ttk_bs.Button(batch_frame, text="全不选", command=self.deselect_all_files).pack(side=LEFT, padx=(0, 5))
        ttk_bs.Button(batch_frame, text="反选", command=self.invert_selection).pack(side=LEFT, padx=(0, 5))
        
        ttk_bs.Button(batch_frame, text="批量标记重要性", command=self.batch_mark_importance).pack(side=RIGHT, padx=(5, 0))
        ttk_bs.Button(batch_frame, text="批量上传", command=self.batch_upload_files).pack(side=RIGHT, padx=(0, 5))
    
    def create_file_table(self, parent):
        """创建文件表格"""
        # 表格框架
        table_frame = ttk_bs.Frame(parent)
        table_frame.pack(fill=BOTH, expand=True)
        
        # 创建Treeview
        columns = ("选择", "文件名", "大小", "时长", "重要性", "状态", "预览")
        self.file_tree = ttk_bs.Treeview(table_frame, columns=columns, show="headings", height=15)
        
        # 设置列标题和宽度
        column_widths = {
            "选择": 50,
            "文件名": 180,
            "大小": 70,
            "时长": 70,
            "重要性": 70,
            "状态": 70,
            "预览": 60
        }
        
        for col in columns:
            self.file_tree.heading(col, text=col)
            self.file_tree.column(col, width=column_widths.get(col, 100), anchor=CENTER)
        
        # 滚动条
        v_scrollbar = ttk_bs.Scrollbar(table_frame, orient=VERTICAL, command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=v_scrollbar.set)
        
        # 布局
        self.file_tree.grid(row=0, column=0, sticky=NSEW)
        v_scrollbar.grid(row=0, column=1, sticky=NS)
        
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        
        # 绑定事件
        self.file_tree.bind("<Double-1>", self.on_file_double_click)
        self.file_tree.bind("<Button-1>", self.on_file_click)
        self.file_tree.bind("<Button-3>", self.on_file_right_click)
    
    def create_preview_area(self, parent):
        """创建预览区域"""
        # 右侧框架 - 占据剩余空间，黑色背景（去掉内边距）
        right_frame = tk.Frame(parent, bg="#000000")
        right_frame.pack(side=RIGHT, fill=BOTH, expand=True, padx=0)
        
        # 预览标题
        title_frame = tk.Frame(right_frame, bg="#000000")
        title_frame.pack(fill=X, pady=(0, 5))
        
        tk.Label(title_frame, text="预览", font=("Arial", 12, "bold"), bg="#000000", fg="#ffffff").pack(side=LEFT)
        
        # 操作提示
        tip_label = tk.Label(title_frame, text="双击文件名或点击'预览'按钮加载视频", 
                            font=("Arial", 9), bg="#000000", fg="gray")
        tip_label.pack(side=RIGHT)
        
        # 媒体播放器 - 使用tk.Frame确保黑色背景
        player_frame = tk.Frame(right_frame, bg="#000000")
        player_frame.pack(fill=BOTH, expand=True)
        
        # 导入稳定播放器
        from src.stable_media_player import StableMediaPlayer
        self.media_player = StableMediaPlayer(player_frame)
        
        # 文件信息面板
        self.create_file_info_panel(right_frame)
    
    def create_file_info_panel(self, parent):
        """创建文件信息面板"""
        info_frame = ttk_bs.LabelFrame(parent, text="文件信息", padding=10)
        info_frame.pack(fill=X, pady=(5, 0))
        
        # 文件信息标签
        self.info_labels = {}
        info_items = [
            ("文件名", "file_name"),
            ("文件路径", "file_path"),
            ("文件大小", "file_size"),
            ("时长", "duration"),
            ("创建时间", "creation_time"),
            ("修改时间", "modification_time"),
            ("重要性", "importance"),
            ("备注", "notes")
        ]
        
        for i, (label_text, key) in enumerate(info_items):
            row = i // 2
            col = (i % 2) * 2
            
            ttk_bs.Label(info_frame, text=f"{label_text}:").grid(row=row, column=col, sticky=W, padx=(0, 5), pady=2)
            label = ttk_bs.Label(info_frame, text="", foreground="blue")
            label.grid(row=row, column=col+1, sticky=W, padx=(0, 20), pady=2)
            self.info_labels[key] = label
    
    def create_toolbar(self):
        """创建工具栏"""
        toolbar_frame = ttk_bs.Frame(self)
        toolbar_frame.pack(fill=X, padx=5, pady=5)
        
        # 课程信息
        course_info = f"课程: {self.course.course_name} | 文件数: {self.course.file_count} | 总大小: {self.format_file_size(self.course.total_size)}"
        ttk_bs.Label(toolbar_frame, text=course_info).pack(side=LEFT)
        
        # 操作按钮
        ttk_bs.Button(toolbar_frame, text="关闭", command=self.destroy).pack(side=RIGHT)
        ttk_bs.Button(toolbar_frame, text="上传课程", command=self.upload_course, bootstyle=SUCCESS).pack(side=RIGHT, padx=(0, 5))
    
    def center_window(self):
        """居中显示窗口"""
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
    
    def load_course_data(self):
        """加载课程数据"""
        # 清空表格
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)
        
        # 添加文件数据
        for media_file in self.course.media_files:
            self.file_tree.insert("", "end", values=(
                "☐",  # 选择状态
                media_file.file_name,
                self.format_file_size(media_file.file_size),
                self.format_duration(media_file.duration),
                media_file.importance,
                media_file.upload_status,
                "预览"  # 预览按钮
            ))
    
    def on_file_click(self, event):
        """文件点击事件"""
        item = self.file_tree.identify_row(event.y)
        if item:
            # 检查点击的是哪一列
            column = self.file_tree.identify_column(event.x)
            column_index = int(column.replace('#', '')) - 1
            
            if column_index == 0:  # 选择列
                # 切换选择状态
                values = list(self.file_tree.item(item, "values"))
                if values[0] == "☐":
                    values[0] = "☑"
                    self.selected_files.append(item)
                else:
                    values[0] = "☐"
                    if item in self.selected_files:
                        self.selected_files.remove(item)
                self.file_tree.item(item, values=values)
            elif column_index == 6:  # 预览列
                # 预览视频
                self.preview_file(item)
    
    def on_file_double_click(self, event):
        """文件双击事件"""
        item = self.file_tree.identify_row(event.y)
        if item:
            values = self.file_tree.item(item, "values")
            file_name = values[1]
            
            # 找到对应的媒体文件
            for media_file in self.course.media_files:
                if media_file.file_name == file_name:
                    self.play_media_file(media_file)
                    break
    
    def on_file_right_click(self, event):
        """文件右键菜单"""
        item = self.file_tree.identify_row(event.y)
        if item:
            self.show_file_context_menu(event, item)
    
    def show_file_context_menu(self, event, item):
        """显示文件右键菜单"""
        context_menu = tk.Menu(self, tearoff=0)
        context_menu.add_command(label="播放", command=lambda: self.play_selected_file(item))
        context_menu.add_command(label="标记重要性", command=lambda: self.mark_importance(item))
        context_menu.add_separator()
        context_menu.add_command(label="上传文件", command=lambda: self.upload_file(item))
        context_menu.add_command(label="删除文件", command=lambda: self.delete_file(item))
        
        try:
            context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            context_menu.grab_release()
    
    def preview_file(self, item):
        """预览文件"""
        values = self.file_tree.item(item, "values")
        file_name = values[1]
        
        # 找到对应的媒体文件
        for media_file in self.course.media_files:
            if media_file.file_name == file_name:
                self.play_media_file(media_file)
                break
    
    def play_media_file(self, media_file):
        """播放媒体文件"""
        if self.media_player:
            # 检查文件是否存在
            if not os.path.exists(media_file.file_path):
                messagebox.showerror("错误", f"文件不存在: {media_file.file_path}")
                return
            
            # 加载视频文件
            success = self.media_player.load_video(media_file.file_path)
            if success:
                self.update_file_info(media_file)
                print(f"[信息] 已加载视频: {media_file.file_name}")
            else:
                messagebox.showerror("错误", f"无法加载视频: {media_file.file_name}")
    
    def play_selected_file(self, item):
        """播放选中的文件"""
        values = self.file_tree.item(item, "values")
        file_name = values[1]
        
        for media_file in self.course.media_files:
            if media_file.file_name == file_name:
                self.play_media_file(media_file)
                break
    
    def update_file_info(self, media_file):
        """更新文件信息显示"""
        self.info_labels["file_name"].config(text=media_file.file_name)
        self.info_labels["file_path"].config(text=media_file.file_path)
        self.info_labels["file_size"].config(text=self.format_file_size(media_file.file_size))
        self.info_labels["duration"].config(text=self.format_duration(media_file.duration))
        self.info_labels["creation_time"].config(text=media_file.creation_time.strftime("%Y-%m-%d %H:%M:%S") if media_file.creation_time else "")
        self.info_labels["modification_time"].config(text=media_file.modification_time.strftime("%Y-%m-%d %H:%M:%S") if media_file.modification_time else "")
        self.info_labels["importance"].config(text=media_file.importance)
        self.info_labels["notes"].config(text=media_file.notes)
    
    def mark_importance(self, item):
        """标记文件重要性"""
        values = self.file_tree.item(item, "values")
        file_name = values[1]
        current_importance = values[4]
        
        # 创建重要性选择对话框
        importance_window = ImportanceDialog(self, current_importance)
        self.wait_window(importance_window)
        
        if importance_window.result:
            new_importance = importance_window.result
            # 更新文件重要性
            for media_file in self.course.media_files:
                if media_file.file_name == file_name:
                    media_file.importance = new_importance
                    break
            
            # 更新表格显示
            values[4] = new_importance
            self.file_tree.item(item, values=values)
    
    def select_all_files(self):
        """全选文件"""
        self.selected_files = []
        for item in self.file_tree.get_children():
            values = list(self.file_tree.item(item, "values"))
            values[0] = "☑"
            self.file_tree.item(item, values=values)
            self.selected_files.append(item)
    
    def deselect_all_files(self):
        """全不选文件"""
        self.selected_files = []
        for item in self.file_tree.get_children():
            values = list(self.file_tree.item(item, "values"))
            values[0] = "☐"
            self.file_tree.item(item, values=values)
    
    def invert_selection(self):
        """反选文件"""
        for item in self.file_tree.get_children():
            values = list(self.file_tree.item(item, "values"))
            if values[0] == "☐":
                values[0] = "☑"
                if item not in self.selected_files:
                    self.selected_files.append(item)
            else:
                values[0] = "☐"
                if item in self.selected_files:
                    self.selected_files.remove(item)
            self.file_tree.item(item, values=values)
    
    def batch_mark_importance(self):
        """批量标记重要性"""
        if not self.selected_files:
            tk.messagebox.showwarning("警告", "请先选择要标记的文件")
            return
        
        importance_window = ImportanceDialog(self, "中")
        self.wait_window(importance_window)
        
        if importance_window.result:
            new_importance = importance_window.result
            for item in self.selected_files:
                values = list(self.file_tree.item(item, "values"))
                values[4] = new_importance
                self.file_tree.item(item, values=values)
                
                # 更新媒体文件对象
                file_name = values[1]
                for media_file in self.course.media_files:
                    if media_file.file_name == file_name:
                        media_file.importance = new_importance
                        break
    
    def batch_upload_files(self):
        """批量上传文件"""
        if not self.selected_files:
            tk.messagebox.showwarning("警告", "请先选择要上传的文件")
            return
        
        tk.messagebox.showinfo("提示", f"开始上传 {len(self.selected_files)} 个文件")
    
    def upload_file(self, item):
        """上传单个文件"""
        values = self.file_tree.item(item, "values")
        file_name = values[1]
        tk.messagebox.showinfo("提示", f"开始上传文件: {file_name}")
    
    def delete_file(self, item):
        """删除文件"""
        values = self.file_tree.item(item, "values")
        file_name = values[1]
        
        if tk.messagebox.askyesno("确认删除", f"确定要删除文件 '{file_name}' 吗？"):
            # 从课程中移除文件
            self.course.media_files = [mf for mf in self.course.media_files if mf.file_name != file_name]
            self.course.file_count -= 1
            
            # 从表格中移除
            self.file_tree.delete(item)
            
            # 从选中列表中移除
            if item in self.selected_files:
                self.selected_files.remove(item)
    
    def upload_course(self):
        """上传整个课程"""
        tk.messagebox.showinfo("提示", f"开始上传课程: {self.course.course_name}")
    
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
    
    def format_duration(self, duration: float) -> str:
        """格式化时长"""
        if duration == 0:
            return "00:00"
        
        hours = int(duration // 3600)
        minutes = int((duration % 3600) // 60)
        seconds = int(duration % 60)
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes:02d}:{seconds:02d}"

    # ===== 交互增强：倍速 / 快进快退 / 截图 / 全屏 =====
    def set_playback_speed(self, speed: float):
        """设置播放倍速"""
        try:
            self.playback_speed = max(0.1, float(speed))
        except Exception:
            self.playback_speed = 1.0

    def seek_seconds(self, seconds: int):
        """按秒快退/快进"""
        if self.use_vlc and self.vlc_player is not None:
            try:
                total_ms = self.vlc_player.get_length() or 0
                cur_ms = self.vlc_player.get_time() or 0
                if total_ms > 0:
                    target = int(cur_ms + seconds * 1000)
                    target = max(0, min(total_ms - 1, target))
                    self.vlc_player.set_time(target)
                return
            except Exception as e:
                print(f"VLC 快进/快退失败: {e}")
                # 回退到 OpenCV 逻辑
        if not self.video_capture or self.total_frames <= 0 or self.fps <= 0:
            return
        target = int(self.current_frame + seconds * self.fps)
        target = max(0, min(self.total_frames - 1, target))
        try:
            self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, target)
            self.current_frame = target
            ret, frame = self.video_capture.read()
            if ret:
                self.display_frame(frame)
            if self.total_frames > 0:
                progress = (self.current_frame / self.total_frames) * 100
                self.progress_var.set(progress)
        except Exception as e:
            print(f"快进/快退失败: {e}")

class ImportanceDialog(tk.Toplevel):
    """重要性选择对话框"""
    
    def __init__(self, parent, current_importance="中"):
        super().__init__(parent)
        self.result = None
        self.setup_ui(current_importance)
        self.center_window()
    
    def setup_ui(self, current_importance):
        """设置UI"""
        self.title("标记重要性")
        self.geometry("300x150")
        self.resizable(False, False)
        
        # 主框架
        main_frame = ttk_bs.Frame(self)
        main_frame.pack(fill=BOTH, expand=True, padx=20, pady=20)
        
        # 标题
        ttk_bs.Label(main_frame, text="请选择文件重要性:", font=("Arial", 12)).pack(pady=(0, 10))
        
        # 重要性选择
        self.importance_var = tk.StringVar(value=current_importance)
        importance_frame = ttk_bs.Frame(main_frame)
        importance_frame.pack(pady=10)
        
        importance_options = ["高", "中", "低", "无用"]
        for option in importance_options:
            ttk_bs.Radiobutton(
                importance_frame,
                text=option,
                variable=self.importance_var,
                value=option
            ).pack(side=LEFT, padx=10)
        
        # 按钮
        button_frame = ttk_bs.Frame(main_frame)
        button_frame.pack(pady=(20, 0))
        
        ttk_bs.Button(button_frame, text="确定", command=self.ok_clicked, bootstyle=SUCCESS).pack(side=LEFT, padx=(0, 10))
        ttk_bs.Button(button_frame, text="取消", command=self.cancel_clicked).pack(side=LEFT)
    
    def center_window(self):
        """居中显示窗口"""
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
    
    def ok_clicked(self):
        """确定按钮点击"""
        self.result = self.importance_var.get()
        self.destroy()
    
    def cancel_clicked(self):
        """取消按钮点击"""
        self.result = None
        self.destroy()
