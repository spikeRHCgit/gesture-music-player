# 接口契约文档

> 前后端并行开发的唯一依据。前端和后端 agent 都必须严格遵守此文档。

## 项目结构

```
gesture_player/
├── app.py                   # Flask + SocketIO 主入口
├── config.py                # 全局配置
├── music_player.py          # pygame.mixer 封装
├── camera.py                # 摄像头线程 + 手势识别
├── gesture_controller.py    # 手势 → 播放操作映射
├── gesture_module.py        # 模块3产出，手势识别核心（已复制，不要修改）
├── INTERFACE.md             # 本文件
├── static/
│   ├── css/style.css        # Neumorphism 样式
│   ├── js/app.js            # SocketIO 客户端 + UI 逻辑
│   └── music/               # 音乐文件目录（放 .mp3）
└── templates/
    └── index.html           # 播放器页面
```

---

## 一、HTTP 路由

### GET /
返回 `templates/index.html` 页面。

### GET /video_feed
MJPEG 视频流。前端用 `<img src="/video_feed">` 接收。
返回带手部骨架标注的摄像头画面。

### GET /api/state
页面初次加载时拉取完整播放器状态。

**响应 JSON**：
```json
{
  "playing": false,
  "current_track": "歌曲名.mp3",
  "track_index": 0,
  "track_list": ["歌曲1.mp3", "歌曲2.mp3", ...],
  "volume": 0.5,
  "position": 0.0,
  "duration": 0.0
}
```

---

## 二、SocketIO 事件

### 后端 → 前端（服务器 emit）

| 事件名 | 数据 | 触发时机 |
|--------|------|---------|
| `state_update` | `{ playing, current_track, track_index, volume, position, duration }` | 播放状态发生任何变化时 |
| `gesture_update` | `{ gesture, raw_gesture, hand_detected }` | 每帧手势识别结果（约 10-15fps 节流） |

**`state_update` 数据格式**：
```json
{
  "playing": true,
  "current_track": "歌曲名.mp3",
  "track_index": 1,
  "volume": 0.7,
  "position": 45.2,
  "duration": 210.0
}
```

**`gesture_update` 数据格式**：
```json
{
  "gesture": "Open",
  "raw_gesture": "Open",
  "hand_detected": true
}
```

`gesture` 可能的值：`"Fist"`, `"Open"`, `"Thumb Up"`, `"Index Up"`, `"Pinch"`, `"Unknown"`, `null`

### 前端 → 后端（客户端 emit）

| 事件名 | 数据 | 说明 |
|--------|------|------|
| `control` | `{ action: "play" }` | 播放 |
| `control` | `{ action: "pause" }` | 暂停 |
| `control` | `{ action: "toggle" }` | 播放/暂停切换 |
| `control` | `{ action: "next" }` | 下一曲 |
| `control` | `{ action: "prev" }` | 上一曲 |
| `control` | `{ action: "volume", value: 0.7 }` | 设置音量（0.0~1.0） |
| `control` | `{ action: "seek", value: 45.0 }` | 跳转到指定秒数 |

---

## 三、手势 → 操作映射

| 手势 | 操作 |
|------|------|
| Open（手掌张开）| 播放 |
| Fist（握拳）| 暂停 |
| Thumb Up（竖拇指）| 下一曲 |
| Index Up（食指）| 上一曲 |
| Pinch（捏合）| 静音切换 |

映射逻辑在 `gesture_controller.py` 中实现，前端不需要关心。
前端只需要根据 `gesture_update` 事件显示当前手势状态。

---

## 四、UI 设计规范

### 风格：Neumorphism (Soft UI)

- **背景色**：`#e0e5ec`
- **凸起阴影**：`box-shadow: 8px 8px 16px #b8bec7, -8px -8px 16px #ffffff`
- **凹陷阴影**：`box-shadow: inset 4px 4px 8px #b8bec7, inset -4px -4px 8px #ffffff`
- **强调色**：`#6c63ff`（蓝紫色，用于进度条、激活状态）
- **圆角**：大容器 20-30px，按钮 50%（圆形）
- **无边框**，纯靠阴影定义层次

### 布局

- 播放器卡片居中悬浮（凸起效果）
- 卡片内：封面占位 → 曲目名 → 进度条 → 控制按钮 → 音量条 → 手势提示
- 摄像头小窗固定在右下角（凹陷效果，约 280×210）
- 所有控件可鼠标操作 + 手势驱动

### 动态效果

- 播放/暂停按钮：点击时凸起→凹陷切换
- 进度条、音量条：SocketIO 推送实时更新
- 手势提示：文字 + 淡入淡出过渡
- 切歌时曲目名过渡动画

---

## 五、技术栈

- **后端**：Flask + Flask-SocketIO + pygame + OpenCV + MediaPipe
- **前端**：HTML + CSS + vanilla JS + Socket.IO client
- **通信**：SocketIO（实时双向）+ MJPEG（视频流）+ REST（初始加载）
