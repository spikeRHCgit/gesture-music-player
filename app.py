"""
手势音乐播放器 - 主入口
Flask + SocketIO 服务器，组装所有模块

运行方式：python gesture_player/app.py
浏览器打开 http://127.0.0.1:5000
"""

from flask import Flask, Response, render_template, jsonify
from flask_socketio import SocketIO, emit

from config import (
    HOST, PORT, DEBUG, MUSIC_DIR, DEFAULT_VOLUME,
    GESTURE_CONFIRM_FRAMES, GESTURE_COOLDOWN_SEC,
    GESTURE_NO_HAND_FRAMES, PINCH_THRESHOLD, MJPEG_QUALITY,
)
from music_player import MusicPlayer
from camera import CameraThread
from gesture_controller import GestureController

# ====== 创建 Flask 应用 ======
app = Flask(__name__)
app.config["SECRET_KEY"] = "gesture-player-secret"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

# ====== 初始化各模块 ======
player = MusicPlayer(MUSIC_DIR, DEFAULT_VOLUME)
controller = GestureController(player, socketio)
camera = CameraThread(socketio)

# 连接：摄像头手势变化 → 控制器
camera.on_gesture_change = controller.on_gesture


# ====== HTTP 路由 ======

@app.route("/")
def index():
    """主页"""
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    """MJPEG 视频流"""
    def generate():
        while True:
            frame_bytes = camera.get_latest_frame()
            if frame_bytes is not None:
                yield (b"--frame\r\n"
                       b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n")
            socketio.sleep(0.03)  # ~30fps 上限
    return Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/state")
def api_state():
    """获取当前播放器完整状态"""
    return jsonify(player.get_state())


# ====== SocketIO 事件 ======

@socketio.on("control")
def handle_control(data):
    """处理前端控制指令"""
    action = data.get("action")
    value = data.get("value")

    if action == "play":
        player.play()
    elif action == "pause":
        player.pause()
    elif action == "toggle":
        player.toggle()
    elif action == "next":
        player.next_track()
    elif action == "prev":
        player.prev_track()
    elif action == "volume" and value is not None:
        player.set_volume(float(value))
    elif action == "volume_up":
        player.volume_up()
    elif action == "volume_down":
        player.volume_down()
    elif action == "seek" and value is not None:
        player.seek(float(value))

    # 操作后广播最新状态
    socketio.emit("state_update", player.get_state())


# ====== 启动 ======

if __name__ == "__main__":
    print("=" * 50)
    print("  手势音乐播放器")
    print(f"  浏览器打开 http://127.0.0.1:{PORT}")
    print("  按 Ctrl+C 退出")
    print("=" * 50)

    # 启动摄像头线程
    camera.start()

    try:
        socketio.run(app, host=HOST, port=PORT, debug=DEBUG)
    finally:
        camera.release()
        player.close()
