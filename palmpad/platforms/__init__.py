"""Picks the code for the operating system PalmPad is running on."""

from __future__ import annotations

import sys

from .base import KeyboardDevice, NotReady, Platform, Touchpad

__all__ = ["KeyboardDevice", "NotReady", "Platform", "Touchpad", "current"]


def current() -> Platform:
    # Imported here because each one only loads on its own system.
    if sys.platform == "linux":
        from .linux.system import Linux

        return Linux()
    if sys.platform == "win32":
        from .windows.system import Windows

        return Windows()
    if sys.platform == "darwin":
        from .macos.system import MacOS

        return MacOS()
    raise NotReady(f"PalmPad works on Linux, Windows and macOS, not on {sys.platform}.")
