"""Carries out PalmPad's own gestures with mouse input and keyboard shortcuts.

For Windows versions that don't accept touchpads from programs.
"""

from __future__ import annotations

import ctypes
import math
from ctypes import wintypes

from ...gestures import Button, Direction, Phase
from ...gestures.cursor import Cursor, Point, Remainder
from . import user32
from .keyboard import press, shortcut

_BUTTONS = {
    Button.LEFT: (user32.LEFT_DOWN, user32.LEFT_UP),
    Button.RIGHT: (user32.RIGHT_DOWN, user32.RIGHT_UP),
    Button.MIDDLE: (user32.MIDDLE_DOWN, user32.MIDDLE_UP),
}
# What Windows touchpads do by default. With four fingers, sideways changes desktops.
_SWIPES = {
    Direction.UP: ("MetaLeft", "Tab"),  # all windows
    Direction.DOWN: ("MetaLeft", "KeyD"),  # the desktop
    Direction.LEFT: ("AltLeft", "Tab"),
    Direction.RIGHT: ("AltLeft", "Tab"),
}
_FOUR_FINGER_SWIPES = _SWIPES | {
    Direction.LEFT: ("ControlLeft", "MetaLeft", "ArrowRight"),
    Direction.RIGHT: ("ControlLeft", "MetaLeft", "ArrowLeft"),
}

NOTCH = 120  # one click of a mouse wheel
NOTCH_PIXELS = 100  # how far browsers scroll for it
NOTCH_ZOOM = math.log(1.1)  # and how much they zoom with Ctrl

_SCREEN_LEFT, _SCREEN_TOP, _SCREEN_WIDTH, _SCREEN_HEIGHT = 76, 77, 78, 79
_NEAREST = 2


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("whole", wintypes.RECT),
        ("work", wintypes.RECT), ("flags", wintypes.DWORD),
    ]  # fmt: skip


user32.library.MonitorFromPoint.argtypes = [user32.POINT, wintypes.DWORD]
user32.library.MonitorFromPoint.restype = wintypes.HMONITOR
user32.library.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]


class WindowsPointer:
    def __init__(self) -> None:
        self._cursor = Cursor(_read_position, _on_a_screen)
        self._scale = user32.library.GetDpiForSystem() / 96
        self._wheels = {user32.WHEEL: Remainder(), user32.SIDE_WHEEL: Remainder()}

    def move(self, dx: float, dy: float) -> None:
        # Absolute positions, because Windows accelerates relative movement once more.
        x, y = self._cursor.move(dx * self._scale, dy * self._scale)
        metric = user32.library.GetSystemMetrics
        user32.send(
            user32.mouse(
                user32.MOVE | user32.ABSOLUTE | user32.WHOLE_DESKTOP,
                _share(x - metric(_SCREEN_LEFT), metric(_SCREEN_WIDTH)),
                _share(y - metric(_SCREEN_TOP), metric(_SCREEN_HEIGHT)),
            )
        )

    def button(self, button: Button, down: bool, clicks: int = 1) -> None:
        # Windows counts double clicks itself.
        user32.send(user32.mouse(_BUTTONS[button][0 if down else 1]))

    def scroll(self, dx: float, dy: float, phase: Phase) -> None:
        self._turn(user32.WHEEL, dy * NOTCH / NOTCH_PIXELS)
        self._turn(user32.SIDE_WHEEL, -dx * NOTCH / NOTCH_PIXELS)

    def zoom(self, change: float, phase: Phase) -> None:
        if phase is Phase.BEGIN:
            press([("ControlLeft", True)])
        self._turn(user32.WHEEL, math.log(1 + change) / NOTCH_ZOOM * NOTCH)
        if phase is Phase.END:
            press([("ControlLeft", False)])

    def swipe(self, fingers: int, direction: Direction) -> None:
        shortcut(*(_SWIPES if fingers == 3 else _FOUR_FINGER_SWIPES)[direction])

    def close(self) -> None:
        pass

    def _turn(self, wheel: int, amount: float) -> None:
        whole = self._wheels[wheel].take(amount)
        if whole:
            user32.send(user32.mouse(wheel, data=whole))


def _share(pixel: float, size: int) -> int:
    """Windows wants positions as 65536ths of the desktop. Aim for a pixel's middle."""
    return (2 * int(pixel) + 1) * 65536 // (2 * size)


def _read_position() -> Point:
    point = user32.POINT()
    user32.library.GetCursorPos(ctypes.byref(point))
    return float(point.x), float(point.y)


def _on_a_screen(point: Point) -> Point:
    x, y = point
    where = user32.POINT(math.floor(x), math.floor(y))
    info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
    monitor = user32.library.MonitorFromPoint(where, _NEAREST)
    if not user32.library.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return point
    screen = info.whole
    return (
        min(max(x, screen.left), screen.right - 1),
        min(max(y, screen.top), screen.bottom - 1),
    )
