"""
稳定的跨平台媒体播放器
解决OpenCV线程安全问题和功能缺失问题
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import ttkbootstrap as ttk_bs
import cv2
import numpy as np
import threading
import time
import os
import json
from datetime import datetime
import subprocess
import tempfile
from PIL import Image, ImageTk
import queue

# 跨平台音频处理
try:
    import pygame
    PYGAME_AVAILABLE = True
    print("[成功] Pygame 音频库已加载")
except ImportError:
    PYGAME_AVAILABLE = False
    print("[错误] Pygame 不可用，请安装: pip install pygame")

# 语音识别
try:
    import speech_recognition as sr
    SPEECH_AVAILABLE = True
    print("[成功] 语音识别库已加载")
except ImportError:
    SPEECH_AVAILABLE = False
    print("[错误] 语音识别不可用，请安装: pip install speechrecognition")

# OCR 识别
try:
    import pytesseract
    OCR_AVAILABLE = True
    print("[成功] OCR 识别库已加载")
except ImportError:
    OCR_AVAILABLE = False
    print("[错误] OCR 不可用，请安装: pip install pytesseract")

# 视频处理
try:
    import imageio
    import imageio_ffmpeg
    VIDEO_AVAILABLE = True
    print("[成功] 视频处理库已加载")
except ImportError:
    VIDEO_AVAILABLE = False
    print("[错误] 视频处理不可用，请安装: pip install imageio imageio-ffmpeg")

class FrameData:
    """帧数据结构"""
    def __init__(self, frame_number: int, timestamp: float, image: np.ndarray, 
                 text_content: str = "", audio_text: str = ""):
        self.frame_number = frame_number
        self.timestamp = timestamp
        self.image = image
        self.text_content = text_content
        self.audio_text = audio_text
        self.created_at = datetime.now()

class StableMediaPlayer:
    """稳定的媒体播放器 - 解决线程安全和功能问题"""
    
    def __init__(self, parent_frame):
        self.parent_frame = parent_frame
        # 根窗口引用（用于全屏等操作）
        try:
            self.root = self.parent_frame.winfo_toplevel()
        except Exception:
            self.root = None
        
        # 视频相关
        self.video_capture = None
        self.current_frame = 0
        self.total_frames = 0
        self.fps = 0
        self.video_width = 0
        self.video_height = 0
        self.video_path = ""
        
        # 播放控制
        self.is_playing = False
        self.is_paused = False
        self.playback_speed = 1.0
        self.volume = 50
        self.is_fullscreen = False
        
        # 线程安全控制
        self.play_thread = None
        self.stop_event = threading.Event()
        self.play_lock = threading.Lock()
        self.frame_queue = queue.Queue(maxsize=10)
        
        # 音频相关
        self.audio_data = None
        self.audio_thread = None
        self.use_system_audio = False
        self.audio_process = None
        self.temp_audio_path = None
        
        # 帧数据存储
        self.frame_data_list = []
        
        # 初始化音频系统
        self.init_audio_system()
        
        # 图标缓存与弹窗引用
        self.icons = {}
        self.create_icons()
        self._volume_popup = None
        self._speed_popup = None

        # 统一样式（参考主流播放器深色控制栏）
        try:
            self.style = ttk_bs.Style()
            # 控制栏浅色背景
            self.style.configure('Control.TFrame', background='#000000')
            # 扁平按钮（无边框、无底色），统一尺寸内边距
            self.style.configure('Control.TButton', borderwidth=0, padding=(6, 6), background='#000000')
            self.style.map('Control.TButton', background=[('active', '#000000')])
            # 时间文字
            self.style.configure('Time.TLabel', foreground='#c9cdd1', background='#000000')
            # 进度条风格：极简圆柱（黑色背景 + 细灰槽 + 绿色填充）
            self.style.configure(
                'Player.Horizontal.TScale',
                troughcolor='#000000',   # 槽与背景一致以“无底色”视觉
                background='#2ecc71',    # 绿色填充
                borderwidth=0,
                relief='flat'
            )
            self.style.map(
                'Player.Horizontal.TScale',
                troughcolor=[('active', '#000000')],
                background=[('active', '#2ecc71')]
            )
        except Exception:
            self.style = None

        # UI 组件
        print("[StableMediaPlayer] 初始化 UI (canvas-progress, white-22px-icons) 已启用")
        self.setup_ui()
    
    def init_audio_system(self):
        """初始化音频系统"""
        try:
            if PYGAME_AVAILABLE:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
                print("[成功] Pygame 音频系统初始化成功")
            else:
                print("[警告] 音频系统不可用，仅视频模式")
        except Exception as e:
            print(f"[错误] 音频系统初始化失败: {e}")
    
    def setup_ui(self):
        """设置播放器UI"""
        # 先创建图标
        self.create_icons()
        
        # 主容器 - 整个播放器区域都是黑色背景（去除外边距，避免露出白底）
        main_container = tk.Frame(self.parent_frame, bg="#000000")
        main_container.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)
        
        # 视频显示区域 - 使用tk.Frame确保支持bg参数
        self.video_frame = tk.Frame(main_container, height=280, bg="#000000")
        self.video_frame.pack(fill=tk.X, pady=(0, 6))
        self.video_frame.pack_propagate(False)  # 防止子组件改变父组件大小
        
        # 视频标签 - 居中播放，黑色背景
        self.video_label = tk.Label(self.video_frame, text="请选择视频文件", 
                                   font=("Microsoft YaHei", 14), anchor="center",
                                   bg="#000000", fg="#ffffff" , highlightthickness=0, bd=0)
        self.video_label.pack(fill=tk.BOTH, expand=True)
        
        # 控制面板
        self.setup_control_panel(main_container)
        
        # 功能面板
        self.setup_feature_panel(main_container)
        
        # 信息显示区域
        self.setup_info_panel(main_container)

        # 绑定键盘快捷键
        self.bind_shortcuts()
    
    def setup_control_panel(self, parent):
        """设置控制面板 - 按照图片样式设计"""
        # 使用tk.Frame确保支持黑色背景
        control_frame = tk.Frame(parent, bg="#000000")
        control_frame.pack(fill=tk.X, pady=(0, 5))
        
        # 进度条区域
        progress_frame = tk.Frame(control_frame, bg="#000000")
        progress_frame.pack(fill=tk.X, pady=(8, 8))

        self.progress_var = tk.DoubleVar()
        # 在变量变化时重绘自定义进度条
        try:
            self.progress_var.trace_add("write", lambda *args: self.after(0, self.render_progress))
        except Exception:
            pass
        # 左右时间标签
        time_row = tk.Frame(progress_frame, bg="#000000")
        time_row.pack(fill=tk.X)
        self.current_time_label = tk.Label(time_row, text="00:00", font=("Microsoft YaHei", 10), 
                                          bg="#000000", fg="#c9cdd1")
        self.current_time_label.pack(side=tk.LEFT)
        self.total_time_label = tk.Label(time_row, text="00:00", font=("Microsoft YaHei", 10), 
                                        bg="#000000", fg="#c9cdd1")
        self.total_time_label.pack(side=tk.RIGHT)

        # 自绘圆柱形进度条（Canvas）
        self.progress_canvas = tk.Canvas(progress_frame, height=10, bg="#000000", highlightthickness=0, bd=0)
        self.progress_canvas.pack(fill=tk.X, pady=(4, 0))
        self.progress_canvas.bind('<Configure>', lambda e: self.render_progress())
        # 点击/拖动跳转
        def _seek_event(ev):
            try:
                width = max(1, self.progress_canvas.winfo_width())
                ratio = min(1.0, max(0.0, ev.x / width))
                self.progress_var.set(ratio * 100.0)
                # 复用原有回调以保持逻辑
                self.on_progress_change(str(self.progress_var.get()))
            except Exception:
                pass
        self.progress_canvas.bind('<Button-1>', _seek_event)
        self.progress_canvas.bind('<B1-Motion>', _seek_event)


        # 底部控制按钮行
        row_frame = tk.Frame(control_frame, bg="#000000")
        row_frame.pack(fill=tk.X, pady=(0, 0))

        left_group = tk.Frame(row_frame, bg="#000000")
        left_group.pack(side=tk.LEFT, padx=(16, 8))
        right_group = tk.Frame(row_frame, bg="#000000")
        right_group.pack(side=tk.RIGHT, padx=(8, 16))

        # 左侧：上一个、播放/暂停、下一个
        self.prev_btn = tk.Button(left_group, image=self.icons.get('rewind'), command=lambda: self.seek_seconds(-5),
                                  bg="#000000", activebackground="#000000", bd=0, relief='flat', highlightthickness=0,
                                  cursor='hand2', padx=6, pady=6, compound='center')
        self.prev_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.create_tooltip(self.prev_btn, "上一个/快退5秒")
        self._bind_hover_icon(self.prev_btn, 'rewind', 'rewind_hover')

        # 播放/暂停按钮
        self.play_btn = tk.Button(left_group, image=self.icons.get('play'), command=self.toggle_play,
                                  bg="#000000", activebackground="#000000", bd=0, relief='flat', highlightthickness=0,
                                  cursor='hand2', padx=6, pady=6, compound='center')
        self.play_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.create_tooltip(self.play_btn, "播放/暂停")
        self._bind_hover_icon(self.play_btn, 'play', 'play_hover')

        # 下一个按钮
        self.next_btn = tk.Button(left_group, image=self.icons.get('forward'), command=lambda: self.seek_seconds(5),
                                  bg="#000000", activebackground="#000000", bd=0, relief='flat', highlightthickness=0,
                                  cursor='hand2', padx=6, pady=6, compound='center')
        self.next_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.create_tooltip(self.next_btn, "下一个/快进5秒")
        self._bind_hover_icon(self.next_btn, 'forward', 'forward_hover')

        # 右侧：倍速、音量、全屏
        # 倍速（弹出层）
        self.speed_var = tk.StringVar(value="1.0x")
        self.speed_btn = tk.Button(right_group, image=self.icons.get('speed'), command=self.toggle_speed_popup,
                                   bg="#000000", activebackground="#000000", bd=0, relief='flat', highlightthickness=0,
                                   cursor='hand2', padx=6, pady=6, compound='center')
        self.speed_btn.pack(side=tk.LEFT, padx=(8, 8))
        self.create_tooltip(self.speed_btn, "倍速")
        self._bind_hover_icon(self.speed_btn, 'speed', 'speed_hover')

        # 音量（弹出层）
        self.volume_var = tk.IntVar(value=self.volume)
        self.volume_btn = tk.Button(right_group, image=self.icons.get('volume'), command=self.toggle_volume_popup,
                                    bg="#000000", activebackground="#000000", bd=0, relief='flat', highlightthickness=0,
                                    cursor='hand2', padx=6, pady=6, compound='center')
        self.volume_btn.pack(side=tk.LEFT, padx=(8, 8))
        self.create_tooltip(self.volume_btn, "音量")
        self._bind_hover_icon(self.volume_btn, 'volume', 'volume_hover')

        # 全屏
        self.full_btn = tk.Button(right_group, image=self.icons.get('fullscreen'), command=self.toggle_fullscreen,
                                  bg="#000000", activebackground="#000000", bd=0, relief='flat', highlightthickness=0,
                                  cursor='hand2', padx=6, pady=6, compound='center')
        self.full_btn.pack(side=tk.LEFT, padx=(8, 0))
        self.create_tooltip(self.full_btn, "全屏")
        self._bind_hover_icon(self.full_btn, 'fullscreen', 'fullscreen_hover')


    def create_icons(self):
        """创建简单图标（PIL 绘制）"""
        try:
            from PIL import ImageDraw
        except Exception:
            return

        # 白色图标，更大气
        WHITE = (255, 255, 255, 255)
        PINK = (251, 114, 153, 255)  # 哔哩哔哩粉

        def make_icon(draw_fn, size=(22, 22), color=WHITE):
            # 纯图标，无底色，统一尺寸22px，并统一笔画相对比例，确保视觉一致
            img = Image.new('RGBA', size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw_fn(draw, size, color)
            return ImageTk.PhotoImage(img)

        # 播放 - 简洁三角形
        def draw_play(draw, size, color):
            w, h = size
            # 简洁的播放三角形
            points = [(w//2-4, h//2-5), (w//2-4, h//2+5), (w//2+5, h//2)]
            draw.polygon(points, fill=color)

        # 暂停 - 简洁竖条
        def draw_pause(draw, size, color):
            w, h = size
            # 简洁的暂停条
            draw.rectangle([w//2-4, h//2-6, w//2-1, h//2+6], fill=color)
            draw.rectangle([w//2+1, h//2-6, w//2+4, h//2+6], fill=color)

        # 停止 - 简洁方块
        def draw_stop(draw, size, color):
            w, h = size
            # 简洁的停止方块
            draw.rectangle([w//2-5, h//2-5, w//2+5, h//2+5], fill=color)

        # 快退 - 左箭头
        def draw_rewind(draw, size, color):
            w, h = size
            # 左箭头
            draw.polygon([(w//2-1, h//2-4), (w//2-1, h//2+4), (w//2-5, h//2)], fill=color)

        # 快进 - 右箭头
        def draw_forward(draw, size, color):
            w, h = size
            # 右箭头
            draw.polygon([(w//2+1, h//2-4), (w//2+1, h//2+4), (w//2+5, h//2)], fill=color)

        # 全屏 - 简洁四角
        def draw_fullscreen(draw, size, color):
            w, h = size
            # 简洁的四角
            draw.line([2, 2, 7, 2], fill=color, width=2)  # 左上横
            draw.line([2, 2, 2, 7], fill=color, width=2)  # 左上竖
            draw.line([w-7, 2, w-2, 2], fill=color, width=2)  # 右上横
            draw.line([w-2, 2, w-2, 7], fill=color, width=2)  # 右上竖
            draw.line([2, h-2, 6, h-2], fill=color, width=2)  # 左下横
            draw.line([2, h-6, 2, h-2], fill=color, width=2)  # 左下竖
            draw.line([w-6, h-2, w-2, h-2], fill=color, width=2)  # 右下横
            draw.line([w-2, h-6, w-2, h-2], fill=color, width=2)  # 右下竖

        # 音量 - 简洁喇叭
        def draw_volume(draw, size, color):
            w, h = size
            # 喇叭主体
            draw.polygon([(3, h//2), (6, 4), (6, h-4)], fill=color)
            # 喇叭口
            draw.polygon([(6, 6), (w-2, 3), (w-2, h-3), (6, h-6)], fill=color)

        # 倍速 - 简洁时钟
        def draw_speed(draw, size, color):
            w, h = size
            center = (w//2, h//2)
            radius = min(w, h) // 2 - 1
            # 外圆
            draw.ellipse([center[0]-radius, center[1]-radius, center[0]+radius, center[1]+radius], outline=color, width=2)
            # 时针
            draw.line([center[0], center[1], center[0], center[1]-radius//2], fill=color, width=2)
            # 分针
            draw.line([center[0], center[1], center[0]+radius//2, center[1]], fill=color, width=2)

        # 截图 - 简洁相机
        def draw_screenshot(draw, size, color):
            w, h = size
            # 相机主体
            draw.rectangle([3, 4, w-3, h-1], outline=color, width=2)
            # 镜头
            draw.ellipse([w//2-2, 1, w//2+2, 5], fill=color)

        # 创建图标字典
        self.icons = {
            'play': make_icon(draw_play, color=WHITE),
            'pause': make_icon(draw_pause, color=WHITE),
            'stop': make_icon(draw_stop, color=WHITE),
            'rewind': make_icon(draw_rewind, color=WHITE),
            'forward': make_icon(draw_forward, color=WHITE),
            'speed': make_icon(draw_speed, color=WHITE),
            'volume': make_icon(draw_volume, color=WHITE),
            'fullscreen': make_icon(draw_fullscreen, color=WHITE),
            'screenshot': make_icon(draw_screenshot, color=WHITE),
        }
        
        # 悬浮状态图标（哔哩哔哩粉）
        self.icons.update({
            'play_hover': make_icon(draw_play, color=PINK),
            'pause_hover': make_icon(draw_pause, color=PINK),
            'stop_hover': make_icon(draw_stop, color=PINK),
            'rewind_hover': make_icon(draw_rewind, color=PINK),
            'forward_hover': make_icon(draw_forward, color=PINK),
            'speed_hover': make_icon(draw_speed, color=PINK),
            'volume_hover': make_icon(draw_volume, color=PINK),
            'fullscreen_hover': make_icon(draw_fullscreen, color=PINK),
            'screenshot_hover': make_icon(draw_screenshot, color=PINK),
        })

    def _bind_hover_icon(self, widget, name_normal: str, name_hover: str):
        def on_enter(e):
            try:
                widget.config(image=self.icons.get(name_hover))
            except Exception:
                pass
        def on_leave(e):
            try:
                widget.config(image=self.icons.get(name_normal))
            except Exception:
                pass
        widget.bind('<Enter>', on_enter)
        widget.bind('<Leave>', on_leave)

    def render_progress(self):
        """自绘极简圆柱进度条（灰圆角条+绿色填充），黑底无槽感"""
        try:
            c = self.progress_canvas
            c.delete('all')
            width = max(1, c.winfo_width())
            height = max(6, c.winfo_height())
            r = height // 2
            # 背景圆角条（深灰，细）
            c.create_round_rect = getattr(c, 'create_round_rect', None)
            # 兼容无扩展API：用两端圆+中间矩形
            y = height // 2
            c.create_line(r, y, width - r, y, fill='#333333', width=height-2, capstyle='round')
            # 进度填充
            ratio = float(self.progress_var.get() or 0.0) / 100.0
            fill_w = max(r, int((width) * ratio))
            if fill_w > r:
                c.create_line(r, y, fill_w - r, y, fill='#2ecc71', width=height-2, capstyle='round')
            else:
                # 很小进度时画一个端点
                c.create_line(r, y, r+1, y, fill='#2ecc71', width=height-2, capstyle='round')
        except Exception:
            pass

    def create_tooltip(self, widget, text: str):
        """为控件创建悬浮提示"""
        tip = {'tw': None}

        def show_tip(event=None):
            if tip['tw']:
                return
            x = widget.winfo_rootx() + 10
            y = widget.winfo_rooty() + widget.winfo_height() + 6
            tw = tk.Toplevel(widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            label = ttk_bs.Label(tw, text=text, bootstyle="secondary", padding=6)
            label.pack()
            tip['tw'] = tw

        def hide_tip(event=None):
            if tip['tw']:
                try:
                    tip['tw'].destroy()
                except Exception:
                    pass
                tip['tw'] = None

        widget.bind("<Enter>", show_tip)
        widget.bind("<Leave>", hide_tip)

    def toggle_volume_popup(self):
        """显示/隐藏音量弹出层"""
        if self._volume_popup and self._volume_popup.winfo_exists():
            self._volume_popup.destroy()
            self._volume_popup = None
            return
        self._volume_popup = self._create_popup(self.volume_btn)
        inner = ttk_bs.Frame(self._volume_popup, padding=6)
        inner.pack()
        ttk_bs.Label(inner, text="音量", font=("Microsoft YaHei", 10)).pack(anchor=tk.W)
        # 纵向滑杆，更接近主流播放器弹出式音量条
        scale = ttk_bs.Scale(inner, from_=100, to=0, orient=tk.VERTICAL, length=120,
                             variable=self.volume_var, command=self.on_volume_change)
        scale.pack()

    def toggle_speed_popup(self):
        """显示/隐藏倍速弹出层"""
        if self._speed_popup and self._speed_popup.winfo_exists():
            self._speed_popup.destroy()
            self._speed_popup = None
            return
        self._speed_popup = self._create_popup(self.speed_btn)
        inner = ttk_bs.Frame(self._speed_popup, padding=6)
        inner.pack()
        ttk_bs.Label(inner, text="倍速", font=("Microsoft YaHei", 10)).pack(anchor=tk.W)
        self.speed_var.set("1.0x" if not hasattr(self, 'speed_var') else self.speed_var.get())
        combo = ttk_bs.Combobox(inner, textvariable=self.speed_var,
                                values=["0.5x", "0.75x", "1.0x", "1.25x", "1.5x", "2.0x"],
                                state="readonly", width=8, font=("Microsoft YaHei", 10))
        combo.pack()
        combo.bind("<<ComboboxSelected>>", self.on_speed_change)

    def _create_popup(self, anchor_widget: tk.Widget) -> tk.Toplevel:
        """在控件下方创建弹出层 - 半透明黑色底"""
        x = anchor_widget.winfo_rootx()
        y = anchor_widget.winfo_rooty() + anchor_widget.winfo_height() + 6
        tw = tk.Toplevel(anchor_widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        # 半透明黑色背景
        tw.configure(bg='#000000')
        tw.attributes('-alpha', 0.9)  # 半透明
        # 圆角与内边距
        frame = ttk_bs.Frame(tw, padding=12, style='Dark.TFrame')
        frame.pack(fill=tk.BOTH, expand=True)
        # 点击其他地方关闭
        def on_focus_out(event=None):
            try:
                tw.destroy()
            except Exception:
                pass
        tw.bind('<FocusOut>', on_focus_out)
        tw.after(1, lambda: tw.focus_force())
        return tw

    def bind_shortcuts(self):
        try:
            toplevel = self.parent_frame.winfo_toplevel()
            toplevel.bind('k', lambda e: self.toggle_play())
            toplevel.bind('K', lambda e: self.toggle_play())
            toplevel.bind('j', lambda e: self.seek_seconds(-10))
            toplevel.bind('J', lambda e: self.seek_seconds(-10))
            toplevel.bind('l', lambda e: self.seek_seconds(10))
            toplevel.bind('L', lambda e: self.seek_seconds(10))
            toplevel.bind('f', lambda e: self.toggle_fullscreen())
            toplevel.bind('F', lambda e: self.toggle_fullscreen())
            toplevel.bind('m', lambda e: self.toggle_volume_popup())
            toplevel.bind('M', lambda e: self.toggle_volume_popup())
        except Exception:
            pass
    
    def setup_feature_panel(self, parent):
        """设置功能面板 - 支持换行布局"""
        feature_frame = tk.LabelFrame(parent, text="AI功能", bg="#000000", fg="#ffffff", font=("Microsoft YaHei", 10))
        feature_frame.pack(fill=tk.X, pady=(0, 3))
        
        # 功能按钮 - 支持换行的布局
        btn_frame = tk.Frame(feature_frame, bg="#000000")
        btn_frame.pack(fill=tk.X)
        
        # 第一行按钮
        row1_frame = tk.Frame(btn_frame, bg="#000000")
        row1_frame.pack(fill=tk.X, pady=(0, 2))
        
        ttk_bs.Button(row1_frame, text="OCR识别", command=self.perform_ocr, width=8, style='Control.TButton').pack(side=tk.LEFT, padx=(0, 3))
        ttk_bs.Button(row1_frame, text="语音识别", command=self.perform_speech_recognition, width=8, style='Control.TButton').pack(side=tk.LEFT, padx=(0, 3))
        
        # 第二行按钮
        row2_frame = tk.Frame(btn_frame, bg="#000000")
        row2_frame.pack(fill=tk.X)
        
        ttk_bs.Button(row2_frame, text="提取帧", command=self.extract_current_frame, width=8, style='Control.TButton').pack(side=tk.LEFT, padx=(0, 3))
        ttk_bs.Button(row2_frame, text="导出富文本", command=self.export_rich_text, width=10, style='Control.TButton').pack(side=tk.LEFT, padx=(0, 3))
        
        # 文件选择按钮
        self.load_btn = ttk_bs.Button(btn_frame, text="加载视频", command=self.load_video_file, style='Control.TButton')
        self.load_btn.pack(side=tk.RIGHT)
    
    def setup_info_panel(self, parent):
        """设置信息显示面板 - 平衡高度"""
        info_frame = tk.LabelFrame(parent, text="视频信息", bg="#000000", fg="#ffffff", font=("Microsoft YaHei", 10))
        info_frame.pack(fill=tk.BOTH, expand=True)
        
        # 创建文本框显示信息 - 适中的高度
        self.info_text = tk.Text(info_frame, height=5, wrap=tk.WORD, font=("Microsoft YaHei", 9), 
                                bg="#000000", fg="#ffffff", insertbackground="#ffffff")
        scrollbar = ttk_bs.Scrollbar(info_frame, orient=tk.VERTICAL, command=self.info_text.yview)
        self.info_text.configure(yscrollcommand=scrollbar.set)
        
        self.info_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 初始信息
        self.update_info("等待加载视频文件...")
    
    def load_video_file(self):
        """加载视频文件"""
        file_path = filedialog.askopenfilename(
            title="选择视频文件",
            filetypes=[
                ("视频文件", "*.mp4 *.avi *.mov *.mkv *.wmv *.flv *.webm"),
                ("所有文件", "*.*")
            ]
        )
        
        if file_path:
            self.load_video(file_path)
    
    def load_video(self, file_path: str):
        """加载视频 - 线程安全版本"""
        try:
            # 停止当前播放
            self.stop()
            
            # 等待线程完全停止
            time.sleep(0.2)
            
            # 清除当前显示
            self.video_label.config(image="", text="正在加载视频...")
            self.video_label.image = None
            
            # 检查文件是否存在
            if not os.path.exists(file_path):
                print(f"File not found: {file_path}")
                messagebox.showerror("错误", f"文件不存在: {file_path}")
                return False
            
            # 使用线程锁保护视频加载
            with self.play_lock:
                # 释放之前的视频捕获对象
                if self.video_capture:
                    self.video_capture.release()
                
                # 创建新的视频捕获对象
                self.video_capture = cv2.VideoCapture(file_path)
                
                if not self.video_capture.isOpened():
                    print(f"Cannot open video file: {file_path}")
                    messagebox.showerror("错误", f"无法打开视频文件: {file_path}")
                    return False
                
                # 优化视频捕获质量设置
                self.video_capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # 减少缓冲区延迟
                # 保持原始分辨率，不进行预处理压缩
                
                # 获取视频信息
                self.video_path = file_path
                self.total_frames = int(self.video_capture.get(cv2.CAP_PROP_FRAME_COUNT))
                self.fps = self.video_capture.get(cv2.CAP_PROP_FPS)
                self.video_width = int(self.video_capture.get(cv2.CAP_PROP_FRAME_WIDTH))
                self.video_height = int(self.video_capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
                
                # 重置播放状态
                self.current_frame = 0
                self.is_playing = False
                self.is_paused = False
                self.stop_event.clear()
            
            # 在锁外更新UI和显示第一帧
            self.update_video_info()
            self.update_info(f"视频加载成功: {os.path.basename(file_path)}\n"
                           f"总帧数: {self.total_frames}, FPS: {self.fps:.2f}\n"
                           f"分辨率: {self.video_width}x{self.video_height}")
            
            # 加载音频
            print("[调试] 开始加载音频...")
            self.load_audio(file_path)
            
            # 立即显示第一帧
            print("[调试] 开始显示第一帧...")
            self.show_first_frame()
            
            print(f"[成功] 视频加载成功: {os.path.basename(file_path)}")
            print(f"[信息] 总帧数: {self.total_frames}, FPS: {self.fps:.2f}")
            return True
                
        except Exception as e:
            print(f"[错误] 视频加载失败: {e}")
            messagebox.showerror("错误", f"加载视频失败: {e}")
            return False
    
    def load_audio(self, file_path: str):
        """加载音频：优先从视频中提取为WAV并使用pygame播放，失败则降级为系统播放器"""
        try:
            # 清理上一次的临时音频
            try:
                if self.temp_audio_path and os.path.exists(self.temp_audio_path):
                    os.remove(self.temp_audio_path)
            except Exception:
                pass
            self.temp_audio_path = None

            if not PYGAME_AVAILABLE:
                print("[警告] 音频库不可用，跳过音频加载")
                return False

            # 停止当前音频
            pygame.mixer.stop()

            # 1) 先尝试直接加载（适用于纯音频文件）
            try:
                self.audio_data = pygame.mixer.Sound(file_path)
                volume = self.volume / 100.0
                self.audio_data.set_volume(volume)
                print(f"[成功] 直接加载音频成功，时长: {self.audio_data.get_length():.2f}秒")
                return True
            except Exception as direct_err:
                print(f"[信息] 直接加载音频失败，尝试提取音轨: {direct_err}")

            # 2) 使用ffmpeg从视频中提取音轨为临时WAV
            try:
                import imageio_ffmpeg
                ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                ffmpeg_exe = None

            if not ffmpeg_exe:
                print("[警告] 未找到FFmpeg可执行文件，尝试使用系统音频播放器")
                self.audio_data = None
                self.use_system_audio = True
                return True

            import tempfile
            fd, tmp_wav = tempfile.mkstemp(prefix="video_audio_", suffix=".wav")
            os.close(fd)

            cmd = [
                ffmpeg_exe,
                "-y", "-i", file_path,
                "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
                tmp_wav
            ]

            try:
                proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if proc.returncode != 0 or (not os.path.exists(tmp_wav)):
                    raise RuntimeError("FFmpeg 提取音轨失败")

                # 使用pygame加载提取到的wav
                self.audio_data = pygame.mixer.Sound(tmp_wav)
                self.temp_audio_path = tmp_wav
                volume = self.volume / 100.0
                self.audio_data.set_volume(volume)
                print("[成功] 从视频提取音轨并加载为WAV")
                return True
            except Exception as extract_err:
                print(f"[错误] 音轨提取失败: {extract_err}")
                # 降级为系统音频播放器
                self.audio_data = None
                self.use_system_audio = True
                return True

        except Exception as e:
            print(f"[错误] 音频加载失败: {e}")
            return False
    
    def show_first_frame(self):
        """显示视频的第一帧"""
        try:
            print("[调试] 开始显示第一帧...")
            
            if not self.video_capture:
                print("[错误] 视频捕获对象不存在")
                return
            
            with self.play_lock:
                if not self.video_capture.isOpened():
                    print("[错误] 视频捕获对象未打开")
                    return
                
                # 设置到第一帧
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.video_capture.read()
                
                if ret and frame is not None:
                    print(f"[调试] 成功读取第一帧，尺寸: {frame.shape}")
                    self.current_frame = 0
                    self.display_frame(frame)
                    self.update_time_display()
                    # 更新进度条
                    self.progress_var.set(0)
                    print("[成功] 已显示视频第一帧")
                else:
                    print("[错误] 无法读取第一帧或帧为空")
                    
        except Exception as e:
            print(f"[错误] 显示第一帧失败: {e}")
            import traceback
            traceback.print_exc()
    
    def toggle_play(self):
        """切换播放/暂停状态"""
        if not self.video_capture:
            messagebox.showwarning("警告", "请先加载视频文件")
            return
        
        print(f"[调试] toggle_play - is_playing: {self.is_playing}, is_paused: {self.is_paused}")
        
        if self.is_playing and not self.is_paused:
            # 正在播放，需要暂停
            self.pause()
        else:
            # 暂停状态或未播放，需要播放
            self.play()
    
    def play(self):
        """开始播放"""
        if not self.video_capture:
            return
        
        if self.is_playing and not self.is_paused:
            return  # 已经在播放中
        
        print(f"[调试] 开始播放 - is_playing: {self.is_playing}, is_paused: {self.is_paused}")
        
        # 检查线程状态，如果线程已死但状态还是playing，说明状态不一致
        if self.is_playing and self.play_thread and not self.play_thread.is_alive():
            print("[调试] 检测到状态不一致：is_playing=True但线程已死，重置状态")
            self.is_playing = False
            self.is_paused = False
        
        self.is_playing = True
        self.is_paused = False
        self.stop_event.clear()
        
        # 检查线程状态并决定是否需要创建新线程
        need_new_thread = False
        if not self.play_thread:
            need_new_thread = True
            print("[调试] 没有播放线程，需要创建")
        elif not self.play_thread.is_alive():
            need_new_thread = True
            print("[调试] 播放线程已结束，需要创建新线程")
        else:
            print("[调试] 使用现有播放线程")
        
        if need_new_thread:
            self.play_thread = threading.Thread(target=self.play_video_thread, daemon=True)
            self.play_thread.start()
            print("[调试] 新播放线程已启动")
        
        # 更新按钮状态与图标
        try:
            if hasattr(self, 'play_btn') and self.icons.get('pause'):
                self.play_btn.config(image=self.icons.get('pause'))
        except Exception:
            try:
                self.play_btn.config(text="暂停")
            except Exception as e:
                print(f"[调试] 播放按钮更新失败: {e}")
        
        # 播放音频
        if self.audio_data and PYGAME_AVAILABLE:
            if not pygame.mixer.get_busy():
                current_time = self.current_frame / self.fps if self.fps > 0 else 0
                self.play_audio_segment(current_time)
        elif self.use_system_audio:
            self.start_system_audio()
        
        print("[信息] 开始播放视频")
    
    def pause(self):
        """暂停播放"""
        if not self.is_playing:
            return
        
        print(f"[调试] 暂停播放 - is_playing: {self.is_playing}, is_paused: {self.is_paused}")
        
        # 检查线程状态，确保线程还在运行
        if self.play_thread and not self.play_thread.is_alive():
            print("[调试] 线程已死，无法暂停，重置状态")
            self.is_playing = False
            self.is_paused = False
            try:
                if hasattr(self, 'play_btn') and self.play_btn.winfo_exists():
                    if self.icons.get('play'):
                        self.play_btn.config(image=self.icons.get('play'))
                    else:
                        self.play_btn.config(text="播放")
            except Exception as e:
                print(f"[调试] 播放按钮更新失败: {e}")
            return
        
        self.is_paused = True
        try:
            if hasattr(self, 'play_btn') and self.icons.get('play'):
                self.play_btn.config(image=self.icons.get('play'))
        except Exception:
            try:
                self.play_btn.config(text="播放")
            except Exception as e:
                print(f"[调试] 播放按钮更新失败: {e}")
        
        # 暂停音频
        if PYGAME_AVAILABLE and pygame.mixer.get_busy():
            print("[调试] 暂停音频播放")
            pygame.mixer.pause()
        elif self.use_system_audio:
            print("[调试] 停止系统音频")
            self.stop_system_audio()
        
        print("[信息] 视频已暂停")
    
    def stop(self):
        """停止播放"""
        self.is_playing = False
        self.is_paused = False
        self.stop_event.set()
        
        # 等待播放线程结束
        if self.play_thread and self.play_thread.is_alive():
            self.play_thread.join(timeout=1.0)
        
        # 停止音频
        if PYGAME_AVAILABLE:
            pygame.mixer.stop()
        elif self.use_system_audio:
            self.stop_system_audio()
        
        # 重置到开始位置
        self.current_frame = 0
        self.progress_var.set(0)
        self.update_time_display()
        
        # 更新按钮状态
        try:
            if hasattr(self, 'play_btn') and self.icons.get('play'):
                self.play_btn.config(image=self.icons.get('play'))
        except Exception:
            try:
                self.play_btn.config(text="播放")
            except Exception as e:
                print(f"[调试] 播放按钮更新失败: {e}")
        
        # 显示第一帧
        self.show_first_frame()
    
    def play_video_thread(self):
        """视频播放线程 - 线程安全版本"""
        try:
            print("[调试] 播放线程开始运行")
            while self.is_playing and not self.stop_event.is_set():
                if self.is_paused:
                    print("[调试] 播放线程暂停等待中...")
                    time.sleep(0.1)
                    continue
                
                # 恢复音频播放（如果之前被暂停）
                if self.audio_data and PYGAME_AVAILABLE:
                    # 只在音频真正停止且不是暂停状态时才重新播放
                    if pygame.mixer.get_busy() == 0 and not self.is_paused:
                        # 音频已停止，重新播放
                        self.play_audio_segment(self.current_frame / self.fps if self.fps > 0 else 0)
                elif self.use_system_audio and not self.audio_process and not self.is_paused:
                    self.start_system_audio()
                
                # 使用线程锁保护帧读取
                with self.play_lock:
                    if not self.video_capture or not self.video_capture.isOpened():
                        break
                    
                    # 读取下一帧（不需要每次都设置位置，OpenCV会自动读取下一帧）
                    ret, frame = self.video_capture.read()
                    
                    if not ret:
                        # 视频结束
                        self.is_playing = False
                        self.is_paused = False
                        # 使用after方法在主线程中更新UI
                        def update_play_btn():
                            try:
                                if hasattr(self, 'play_btn') and self.play_btn.winfo_exists():
                                    if self.icons.get('play'):
                                        self.play_btn.config(image=self.icons.get('play'))
                                    else:
                                        self.play_btn.config(text="播放")
                            except Exception as e:
                                print(f"[调试] 播放按钮更新失败: {e}")
                        self.after(0, update_play_btn)
                        print("[信息] 视频播放结束")
                        break
                
                # 显示帧
                self.display_frame(frame)
                
                # 更新进度
                if self.total_frames > 0:
                    progress = (self.current_frame / self.total_frames) * 100
                    self.progress_var.set(progress)
                    self.update_time_display()
                
                # 下一帧
                self.current_frame += 1
                
                # 控制播放速度
                current_speed = self.playback_speed
                if self.fps > 0:
                    sleep_time = 1.0 / (self.fps * current_speed)
                    time.sleep(sleep_time)
                else:
                    sleep_time = 0.033 / current_speed  # 默认30fps
                    time.sleep(sleep_time)
                    
        except Exception as e:
            print(f"[错误] 视频播放失败: {e}")
            import traceback
            traceback.print_exc()
            self.is_playing = False
            self.is_paused = False
            # 使用after方法在主线程中更新UI
            def update_play_btn():
                try:
                    if hasattr(self, 'play_btn') and self.play_btn.winfo_exists():
                        if self.icons.get('play'):
                            self.play_btn.config(image=self.icons.get('play'))
                        else:
                            self.play_btn.config(text="播放")
                except Exception as e:
                    print(f"[调试] 播放按钮更新失败: {e}")
            self.after(0, update_play_btn)
        finally:
            print("[调试] 播放线程结束")
    
    def display_frame(self, frame):
        """显示视频帧 - 优化版本"""
        try:
            if frame is None:
                return
            
            # 获取视频标签的实际显示尺寸
            label_width = self.video_label.winfo_width()
            label_height = self.video_label.winfo_height()
            
            # 如果标签尺寸为1，使用默认尺寸
            if label_width <= 1 or label_height <= 1:
                label_width = 1000  # 增大默认显示尺寸
                label_height = 600
            
            # 计算缩放比例，保持宽高比
            frame_height, frame_width = frame.shape[:2]
            scale_w = label_width / frame_width
            scale_h = label_height / frame_height
            scale = min(scale_w, scale_h)  # 允许适当放大以保持清晰度
            
            # 计算新尺寸
            new_width = int(frame_width * scale)
            new_height = int(frame_height * scale)
            
            # 转换颜色空间
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # 转换为PIL图像
            pil_image = Image.fromarray(frame_rgb)
            
            # 使用PIL的高质量重采样进行缩放（PIL的LANCZOS通常比OpenCV的更好）
            if scale != 1.0:
                pil_image = pil_image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            
            photo = ImageTk.PhotoImage(pil_image)
            
            # 更新标签 - 强制清除文本并显示图像
            self.video_label.config(image=photo, text="")
            self.video_label.image = photo  # 保持引用
            
            # 强制更新UI
            self.video_label.update_idletasks()
            
        except Exception as e:
            print(f"[错误] 帧显示失败: {e}")
    
    def seek_seconds(self, seconds: int):
        """快进/快退 - 线程安全版本"""
        try:
            if not self.video_capture:
                print("[错误] 视频捕获对象不存在")
                return
            
            if self.total_frames <= 0 or self.fps <= 0:
                print("[错误] 视频信息不完整，无法快进")
                return
            
            # 计算目标帧
            target_frame = self.current_frame + int(seconds * self.fps)
            target_frame = max(0, min(target_frame, self.total_frames - 1))
            
            # 使用线程锁保护帧设置
            with self.play_lock:
                if not self.video_capture or not self.video_capture.isOpened():
                    return
                
                # 设置帧位置
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
                
                # 读取并显示当前帧
                ret, frame = self.video_capture.read()
                if ret:
                    self.current_frame = target_frame
                    self.display_frame(frame)
                    
                    # 更新进度
                    if self.total_frames > 0:
                        progress = (self.current_frame / self.total_frames) * 100
                        self.progress_var.set(progress)
                        self.update_time_display()
                    
                    print(f"[快进] 快进/快退: {seconds}秒, 帧: {self.current_frame}")
                else:
                    print("[错误] 读取帧失败")
            
        except Exception as e:
            print(f"[错误] 快进/快退操作失败: {e}")
    

    def on_progress_change(self, value):
        """进度条变化处理 - 线程安全版本"""
        try:
            if not self.video_capture or self.total_frames <= 0:
                return
            
            # 计算目标帧
            progress = float(value)
            target_frame = int((progress / 100.0) * self.total_frames)
            target_frame = max(0, min(target_frame, self.total_frames - 1))
            
            # 使用线程锁保护帧设置
            with self.play_lock:
                if not self.video_capture or not self.video_capture.isOpened():
                    return
                
                # 设置帧位置
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
                
                # 读取并显示当前帧
                ret, frame = self.video_capture.read()
                if ret:
                    self.current_frame = target_frame
                    self.display_frame(frame)
                    self.update_time_display()
                else:
                    print("[错误] 读取帧失败")
            
        except Exception as e:
            print(f"[错误] 进度条处理失败: {e}")
    
    def on_speed_change(self, event=None):
        """倍速变化处理"""
        try:
            speed_text = self.speed_var.get()
            speed_map = {
                "0.5x": 0.5, "0.75x": 0.75, "1.0x": 1.0,
                "1.25x": 1.25, "1.5x": 1.5, "2.0x": 2.0
            }
            self.playback_speed = speed_map.get(speed_text, 1.0)
            print(f"[信息] 播放倍速设置为: {self.playback_speed}x")
        except Exception as e:
            print(f"[错误] 倍速设置失败: {e}")
    
    def on_volume_change(self, value):
        """音量变化处理"""
        try:
            self.volume = int(float(value))
            if self.audio_data and PYGAME_AVAILABLE:
                volume = self.volume / 100.0
                self.audio_data.set_volume(volume)
            # 更新音量显示标签
            if hasattr(self, 'volume_label'):
                self.volume_label.config(text=f"{self.volume}%")
            print(f"[音频] 音量设置为: {self.volume}%")
        except Exception as e:
            print(f"[错误] 音量设置失败: {e}")
    
    def play_audio_segment(self, start_time: float, duration: float = 1.0):
        """播放音频片段 - 支持倍速版本"""
        try:
            if not self.audio_data or not PYGAME_AVAILABLE:
                return
            
            # 只在第一次播放时启动音频
            if not pygame.mixer.get_busy():
                # 停止当前播放的音频
                pygame.mixer.stop()
                
                # 设置音量
                volume = self.volume / 100.0
                self.audio_data.set_volume(volume)
                
                # 播放音频
                self.audio_data.play()
                print(f"[音频] 音频播放中，音量: {int(volume*100)}%，倍速: {self.playback_speed}x")
            
        except Exception as e:
            print(f"[错误] 音频播放失败: {e}")
    
    def sync_audio_with_video_speed(self):
        """同步音频与视频倍速 - 通过调整音量或重新采样实现"""
        try:
            if not self.audio_data or not PYGAME_AVAILABLE:
                return
            
            # 对于倍速播放，我们采用以下策略：
            # 1. 对于慢速播放（< 1.0x），保持正常播放
            # 2. 对于快速播放（> 1.0x），通过系统音频播放器实现倍速
            
            if self.playback_speed > 1.0:
                # 快速播放时，停止Pygame音频，使用系统音频播放器
                if pygame.mixer.get_busy():
                    pygame.mixer.stop()
                
                # 启动系统音频播放器（支持倍速）
                if not self.use_system_audio:
                    self.use_system_audio = True
                    self.start_system_audio()
            elif self.playback_speed <= 1.0:
                # 正常或慢速播放时，使用Pygame音频
                if self.use_system_audio:
                    self.stop_system_audio()
                    self.use_system_audio = False
                    
                # 如果音频没有播放，重新开始
                if not pygame.mixer.get_busy() and self.is_playing:
                    current_time = self.current_frame / self.fps if self.fps > 0 else 0
                    self.play_audio_segment(current_time)
            
            print(f"[倍速同步] 音频同步到倍速: {self.playback_speed}x")
            
        except Exception as e:
            print(f"[错误] 音频倍速同步失败: {e}")
    
    def start_system_audio(self):
        """启动系统音频播放器 - 支持倍速"""
        try:
            if not self.video_path:
                return
            
            # 停止之前的音频进程
            self.stop_system_audio()
            
            # 根据操作系统选择音频播放器
            import platform
            system = platform.system()
            
            if system == "Windows":
                # Windows使用ffplay（支持倍速）或wmplayer
                try:
                    # 尝试使用ffplay（如果可用）
                    if self.playback_speed != 1.0:
                        # 使用ffplay支持倍速播放
                        cmd = [
                            "ffplay", "-nodisp", "-autoexit", 
                            f"-af", f"atempo={self.playback_speed}",
                            self.video_path
                        ]
                        self.audio_process = subprocess.Popen(
                            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                        )
                        print(f"[系统音频] 使用ffplay播放，倍速: {self.playback_speed}x")
                    else:
                        # 正常速度使用powershell
                        self.audio_process = subprocess.Popen([
                            "powershell", "-c", 
                            f"(New-Object Media.SoundPlayer '{self.video_path}').PlaySync()"
                        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        print("[系统音频] 使用PowerShell播放")
                except:
                    # 备选方案：使用wmplayer
                    self.audio_process = subprocess.Popen([
                        "wmplayer", "/play", "/close", self.video_path
                    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    print("[系统音频] 使用wmplayer播放")
            
            elif system == "Darwin":  # macOS
                self.audio_process = subprocess.Popen([
                    "afplay", self.video_path
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            elif system == "Linux":
                # Linux使用各种音频播放器
                players = ["mpv", "mplayer", "vlc", "paplay"]
                for player in players:
                    try:
                        self.audio_process = subprocess.Popen([
                            player, "--no-video", self.video_path
                        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        break
                    except FileNotFoundError:
                        continue
            
            print("[成功] 系统音频播放器已启动")
            
        except Exception as e:
            print(f"[错误] 系统音频播放失败: {e}")
    
    def stop_system_audio(self):
        """停止系统音频播放器"""
        try:
            if self.audio_process:
                self.audio_process.terminate()
                self.audio_process = None
                print("[信息] 系统音频播放器已停止")
        except Exception as e:
            print(f"[错误] 停止系统音频失败: {e}")
    
    def take_screenshot(self):
        """截图功能"""
        try:
            if not self.video_capture:
                messagebox.showwarning("警告", "请先加载视频文件")
                return
            
            # 获取当前帧
            with self.play_lock:
                if not self.video_capture or not self.video_capture.isOpened():
                    return
                
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame)
                ret, frame = self.video_capture.read()
                
                if not ret:
                    messagebox.showerror("错误", "无法读取当前帧")
                    return
            
            # 保存截图
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.jpg"
            file_path = filedialog.asksaveasfilename(
                title="保存截图",
                defaultextension=".jpg",
                initialfile=filename,
                filetypes=[("JPEG文件", "*.jpg"), ("PNG文件", "*.png"), ("所有文件", "*.*")]
            )
            
            if file_path:
                cv2.imwrite(file_path, frame)
                messagebox.showinfo("成功", f"截图已保存: {file_path}")
                self.update_info(f"截图已保存: {os.path.basename(file_path)}")
        
        except Exception as e:
            print(f"Screenshot failed: {e}")
            messagebox.showerror("错误", f"截图失败: {e}")
    
    def toggle_fullscreen(self):
        """切换全屏模式"""
        try:
            if not self.video_capture:
                messagebox.showwarning("警告", "请先加载视频")
                return
            
            self.is_fullscreen = not self.is_fullscreen
            
            if self.is_fullscreen:
                # 进入全屏模式
                self.root.attributes('-fullscreen', True)
                print("[信息] 进入全屏模式")
            else:
                # 退出全屏模式
                self.root.attributes('-fullscreen', False)
                print("[信息] 退出全屏模式")
                
        except Exception as e:
            print(f"[错误] 全屏切换失败: {e}")
            messagebox.showerror("错误", f"全屏切换失败: {e}")
    
    def extract_current_frame(self):
        """提取当前帧并进行处理"""
        try:
            if not self.video_capture:
                messagebox.showwarning("Warning", "Please load video file first")
                return
            
            # 获取当前帧
            with self.play_lock:
                if not self.video_capture or not self.video_capture.isOpened():
                    return
                
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame)
                ret, frame = self.video_capture.read()
                
                if not ret:
                    messagebox.showerror("Error", "Cannot read current frame")
                    return
            
            # 计算时间戳
            timestamp = self.current_frame / self.fps if self.fps > 0 else 0
            
            # 创建帧数据
            frame_data = FrameData(
                frame_number=self.current_frame,
                timestamp=timestamp,
                image=frame.copy()
            )
            
            # 添加到列表
            self.frame_data_list.append(frame_data)
            
            # 更新信息显示
            self.update_info(f"已提取帧 {self.current_frame} (时间: {timestamp:.2f}s)")
            
            messagebox.showinfo("成功", f"已提取第 {self.current_frame} 帧")
        
        except Exception as e:
            print(f"Frame extraction failed: {e}")
            messagebox.showerror("错误", f"提取帧失败: {e}")
    
    def perform_ocr(self):
        """执行OCR识别"""
        try:
            if not OCR_AVAILABLE:
                messagebox.showwarning("警告", "OCR功能不可用，请安装: pip install pytesseract")
                return
            
            if not self.video_capture:
                messagebox.showwarning("警告", "请先加载视频文件")
                return
            
            # 获取当前帧
            with self.play_lock:
                if not self.video_capture or not self.video_capture.isOpened():
                    return
                
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame)
                ret, frame = self.video_capture.read()
                
                if not ret:
                    messagebox.showerror("错误", "无法读取当前帧")
                    return
            
            # 执行OCR识别
            try:
                text = pytesseract.image_to_string(frame, lang='chi_sim+eng')
            except Exception as ocr_error:
                if "tesseract is not installed" in str(ocr_error):
                    messagebox.showwarning("警告", "Tesseract未安装，请安装Tesseract OCR引擎")
                    return
                else:
                    raise ocr_error
            
            if text.strip():
                # 更新信息显示
                self.update_info(f"OCR识别结果 (帧 {self.current_frame}):\n{text.strip()}")
                
                # 更新帧数据
                if self.frame_data_list:
                    self.frame_data_list[-1].text_content = text.strip()
                
                messagebox.showinfo("OCR识别结果", text.strip())
            else:
                messagebox.showinfo("OCR识别结果", "未识别到文字内容")
        
        except Exception as e:
            print(f"[错误] OCR识别失败: {e}")
            messagebox.showerror("错误", f"OCR识别失败: {e}")
    
    def perform_speech_recognition(self):
        """执行语音识别"""
        try:
            if not SPEECH_AVAILABLE:
                messagebox.showwarning("警告", "语音识别功能不可用，请安装: pip install speechrecognition")
                return
            
            if not self.video_capture:
                messagebox.showwarning("警告", "请先加载视频文件")
                return
            
            # 创建语音识别器
            recognizer = sr.Recognizer()
            
            # 从视频中提取音频（这里简化处理，实际需要更复杂的音频提取）
            messagebox.showinfo("提示", "语音识别功能需要从视频中提取音频，当前版本为演示版本")
            
            # 模拟语音识别结果
            mock_text = f"这是第 {self.current_frame} 帧的模拟语音识别结果"
            
            # 更新信息显示
            self.update_info(f"语音识别结果 (帧 {self.current_frame}):\n{mock_text}")
            
            # 更新帧数据
            if self.frame_data_list:
                self.frame_data_list[-1].audio_text = mock_text
            
            messagebox.showinfo("语音识别结果", mock_text)
        
        except Exception as e:
            print(f"Speech recognition failed: {e}")
            messagebox.showerror("错误", f"语音识别失败: {e}")
    
    def export_rich_text(self):
        """导出富文本"""
        try:
            if not self.frame_data_list:
                messagebox.showwarning("警告", "没有可导出的帧数据")
                return
            
            # 选择保存文件
            file_path = filedialog.asksaveasfilename(
                title="导出富文本",
                defaultextension=".txt",
                filetypes=[("文本文件", "*.txt"), ("JSON文件", "*.json"), ("所有文件", "*.*")]
            )
            
            if not file_path:
                return
            
            # 生成富文本内容
            rich_text = []
            rich_text.append(f"视频文件: {os.path.basename(self.video_path)}")
            rich_text.append(f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            rich_text.append("=" * 50)
            
            for frame_data in self.frame_data_list:
                rich_text.append(f"\n帧 {frame_data.frame_number} (时间: {frame_data.timestamp:.2f}s)")
                rich_text.append("-" * 30)
                
                if frame_data.text_content:
                    rich_text.append(f"OCR识别: {frame_data.text_content}")
                
                if frame_data.audio_text:
                    rich_text.append(f"语音识别: {frame_data.audio_text}")
            
            # 保存文件
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write('\n'.join(rich_text))
            
            messagebox.showinfo("成功", f"富文本已导出: {file_path}")
            self.update_info(f"富文本已导出: {os.path.basename(file_path)}")
        
        except Exception as e:
            print(f"[错误] 富文本导出失败: {e}")
            messagebox.showerror("错误", f"导出富文本失败: {e}")
    
    def update_video_info(self):
        """更新视频信息显示"""
        if self.total_frames > 0 and self.fps > 0:
            total_time = self.total_frames / self.fps
            self.total_time_label.config(text=f"{int(total_time//60):02d}:{int(total_time%60):02d}")
            # 重置进度条到开始位置
            self.progress_var.set(0)
    
    def update_time_display(self):
        """更新时间显示 - 线程安全版本"""
        try:
            if self.fps > 0:
                current_time = self.current_frame / self.fps
                
                # 使用after方法在主线程中更新UI
                def update_ui():
                    try:
                        if hasattr(self, 'current_time_label') and self.current_time_label.winfo_exists():
                            self.current_time_label.config(text=f"{int(current_time//60):02d}:{int(current_time%60):02d}")
                    except Exception as e:
                        print(f"[调试] UI更新失败: {e}")
                
                # 在主线程中执行UI更新
                self.after(0, update_ui)
        except Exception as e:
            print(f"[调试] 时间显示更新失败: {e}")
    
    def update_info(self, message: str):
        """更新信息显示"""
        try:
            timestamp = datetime.now().strftime("%H:%M:%S")
            self.info_text.insert(tk.END, f"[{timestamp}] {message}\n")
            self.info_text.see(tk.END)
        except Exception as e:
            print(f"[错误] 信息更新失败: {e}")
    
    def cleanup(self):
        """清理资源"""
        try:
            # 停止播放
            self.stop()
            
            # 释放视频捕获对象
            if self.video_capture:
                with self.play_lock:
                    self.video_capture.release()
                self.video_capture = None
            
            # 停止音频
            if PYGAME_AVAILABLE:
                pygame.mixer.stop()
                pygame.mixer.quit()
            elif self.use_system_audio:
                self.stop_system_audio()

            # 删除临时音频文件
            try:
                if self.temp_audio_path and os.path.exists(self.temp_audio_path):
                    os.remove(self.temp_audio_path)
                    self.temp_audio_path = None
            except Exception:
                pass
            
            print("[成功] 媒体播放器清理完成")
            
        except Exception as e:
            print(f"[错误] 清理失败: {e}")

# 测试函数
def test_stable_player():
    """测试稳定播放器"""
    root = ttk_bs.Window(themename="superhero")
    root.title("稳定媒体播放器测试")
    root.geometry("1200x800")
    
    # 创建播放器
    player = StableMediaPlayer(root)
    
    # 窗口关闭事件
    def on_closing():
        player.cleanup()
        root.destroy()
    
    root.protocol("WM_DELETE_WINDOW", on_closing)
    
    # 运行
    root.mainloop()

if __name__ == "__main__":
    test_stable_player()
