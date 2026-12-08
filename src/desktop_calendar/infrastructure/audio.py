# coding: utf-8
import os
import wave

from PyQt6.QtCore import QObject

from desktop_calendar.config.manager import get_logger

try:
    import winsound

    HAS_WINSOUND = True
except ImportError:
    winsound = None
    HAS_WINSOUND = False

logger = get_logger()

# 找不到自定义 wav 时的系统音效别名。
# 用 SND_ALIAS 播放，从注册表 HKCU\AppEvents\Schemes 查实际 wav，
# 因此不需要项目自带任何音频资源。
_SYSTEM_FALLBACK_ALIAS = "SystemAsterisk"


class SoundManager(QObject):
    """Windows 原生音效播放：无额外线程，异步不卡 UI。非 Windows 静默。

    播放策略（按优先级）：
      1. 调用方显式注册的自定义 wav（当前未用到，保留扩展位）
      2. 系统音效别名 SystemAsterisk
    两者都通过 winsound 的 SND_ASYNC 异步播放，不阻塞 UI。
    """

    def __init__(self, parent, get_resource_path):
        super().__init__(parent)
        self._get_resource = get_resource_path
        self._sound_cache = {}
        self._custom_sound_path: str | None = None
        self._preload_defaults()

    def _preload_defaults(self):
        """预缓存可用的自定义 wav 路径；不存在的静默跳过（走系统 fallback）。"""
        if not HAS_WINSOUND:
            logger.info("非Windows平台，音效播放已禁用")
            return

        for name in ("assets/alert.wav",):
            abs_path = os.path.abspath(self._get_resource(name))
            # 不仅要求存在，还要求非空 —— 空 wav 会让 PlaySound 静默失败
            if os.path.exists(abs_path) and os.path.getsize(abs_path) > 0:
                self._sound_cache[name] = abs_path
                logger.debug(f"音效预加载成功：{name} -> {abs_path}")
            else:
                # 降为 debug：项目设计上不再要求携带 wav，
                # 走系统音效是正常路径，不是警告。
                logger.debug(f"无自定义音效 {name}，将使用系统音效")

    @staticmethod
    def validate_custom_sound(path: str) -> str:
        """校验并返回可播放的 WAV 绝对路径。"""
        if not isinstance(path, str) or not path.strip():
            raise ValueError("提醒音文件路径为空")
        absolute_path = os.path.abspath(os.path.expanduser(path.strip()))
        if os.path.splitext(absolute_path)[1].lower() != ".wav":
            raise ValueError("提醒音只支持 WAV 格式")
        if not os.path.isfile(absolute_path):
            raise ValueError("提醒音文件不存在")
        if os.path.getsize(absolute_path) <= 0:
            raise ValueError("提醒音文件为空")
        try:
            with wave.open(absolute_path, "rb") as wav_file:
                if wav_file.getnframes() <= 0:
                    raise ValueError("提醒音文件没有音频帧")
        except (wave.Error, EOFError) as error:
            raise ValueError("文件不是有效的 WAV 音频") from error
        return absolute_path

    def set_custom_sound(self, path: str | None) -> None:
        """设置自定义 WAV；传入 None 或空字符串时恢复内置音效。"""
        if path is None or (isinstance(path, str) and not path.strip()):
            self._custom_sound_path = None
            return
        self._custom_sound_path = self.validate_custom_sound(path)

    def play_preview(self, path: str | None = None) -> None:
        """试听指定 WAV；空路径试听内置默认音。"""
        if path is None or (isinstance(path, str) and not path.strip()):
            sound_path = self._sound_cache.get("assets/alert.wav")
            if sound_path:
                self._play_path(sound_path)
            else:
                self._play_system_fallback()
            return
        try:
            absolute_path = self.validate_custom_sound(path)
        except (OSError, ValueError) as error:
            logger.warning("无法试听提醒音 %r: %s", path, error)
            return
        self._play_path(absolute_path)

    def play(self, sound_name: str):
        """播放提醒音：用户自定义 WAV 优先，其次内置 WAV，再回退系统音效。"""
        if not HAS_WINSOUND:
            logger.debug(f"非Windows平台，忽略播放请求：{sound_name}")
            return

        if self._custom_sound_path:
            if os.path.isfile(self._custom_sound_path):
                self._play_path(self._custom_sound_path)
                return
            logger.warning("自定义提醒音文件已不存在，回退默认音效: %s", self._custom_sound_path)
            self._custom_sound_path = None

        sound_path = self._sound_cache.get(sound_name)
        if sound_path:
            self._play_path(sound_path)
            return
        self._play_system_fallback()

    def _play_path(self, sound_path: str) -> None:
        if not HAS_WINSOUND:
            logger.debug("非Windows平台，忽略自定义音效")
            return
        try:
            winsound.PlaySound(sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            logger.debug("播放自定义音效：%s", sound_path)
        except Exception:
            logger.exception("播放自定义音效失败: %s", sound_path)

    @staticmethod
    def _play_system_fallback() -> None:
        if not HAS_WINSOUND:
            return
        try:
            winsound.PlaySound(_SYSTEM_FALLBACK_ALIAS, winsound.SND_ALIAS | winsound.SND_ASYNC)
            logger.debug("播放系统音效：%s", _SYSTEM_FALLBACK_ALIAS)
        except Exception:
            logger.exception("播放系统音效失败: %s", _SYSTEM_FALLBACK_ALIAS)
