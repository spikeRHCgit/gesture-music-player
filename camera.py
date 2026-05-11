"""
摄像头线程模块 - camera.py
后台线程采集摄像头画面 → 手势识别 → 骨架标注 → MJPEG 编码

对外接口：
  CameraThread  - 守护线程，启动后持续产出带标注的 JPEG 帧
"""

import cv2
import threading
import time
import numpy as np
from typing import Optional, Callable

from config import (
    CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT,
    MJPEG_QUALITY, FRAME_MIRROR,
    GESTURE_CONFIRM_FRAMES, GESTURE_COOLDOWN_SEC,
    GESTURE_NO_HAND_FRAMES, PINCH_THRESHOLD,
    GESTURE_EMIT_INTERVAL,
)
from gesture_module import GestureRecognizer, GestureResult, HAND_CONNECTIONS


class CameraThread(threading.Thread):
    """
    摄像头采集 + 手势识别线程

    职责：
      1. 打开摄像头，逐帧读取
      2. 每帧送入 GestureRecognizer → 获取手势结果
      3. 在画面上绘制手部骨架
      4. 编码为 JPEG 存入 latest_frame（供 MJPEG 端点读取）
      5. 手势变化时调用回调 + 通过 SocketIO 推送
    """

    def __init__(self, socketio):
        """
        参数：
          socketio: Flask-SocketIO 实例，用于推送 gesture_update 事件
        """
        super().__init__(daemon=True)
        self._socketio = socketio
        self._running = False

        # 最新帧（线程安全）
        self._latest_frame: Optional[bytes] = None
        self._frame_lock = threading.Lock()

        # 手势变化回调（由 app.py 设置）
        self.on_gesture_change: Optional[Callable[[Optional[str]], None]] = None

        # 上一次稳定手势（用于检测变化）
        self._last_gesture: Optional[str] = None

        # SocketIO 节流
        self._last_emit_time: float = 0.0

    def run(self) -> None:
        """线程主循环"""
        self._running = True

        # 打开摄像头
        cap = cv2.VideoCapture(CAMERA_INDEX)
        if not cap.isOpened():
            print("[Camera] 错误：无法打开摄像头")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
        print(f"[Camera] 摄像头已打开 ({CAMERA_WIDTH}x{CAMERA_HEIGHT})")

        # 创建手势识别器
        recognizer = GestureRecognizer(
            confirm_frames=GESTURE_CONFIRM_FRAMES,
            cooldown_sec=GESTURE_COOLDOWN_SEC,
            no_hand_frames=GESTURE_NO_HAND_FRAMES,
            pinch_threshold=PINCH_THRESHOLD,
        )

        try:
            while self._running:
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.01)
                    continue

                # 镜像翻转
                if FRAME_MIRROR:
                    frame = cv2.flip(frame, 1)

                # 手势识别
                result = recognizer.process(frame)

                # 绘制手部骨架
                if result.hand_detected and result.landmarks:
                    self._draw_skeleton(frame, result)

                # 检测手势变化 → 触发回调
                if result.gesture != self._last_gesture:
                    self._last_gesture = result.gesture
                    if self.on_gesture_change:
                        try:
                            self.on_gesture_change(result.gesture)
                        except Exception as e:
                            print(f"[Camera] 手势回调异常: {e}")

                # 通过 SocketIO 推送手势状态（节流）
                now = time.time()
                if now - self._last_emit_time >= GESTURE_EMIT_INTERVAL:
                    self._last_emit_time = now
                    self._socketio.emit("gesture_update", {
                        "gesture": result.gesture,
                        "raw_gesture": result.raw_gesture,
                        "hand_detected": result.hand_detected,
                    })

                # 编码 JPEG
                encode_params = [cv2.IMWRITE_JPEG_QUALITY, MJPEG_QUALITY]
                ret, buffer = cv2.imencode(".jpg", frame, encode_params)
                if ret:
                    with self._frame_lock:
                        self._latest_frame = buffer.tobytes()

        finally:
            recognizer.close()
            cap.release()
            print("[Camera] 摄像头已释放")

    def get_latest_frame(self) -> Optional[bytes]:
        """
        获取最新的 JPEG 帧（线程安全）

        返回：JPEG 字节数据，或 None（摄像头未就绪）
        """
        with self._frame_lock:
            return self._latest_frame

    def release(self) -> None:
        """通知线程停止"""
        self._running = False

    # ====== 内部方法 ======

    @staticmethod
    def _draw_skeleton(frame: np.ndarray, result: GestureResult) -> None:
        """
        在帧上绘制手部骨架（关键点 + 连线）

        参数：
          frame: BGR 图像（直接修改）
          result: 手势识别结果（包含 landmarks）
        """
        h, w = frame.shape[:2]
        landmarks = result.landmarks

        # 将归一化坐标转为像素坐标
        points = []
        for lm in landmarks:
            px = int(lm.x * w)
            py = int(lm.y * h)
            points.append((px, py))

        # 绘制连线（青色）
        for start, end in HAND_CONNECTIONS:
            if start < len(points) and end < len(points):
                cv2.line(frame, points[start], points[end],
                         (255, 255, 0), 2, cv2.LINE_AA)

        # 绘制关键点（绿色圆点）
        for px, py in points:
            cv2.circle(frame, (px, py), 4, (0, 255, 0), -1, cv2.LINE_AA)

        # 在画面左上角显示手势信息
        gesture_text = result.gesture or "---"
        raw_text = result.raw_gesture or "---"
        cv2.putText(frame, f"Gesture: {gesture_text}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(frame, f"Raw: {raw_text}", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
