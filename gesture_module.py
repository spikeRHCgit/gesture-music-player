"""
手势识别模块 - gesture_module.py
模块 3 的最终产出，封装完整的手势识别流程

对外接口：
  GestureRecognizer  - 主类，输入 BGR 帧 → 输出 GestureResult
  GestureResult      - 数据类，一帧的识别结果

使用示例：
  from gesture_module import GestureRecognizer

  with GestureRecognizer() as recognizer:
      result = recognizer.process(frame)
      print(result.gesture)  # "Open" / "Fist" / "Pinch" / ...
"""

import cv2
import mediapipe as mp
import numpy as np
import time
import os
import urllib.request
from dataclasses import dataclass, field
from typing import Optional, List


# ====== 数据类 ======

@dataclass
class GestureResult:
    """一帧的手势识别结果"""
    gesture: Optional[str] = None           # 稳定后的手势名称
    raw_gesture: Optional[str] = None       # 原始手势（未防抖）
    landmarks: Optional[list] = None        # 21 个关键点（归一化坐标）
    handedness: str = "Right"               # 左/右手
    finger_states: List[bool] = field(default_factory=list)  # 5 指状态
    pinch_distance: float = 0.0             # 捏合距离
    hand_detected: bool = False             # 是否检测到手


# ====== 手势定义 ======

GESTURE_MAP = {
    (False, False, False, False, False): "Fist",         # 握拳：5 指全收
    (True,  True,  True,  True,  True):  "Open",         # 张开：5 指全伸
    (True,  False, False, False, False): "Thumb Up",     # 竖拇指：仅拇指
    (False, True,  False, False, False): "Index Up",     # 食指：仅食指
    (True,  False, True,  True,  True):  "Index Bend",   # 食指弯曲（音量+5%）
    (True,  True,  False, True,  True):  "Middle Bend",  # 中指弯曲（音量-5%）
}

# 手部骨架连接（用于外部绘制，公开常量）
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (0, 9), (9, 10), (10, 11), (11, 12),
    (0, 13), (13, 14), (14, 15), (15, 16),
    (0, 17), (17, 18), (18, 19), (19, 20),
    (5, 9), (9, 13), (13, 17),
]


# ====== 防抖器 ======

class GestureStabilizer:
    """
    手势防抖器：连续帧确认 + 冷却时间 + 无手延迟

    三重防抖策略：
    1. 连续帧确认：新手势必须连续 N 帧一致才生效 → 消除闪烁
    2. 冷却时间：手势切换后一段时间内不再切换 → 防止过渡期误触发
    3. 无手延迟：连续 M 帧无手才判定为"无手" → 避免偶尔漏检
    """

    def __init__(self, confirm_frames=3, cooldown_sec=0.3, no_hand_frames=5):
        self.confirm_frames = confirm_frames
        self.cooldown_sec = cooldown_sec
        self.no_hand_frames = no_hand_frames

        self.pending_gesture = None
        self.pending_count = 0
        self.confirmed = None
        self.last_switch_time = 0
        self.no_hand_count = 0

    def update(self, raw_gesture):
        """
        输入当前帧的原始手势（str 或 None），返回稳定后的手势

        参数：
          raw_gesture: "Fist" / "Open" / ... / None（无手）

        返回：
          稳定后的手势字符串，或 None
        """
        # 无手处理
        if raw_gesture is None:
            self.no_hand_count += 1
            if self.no_hand_count >= self.no_hand_frames:
                self.confirmed = None
                self.pending_gesture = None
                self.pending_count = 0
            return self.confirmed

        # 有手 → 重置无手计数
        self.no_hand_count = 0

        # 连续帧确认
        if raw_gesture == self.pending_gesture:
            self.pending_count += 1
        else:
            self.pending_gesture = raw_gesture
            self.pending_count = 1

        # 达到确认帧数 + 冷却检查
        if self.pending_count >= self.confirm_frames:
            if self.pending_gesture != self.confirmed:
                now = time.time()
                if now - self.last_switch_time >= self.cooldown_sec:
                    self.confirmed = self.pending_gesture
                    self.last_switch_time = now

        return self.confirmed

    def reset(self):
        """重置所有内部状态"""
        self.pending_gesture = None
        self.pending_count = 0
        self.confirmed = None
        self.last_switch_time = 0
        self.no_hand_count = 0


# ====== 主类 ======

