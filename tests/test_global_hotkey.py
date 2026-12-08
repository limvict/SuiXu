from ctypes import c_void_p, cast, pointer
from types import SimpleNamespace

from desktop_calendar.infrastructure.platform import global_hotkey


def test_register_dispatches_and_unregisters_system_hotkey(monkeypatch):
    calls = []

    class User32:
        @staticmethod
        def RegisterHotKey(*args):
            calls.append(("register", args))
            return 1

        @staticmethod
        def UnregisterHotKey(*args):
            calls.append(("unregister", args))
            return 1

    class Application:
        def installNativeEventFilter(self, event_filter):
            calls.append(("install", event_filter))

        def removeNativeEventFilter(self, event_filter):
            calls.append(("remove", event_filter))

    monkeypatch.setattr(global_hotkey.sys, "platform", "win32")
    monkeypatch.setattr(
        global_hotkey.ctypes, "windll", SimpleNamespace(user32=User32), raising=False
    )
    triggered = []
    application = Application()
    hotkey = global_hotkey.GlobalHotkey(lambda: triggered.append(True))
    assert hotkey.register(application)

    message = global_hotkey._MSG()
    message.message = global_hotkey.GlobalHotkey.WM_HOTKEY
    message.wParam = global_hotkey.GlobalHotkey.HOTKEY_ID
    pointer_value = cast(pointer(message), c_void_p).value
    assert hotkey.nativeEventFilter(b"windows_generic_MSG", pointer_value) == (True, 0)
    assert triggered == [True]

    hotkey.unregister()
    assert [call[0] for call in calls] == ["register", "install", "remove", "unregister"]
