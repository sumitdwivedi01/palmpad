"""Linux: virtual devices in the kernel, so every desktop on Wayland and X11 works."""

from __future__ import annotations

from ..base import Platform
from . import uinput
from .keyboard import LinuxKeyboard
from .layout import read_layout
from .touchpad import LinuxTouchpad


class Linux(Platform):
    name = "linux"

    def prepare(self) -> None:
        uinput.check_access()

    def open_touchpad(self, width: int, height: int) -> LinuxTouchpad:
        pad = uinput.touchpad_device(width, height)
        return LinuxTouchpad(pad, uinput.mouse_device(), width, height)

    def open_keyboard(self) -> LinuxKeyboard:
        return LinuxKeyboard(uinput.keyboard_device(), read_layout())
