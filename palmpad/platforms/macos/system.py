"""macOS."""

from __future__ import annotations

import time

from ...gestures import GestureTouchpad
from ..base import Platform
from . import quartz
from .keyboard import MacKeyboard
from .pointer import MacPointer

PERMISSION = """
macOS needs your permission before PalmPad can move the pointer and type.

  1. Open System Settings, Privacy & Security, Accessibility.
  2. Switch on the app this window belongs to, such as Terminal.

PalmPad goes on by itself. If it doesn't, start it again."""


class MacOS(Platform):
    name = "macos"

    def prepare(self) -> None:
        if quartz.may_post_events():
            return
        quartz.ask_to_post_events()
        print(PERMISSION, flush=True)
        while not quartz.may_post_events():
            time.sleep(1)

    def open_touchpad(self, width: int, height: int) -> GestureTouchpad:
        return GestureTouchpad(MacPointer())

    def open_keyboard(self) -> MacKeyboard:
        return MacKeyboard()
