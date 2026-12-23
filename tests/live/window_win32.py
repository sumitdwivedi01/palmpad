"""Windows."""

import ctypes
import threading
import time
from ctypes import wintypes as w

from .window import Window

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_Procedure = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
user32.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.restype = w.HWND
user32.CreateWindowExW.argtypes = [
    w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4,
    w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID,
]  # fmt: skip
user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
user32.LoadCursorW.argtypes, user32.LoadCursorW.restype = [w.HINSTANCE, w.LPVOID], w.HANDLE
for name in ("SetForegroundWindow", "BringWindowToTop", "SetFocus"):
    getattr(user32, name).argtypes = [w.HWND]
user32.GetForegroundWindow.restype = w.HWND
user32.GetKeyState.restype = ctypes.c_short  # negative while the key is down
user32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]

BUTTONS = {
    0x201: ("press", "left"), 0x202: ("release", "left"),
    0x204: ("press", "right"), 0x205: ("release", "right"),
    0x207: ("press", "middle"), 0x208: ("release", "middle"),
}  # fmt: skip
MOVE, WHEEL, SIDE_WHEEL, CHAR, KEY_DOWN, ACTIVATE, CLOSE, DESTROY = (
    0x200, 0x20A, 0x20E, 0x102, 0x100, 0x006, 0x010, 0x002,
)  # fmt: skip
NOTCH_PIXELS, NOTCH = 100, 120
CONTROL, ALT, ESCAPE, KEY_UP = 0x11, 0x12, 0x1B, 0x2


class _Class(ctypes.Structure):
    _fields_ = [
        ("style", w.UINT), ("procedure", _Procedure), ("class_extra", ctypes.c_int),
        ("window_extra", ctypes.c_int), ("instance", w.HINSTANCE), ("icon", w.HANDLE),
        ("cursor", w.HANDLE), ("background", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR),
    ]  # fmt: skip


def signed(value):
    return ctypes.c_short(value & 0xFFFF).value


class Win32Window(Window):
    def run(self, script):
        self._high = 0
        self._procedure = _Procedure(self._handle)  # must outlive the window
        cursor = user32.LoadCursorW(None, 32512)
        definition = _Class(0, self._procedure, 0, 0, None, None, cursor, 6, None, "PalmPadCheck")
        user32.RegisterClassW(ctypes.byref(definition))
        size = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        topmost, popup_visible = 0x8, 0x90000000
        self._window = user32.CreateWindowExW(
            topmost, "PalmPadCheck", "PalmPad is testing. Please leave the laptop alone.",
            popup_visible, 0, 0, *size, None, None, None, None,
        )  # fmt: skip
        self._come_to_front()

        def work():
            try:
                script()
            finally:
                user32.PostMessageW(self._window, CLOSE, 0, 0)

        threading.Thread(target=work, daemon=True).start()
        message = w.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

    def _come_to_front(self):
        for _ in range(8):
            # Windows only lets a program do this right after input, so press Alt.
            user32.keybd_event(ALT, 0, 0, 0)
            user32.SetForegroundWindow(self._window)
            user32.keybd_event(ALT, 0, KEY_UP, 0)
            user32.BringWindowToTop(self._window)
            user32.SetFocus(self._window)
            time.sleep(0.5)
            front = user32.GetForegroundWindow()
            if front == self._window:
                return
            title = ctypes.create_unicode_buffer(200)
            user32.GetWindowTextW(front, title, 200)
            print(f"Another window is in front: {title.value!r}", flush=True)
            for flags in (0, KEY_UP):  # closes the start menu and search
                user32.keybd_event(ESCAPE, 0, flags, 0)
            time.sleep(0.5)

    def _handle(self, window, message, wide, long):
        if message == MOVE:
            self.log("move", x=signed(long), y=signed(long >> 16))
        elif message in BUTTONS:
            kind, button = BUTTONS[message]
            self.log(kind, button=button)
        elif message in (WHEEL, SIDE_WHEEL):
            amount = signed(wide >> 16) / NOTCH
            if message == SIDE_WHEEL:
                self.log("scroll", dx=-amount * NOTCH_PIXELS, dy=0)
            elif wide & 0x8:  # with Ctrl, or a pinch on a touchpad
                self.log("zoom", change=1.1**amount)
            else:
                self.log("scroll", dx=0, dy=amount * NOTCH_PIXELS)
            return 0
        elif message == CHAR:
            self._character(wide)
        elif message == KEY_DOWN and user32.GetKeyState(CONTROL) < 0 and 0x41 <= wide <= 0x5A:
            self.log("shortcut", key=chr(wide).lower())
        elif message == ACTIVATE:
            self.log("active", on=bool(wide & 0xFFFF))
        elif message == DESTROY:
            user32.PostQuitMessage(0)
        return user32.DefWindowProcW(window, message, wide, long)

    def _character(self, unit):
        if 0xD800 <= unit < 0xDC00:
            self._high = unit
        elif 0xDC00 <= unit < 0xE000:
            self.log(
                "text", characters=chr(0x10000 + ((self._high - 0xD800) << 10) + unit - 0xDC00)
            )
        elif unit >= 0x20 or unit == 0x0D:
            self.log("text", characters="\n" if unit == 0x0D else chr(unit))