class GestureRecognizer:
    """
    手势识别器：输入 BGR 帧 → 输出 GestureResult

    封装了 MediaPipe HandLandmarker 初始化、手指状态判断、
    手势分类、防抖稳定的完整流程。

    使用方式：
      with GestureRecognizer() as recognizer:
          result = recognizer.process(frame)
          print(result.gesture)
    """

    def __init__(self,
                 model_path=None,
                 pinch_threshold=0.05,
                 confirm_frames=3,
                 cooldown_sec=0.3,
                 no_hand_frames=5,
                 min_detection_confidence=0.7,
                 min_presence_confidence=0.5,
                 min_tracking_confidence=0.5):
        """
        参数：
          model_path: 模型文件路径，None=自动查找/下载
          pinch_threshold: 捏合距离阈值（归一化坐标，默认 0.05）
          confirm_frames: 防抖 - 连续确认帧数（默认 3）
          cooldown_sec: 防抖 - 冷却时间秒（默认 0.3）
          no_hand_frames: 防抖 - 无手延迟帧数（默认 5）
          min_detection_confidence: 手部检测置信度阈值
          min_presence_confidence: 手部存在置信度阈值
          min_tracking_confidence: 手部追踪置信度阈值
        """
        self.pinch_threshold = pinch_threshold

        # 初始化防抖器
        self._stabilizer = GestureStabilizer(
            confirm_frames=confirm_frames,
            cooldown_sec=cooldown_sec,
            no_hand_frames=no_hand_frames
        )

        # 解析模型路径
        resolved_path = self._resolve_model_path(model_path)

        # 初始化 MediaPipe HandLandmarker
        BaseOptions = mp.tasks.BaseOptions
        HandLandmarker = mp.tasks.vision.HandLandmarker
        HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
        RunningMode = mp.tasks.vision.RunningMode

        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=resolved_path),
            running_mode=RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_presence_confidence,
            min_tracking_confidence=min_tracking_confidence
        )
        self._landmarker = HandLandmarker.create_from_options(options)
        self._frame_count = 0

    def process(self, frame):
        """
        处理一帧 BGR 图像，返回 GestureResult

        参数：
          frame: numpy 数组，BGR 格式（OpenCV 读取的原始格式）

        返回：
          GestureResult 对象
        """
        # BGR → RGB → mp.Image
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        # MediaPipe 检测
        self._frame_count += 1
        detection = self._landmarker.detect_for_video(mp_image, self._frame_count)

        # 默认结果（无手）
        result = GestureResult()

        if detection.hand_landmarks:
            hand_lms = detection.hand_landmarks[0]
            result.hand_detected = True
            result.landmarks = hand_lms

            # 获取左右手信息
            handedness = "Right"
            if detection.handedness:
                handedness = detection.handedness[0][0].category_name
            result.handedness = handedness

            # 判断 5 指状态
            finger_states = self._get_finger_states(hand_lms, handedness)
            result.finger_states = finger_states

            # 分类手势
            raw_gesture, pinch_dist = self._classify_gesture(finger_states, hand_lms)
            result.raw_gesture = raw_gesture
            result.pinch_distance = pinch_dist

            # 防抖
            stable_gesture = self._stabilizer.update(raw_gesture)
            result.gesture = stable_gesture
        else:
            # 无手 → 防抖器也需要更新（处理无手延迟）
            stable_gesture = self._stabilizer.update(None)
            result.gesture = stable_gesture

        return result

    def close(self):
        """释放 MediaPipe 资源"""
        if self._landmarker:
            self._landmarker.close()
            self._landmarker = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    # ====== 内部方法 ======

    @staticmethod
    def _resolve_model_path(model_path):
        """
        确定模型文件路径

        优先级：
        1. 用户显式指定的路径
        2. 模块所在目录下的 hand_landmarker.task
        3. 都找不到 → 自动下载到模块目录
        """
        if model_path and os.path.exists(model_path):
            return model_path

        module_dir = os.path.dirname(os.path.abspath(__file__))
        default_path = os.path.join(module_dir, "hand_landmarker.task")

        if os.path.exists(default_path):
            return default_path

        # 自动下载
        url = ("https://storage.googleapis.com/mediapipe-models/"
               "hand_landmarker/hand_landmarker/float16/latest/"
               "hand_landmarker.task")
        print(f"模型文件未找到，正在下载到 {default_path} ...")
        urllib.request.urlretrieve(url, default_path)
        print("下载完成！")
        return default_path

    @staticmethod
    def _get_finger_states(hand_lms, handedness="Right"):
        """
        判断 5 根手指的伸直/弯曲状态

        返回：[拇指, 食指, 中指, 无名指, 小指]，True=伸直 False=弯曲
        """
        fingers = []

        # 拇指（x 方向判断）
        thumb_tip = hand_lms[4]
        thumb_ip = hand_lms[3]
        if handedness == "Left":
            fingers.append(thumb_tip.x < thumb_ip.x)
        else:
            fingers.append(thumb_tip.x > thumb_ip.x)

        # 四指（y 方向判断）
        tip_ids = [8, 12, 16, 20]
        mcp_ids = [5, 9, 13, 17]
        for tip_id, mcp_id in zip(tip_ids, mcp_ids):
            fingers.append(hand_lms[tip_id].y < hand_lms[mcp_id].y)

        return fingers

    def _classify_gesture(self, finger_states, hand_lms):
        """
        综合手势分类：先检查捏合距离，再模式匹配

        返回：(手势名称, 捏合距离)
        """
        thumb_tip = hand_lms[4]
        index_tip = hand_lms[8]
        p1 = np.array([thumb_tip.x, thumb_tip.y])
        p2 = np.array([index_tip.x, index_tip.y])
        pinch_dist = np.linalg.norm(p1 - p2)

        # 判断捏合：拇指食指距离近 + 其余手指不能全收（防止与握拳混淆）
        curled_count = sum(1 for state in finger_states if not state)
        if pinch_dist < self.pinch_threshold and curled_count < 3:
            return "Pinch", pinch_dist

        # 模式匹配
        key = tuple(finger_states)
        gesture = GESTURE_MAP.get(key, "Unknown")

        return gesture, pinch_dist
