"""Windows 10 and 11."""

from __future__ import annotations

import ctypes
import logging
import sys

from ...gestures import Button, GestureTouchpad
from ...protocol import BUTTON_LEFT
from ..base import NotReady, Platform, Touchpad
from . import user32
from .keyboard import WindowsKeyboard
from .pointer import WindowsPointer
from .touchpad import HIMETRIC, MOST_CONTACTS, SystemTouchpad

log = logging.getLogger("palmpad")

_REAL_PIXELS = ctypes.c_void_p(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
_STDOUT, _COLOURS = -11, 0x0004


class Windows(Platform):
    name = "windows"
    hint = (
        "If Windows asks about the network, allow both private and public networks.\n"
        "A phone's hotspot counts as public."
    )

    def prepare(self) -> None:
        user32.library.SetProcessDpiAwarenessContext(_REAL_PIXELS)
        # Timers are 16 ms late otherwise.
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
        _prepare_console()

    def open_touchpad(self, width: int, height: int) -> Touchpad:
        def open_device() -> user32.SyntheticTouchpad:
            size = round(width * HIMETRIC), round(height * HIMETRIC)
            return user32.SyntheticTouchpad(*size, MOST_CONTACTS)

        pointer = WindowsPointer()
        try:
            return SystemTouchpad(
                open_device,
                lambda bit, down: pointer.button(
                    Button.LEFT if bit == BUTTON_LEFT else Button.RIGHT, down
                ),
            )
        except NotReady as reason:
            log.info("PalmPad recognises gestures itself, because %s", reason)
            return GestureTouchpad(pointer)

    def open_keyboard(self) -> WindowsKeyboard:
        return WindowsKeyboard()


def _prepare_console() -> None:
    """The QR code needs colours, which old console windows have switched off."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    console, mode = ctypes.c_void_p(kernel32.GetStdHandle(_STDOUT)), ctypes.c_uint32()
    if kernel32.GetConsoleMode(console, ctypes.byref(mode)):
        kernel32.SetConsoleMode(console, mode.value | _COLOURS)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
