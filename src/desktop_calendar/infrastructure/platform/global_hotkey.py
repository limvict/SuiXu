# coding: utf-8
"""Windows 系统级快捷键注册。"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PyQt6.QtCore import QAbstractNativeEventFilter


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt_x", wintypes.LONG),
        ("pt_y", wintypes.LONG),
    ]


class GlobalHotkey(QAbstractNativeEventFilter):
    """注册 Ctrl+Alt+Space，并将 WM_HOTKEY 转发给应用回调。"""

    HOTKEY_ID = 0xDCA1
    WM_HOTKEY = 0x0312
    MOD_CONTROL = 0x0002
    MOD_ALT = 0x0001
    VK_SPACE = 0x20

    def __init__(self, callback):
        super().__init__()
        self._callback = callback
        self._registered = False
        self._application = None

    def register(self, application) -> bool:
        if sys.platform != "win32":
            return False
        if self._registered:
            return True
        self._application = application
        if not ctypes.windll.user32.RegisterHotKey(
            None,
            self.HOTKEY_ID,
            self.MOD_CONTROL | self.MOD_ALT,
            self.VK_SPACE,
        ):
            return False
        application.installNativeEventFilter(self)
        self._registered = True
        return True

    def nativeEventFilter(self, _event_type, message):
        try:
            msg = ctypes.cast(int(message), ctypes.POINTER(_MSG)).contents
        except (TypeError, ValueError, ctypes.ArgumentError):
            return False, 0
        if msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
            self._callback()
            return True, 0
        return False, 0

    def unregister(self) -> None:
        if not self._registered:
            return
        self._application.removeNativeEventFilter(self)
        ctypes.windll.user32.UnregisterHotKey(None, self.HOTKEY_ID)
        self._registered = False
