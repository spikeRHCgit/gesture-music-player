"""
音乐播放模块 - music_player.py
封装 pygame.mixer，提供播放/暂停/切歌/音量控制等接口

对外接口：
  MusicPlayer  - 主类，管理播放列表和播放状态
"""

import os
import time
import pygame
from typing import List, Dict, Optional

from config import SUPPORTED_FORMATS


class MusicPlayer:
    """
    音乐播放器：基于 pygame.mixer.music

    功能：
      - 扫描目录加载播放列表
      - 播放/暂停/切歌/音量/静音/跳转
      - get_state() 返回完整状态字典（供 SocketIO 推送）
    """

    def __init__(self, music_dir: str, default_volume: float = 0.5):
        """
        参数：
          music_dir: 音乐文件目录路径
          default_volume: 默认音量 (0.0~1.0)
        """
        # 初始化 pygame mixer
        pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=2048)

        # 扫描音乐文件
        self._music_dir = music_dir
        self._track_list: List[str] = self._scan_music(music_dir)
        self._track_index: int = 0

        # 播放状态
        self._playing: bool = False
        self._volume: float = default_volume
        self._muted: bool = False
        self._pre_mute_volume: float = default_volume

        # 时间追踪
        self._play_start_time: float = 0.0      # 本次播放开始的时刻
        self._accumulated_pos: float = 0.0       # 暂停前已累积的播放位置

        # 设置初始音量
        pygame.mixer.music.set_volume(self._volume)

        # 注册播放结束事件 → 自动下一曲
        self._END_EVENT = pygame.USEREVENT + 1
        pygame.mixer.music.set_endevent(self._END_EVENT)

        # 加载第一首（不播放）
        if self._track_list:
            self._load_current()

        print(f"[MusicPlayer] 已加载 {len(self._track_list)} 首曲目")

    # ====== 公开方法 ======

    def play(self) -> None:
        """播放当前曲目（或从暂停恢复）"""
        if not self._track_list:
            return

        if pygame.mixer.music.get_busy():
            # 已经在播放
            return

        if self._playing is False and self._accumulated_pos > 0:
            # 从暂停恢复
            pygame.mixer.music.unpause()
        else:
            # 从头播放
            pygame.mixer.music.play()
            self._accumulated_pos = 0.0

        self._playing = True
        self._play_start_time = time.time()

    def pause(self) -> None:
        """暂停播放"""
        if self._playing and pygame.mixer.music.get_busy():
            pygame.mixer.music.pause()
            # 累积已播放时间
            self._accumulated_pos += time.time() - self._play_start_time
            self._playing = False

    def toggle(self) -> None:
        """播放/暂停切换"""
        if self._playing:
            self.pause()
        else:
            self.play()

    def next_track(self) -> None:
        """下一曲"""
        if not self._track_list:
            return
        self._track_index = (self._track_index + 1) % len(self._track_list)
        self._play_track()

    def prev_track(self) -> None:
        """上一曲"""
        if not self._track_list:
            return
        self._track_index = (self._track_index - 1) % len(self._track_list)
        self._play_track()

    def set_volume(self, value: float) -> None:
        """
        设置音量

        参数：
          value: 0.0~1.0
        """
        self._volume = max(0.0, min(1.0, value))
        self._muted = False
        pygame.mixer.music.set_volume(self._volume)

    def volume_up(self, step: float = 0.05) -> None:
        """音量 +step（0.0~1.0）"""
        self.set_volume(self._volume + step)

    def volume_down(self, step: float = 0.05) -> None:
        """音量 -step（0.0~1.0）"""
        self.set_volume(self._volume - step)

    def mute_toggle(self) -> None:
        """静音/取消静音"""
        if self._muted:
            # 取消静音：恢复之前的音量
            self._muted = False
            self._volume = self._pre_mute_volume
        else:
            # 静音：记住当前音量，设为 0
            self._muted = True
            self._pre_mute_volume = self._volume
            self._volume = 0.0

        pygame.mixer.music.set_volume(self._volume)

    def seek(self, position: float) -> None:
        """
        跳转到指定位置

        参数：
          position: 目标位置（秒）
        """
        if not self._track_list:
            return

        # pygame.mixer.music.set_pos 对 mp3 支持有限
        # 重新播放并跳转
        pygame.mixer.music.play(start=position)
        self._accumulated_pos = position
        self._play_start_time = time.time()
        self._playing = True

    def get_position(self) -> float:
        """获取当前播放位置（秒）"""
        if self._playing:
            return self._accumulated_pos + (time.time() - self._play_start_time)
        return self._accumulated_pos

    def get_duration(self) -> float:
        """
        获取当前曲目时长（秒）

        尝试用 mutagen 解析，失败则返回 0.0
        """
        if not self._track_list:
            return 0.0

        filepath = self._get_current_path()
        try:
            from mutagen import File as MutagenFile
            audio = MutagenFile(filepath)
            if audio and audio.info:
                return audio.info.length
        except Exception:
            pass
        return 0.0

    def get_state(self) -> Dict:
        """
        返回完整播放器状态（对应 INTERFACE.md 中 state_update 格式）
        """
        return {
            "playing": self._playing,
            "current_track": self._track_list[self._track_index] if self._track_list else "",
            "track_index": self._track_index,
            "track_list": self._track_list,
            "volume": self._volume,
            "position": self.get_position(),
            "duration": self.get_duration(),
        }

    def check_events(self) -> bool:
        """
        检查 pygame 事件（需要被定期调用）

        返回：是否发生了自动切歌
        """
        for event in pygame.event.get():
            if event.type == self._END_EVENT:
                # 当前曲目播放完毕 → 自动下一曲
                self._track_index = (self._track_index + 1) % len(self._track_list)
                self._play_track()
                return True
        return False

    def close(self) -> None:
        """释放 pygame 资源"""
        pygame.mixer.music.stop()
        pygame.mixer.quit()

    # ====== 内部方法 ======

    @staticmethod
    def _scan_music(music_dir: str) -> List[str]:
        """扫描目录下的音乐文件，按文件名排序"""
        if not os.path.isdir(music_dir):
            print(f"[MusicPlayer] 警告：音乐目录不存在 {music_dir}")
            return []

        tracks = [
            f for f in sorted(os.listdir(music_dir))
            if os.path.isfile(os.path.join(music_dir, f))
            and f.lower().endswith(SUPPORTED_FORMATS)
        ]
        return tracks

    def _get_current_path(self) -> str:
        """获取当前曲目的完整路径"""
        return os.path.join(self._music_dir, self._track_list[self._track_index])

    def _load_current(self) -> None:
        """加载当前曲目（不播放）"""
        if not self._track_list:
            return
        try:
            filepath = self._get_current_path()
            pygame.mixer.music.load(filepath)
        except Exception as e:
            print(f"[MusicPlayer] 加载失败: {e}")

    def _play_track(self) -> None:
        """加载并播放当前曲目"""
        self._load_current()
        pygame.mixer.music.play()
        self._playing = True
        self._accumulated_pos = 0.0
        self._play_start_time = time.time()
