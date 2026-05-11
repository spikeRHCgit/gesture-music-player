"""
全局配置 - config.py
所有可调参数集中管理，其他模块 from config import * 引用
"""

import os

# ====== 路径 ======
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MUSIC_DIR = os.path.join(BASE_DIR, "static", "music")

# ====== 服务器 ======
HOST = "0.0.0.0"
PORT = 5000
DEBUG = False

# ====== 摄像头 ======
CAMERA_INDEX = 0
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
MJPEG_QUALITY = 80          # JPEG 编码质量 (0-100)
FRAME_MIRROR = True          # 水平翻转（镜像模式）

# ====== 手势识别 ======
GESTURE_CONFIRM_FRAMES = 6   # 防抖：连续确认帧数（提高稳定性）
GESTURE_COOLDOWN_SEC = 1.0   # 防抖：冷却时间（秒）
GESTURE_NO_HAND_FRAMES = 8   # 防抖：无手延迟帧数
PINCH_THRESHOLD = 0.05       # 捏合距离阈值

# ====== 手势 → 操作映射 ======
GESTURE_ACTION_MAP = {
    "Open":        "play",
    "Fist":        "pause",
    "Thumb Up":    "next",
    "Index Up":    "prev",
    "Pinch":       "mute_toggle",
    "Index Bend":  "volume_up",
    "Middle Bend": "volume_down",
}

# ====== 手势控制 ======
GESTURE_CONTROL_COOLDOWN = 1.0   # 同一手势触发操作后的冷却时间（秒）

# ====== 音乐播放 ======
DEFAULT_VOLUME = 0.5         # 默认音量 (0.0-1.0)
SUPPORTED_FORMATS = (".mp3", ".wav", ".ogg")

# ====== SocketIO 节流 ======
GESTURE_EMIT_INTERVAL = 0.1  # 手势状态推送最小间隔（秒）
STATE_EMIT_INTERVAL = 0.5    # 播放状态推送最小间隔（秒）
