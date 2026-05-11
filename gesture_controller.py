"""
手势控制器 - gesture_controller.py
将手势识别结果翻译为音乐播放器操作

职责：
  - 接收手势字符串 → 查表映射为操作 → 调用 MusicPlayer 方法
  - 包含冷却机制，防止同一手势重复触发
"""

import time
from typing import Optional

from config import GESTURE_ACTION_MAP, GESTURE_CONTROL_COOLDOWN
from music_player import MusicPlayer


class GestureController:
    """
    手势 → 播放操作 的翻译层

    收到手势变化通知后：
      1. 查 GESTURE_ACTION_MAP 找到对应操作
      2. 检查冷却时间（同一操作不重复触发）
      3. 调用 MusicPlayer 对应方法
      4. 通过 SocketIO 广播最新状态
    """

    def __init__(self, music_player: MusicPlayer, socketio):
        """
        参数：
          music_player: 音乐播放器实例
          socketio: Flask-SocketIO 实例，用于广播状态更新
        """
        self._player = music_player
        self._socketio = socketio

        # 冷却追踪：记录每个操作上次触发的时间
        self._last_action_time: dict = {}

    def on_gesture(self, gesture: Optional[str]) -> None:
        """
        手势变化回调（由 CameraThread 调用）

        参数：
          gesture: 稳定后的手势名称，或 None（无手）
        """
        # 忽略无效手势
        if gesture is None or gesture == "Unknown":
            return

        # 查表：手势 → 操作
        action = GESTURE_ACTION_MAP.get(gesture)
        if action is None:
            return

        # 冷却检查：同一操作在冷却期内不重复触发
        now = time.time()
        last_time = self._last_action_time.get(action, 0)
        if now - last_time < GESTURE_CONTROL_COOLDOWN:
            return

        # 执行操作
        self._execute(action)
        self._last_action_time[action] = now

        # 广播最新状态
        self._socketio.emit("state_update", self._player.get_state())

        print(f"[GestureCtrl] {gesture} → {action}")

    def _execute(self, action: str) -> None:
        """
        执行具体操作

        参数：
          action: 操作名称 (play/pause/next/prev/mute_toggle)
        """
        try:
            if action == "play":
                self._player.play()
            elif action == "pause":
                self._player.pause()
            elif action == "next":
                self._player.next_track()
            elif action == "prev":
                self._player.prev_track()
            elif action == "mute_toggle":
                self._player.mute_toggle()
            elif action == "volume_up":
                self._player.volume_up()
            elif action == "volume_down":
                self._player.volume_down()
            else:
                print(f"[GestureCtrl] 未知操作: {action}")
        except Exception as e:
            print(f"[GestureCtrl] 执行操作失败 [{action}]: {e}")
