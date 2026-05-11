# Gesture Music Player

基于摄像头手势识别的 Web 音乐播放器。通过 MediaPipe 实时追踪手部关键点，识别手势并控制音乐播放。

![Python](https://img.shields.io/badge/Python-3.13-blue)
![Flask](https://img.shields.io/badge/Flask-3.1-green)
![MediaPipe](https://img.shields.io/badge/MediaPipe-Hands-orange)

## 功能演示

- 摄像头实时手势识别 + 手部骨架标注
- Neumorphism（新拟态）风格播放器 UI
- 7 种手势控制播放、切歌、音量

## 手势操作

| 手势 | 操作 |
|------|------|
| ✋ 手掌张开 | 播放 |
| ✊ 握拳 | 暂停 |
| 👍 竖拇指 | 下一曲 |
| ☝️ 竖食指 | 上一曲 |
| 🤏 拇指食指捏合 | 静音切换 |
| 食指弯曲（其余伸展） | 音量 +5% |
| 中指弯曲（其余伸展） | 音量 -5% |

## 技术栈

| 层 | 技术 |
|---|------|
| 后端 | Flask + Flask-SocketIO |
| 音频 | pygame.mixer |
| 视觉 | OpenCV + MediaPipe Hands |
| 视频流 | MJPEG (multipart HTTP) |
| 前端 | HTML/CSS/JS + Socket.IO |
| UI 风格 | Neumorphism (Soft UI) |

## 项目结构

```
gesture_player/
├── app.py                  # Flask + SocketIO 主入口
├── config.py               # 集中配置（手势参数、服务器、路径）
├── music_player.py         # pygame 音乐播放引擎
├── camera.py               # 摄像头采集线程（daemon thread）
├── gesture_controller.py   # 手势 → 操作翻译层（冷却机制）
├── gesture_module.py       # MediaPipe 手势识别模块
├── hand_landmarker.task    # MediaPipe 模型文件（首次运行自动下载）
├── templates/
│   └── index.html          # 播放器页面
└── static/
    ├── css/style.css       # Neumorphism 样式
    ├── js/app.js           # Socket.IO 前端逻辑
    └── music/              # 放入 .mp3 文件
```

## 快速开始

### 1. 安装依赖

```bash
python -m venv venv
source venv/bin/activate  # Windows: .\venv\Scripts\Activate.ps1

pip install flask flask-socketio pygame mutagen mediapipe opencv-python numpy
```

### 2. 放入音乐

将 `.mp3` 文件放入 `static/music/` 目录。

### 3. 运行

```bash
python app.py
```

浏览器打开 `http://127.0.0.1:5000`

## 架构概览

```
浏览器 ←──Socket.IO──→ Flask 服务器
  │                      ├── MusicPlayer (pygame.mixer)
  │                      ├── GestureController (手势→操作)
  ←──MJPEG stream────── CameraThread (daemon)
                          ├── OpenCV 摄像头采集
                          └── MediaPipe 手势识别
```

- **主线程**：Flask/SocketIO 服务器
- **守护线程**：摄像头采集 + 手势识别（不阻塞 HTTP）
- **通信**：SocketIO 双向（state_update / gesture_update / control）

## 配置

所有可调参数在 `config.py` 中集中管理：

```python
GESTURE_CONFIRM_FRAMES = 6    # 手势需稳定 N 帧才确认
GESTURE_COOLDOWN_SEC = 1.0    # 手势切换冷却时间
GESTURE_CONTROL_COOLDOWN = 1.0  # 操作触发间隔
CAMERA_INDEX = 0              # 摄像头编号
```

## License

MIT
