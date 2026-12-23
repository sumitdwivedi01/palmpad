"""Reads the keyboard layout from an X11 desktop."""

from __future__ import annotations

import ctypes
import os
import subprocess

from .xkb import Keymap, load

_CORE_KEYBOARD = 0x100


def open_keymap() -> Keymap:
    display = os.environ.get("DISPLAY")
    if not display:
        raise FileNotFoundError("no X11 desktop")
    # xkbcomp is always there, because the X server itself needs it.
    command = ["xkbcomp", "-w", "0", display, "-"]
    try:
        keymap = subprocess.run(command, capture_output=True, timeout=3, check=True).stdout
    except subprocess.SubprocessError as error:
        raise OSError(str(error)) from error
    return Keymap.from_text(keymap, _active_group())


def _active_group() -> int:
    """Which of the user's layouts is in use."""
    pointer, text, number = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint
    x11 = load(
        "libX11.so.6",
        {
            "XOpenDisplay": (pointer, [text]),
            "XCloseDisplay": (ctypes.c_int, [pointer]),
            "XkbGetState": (ctypes.c_int, [pointer, number, pointer]),
        },
    )
    display = x11.XOpenDisplay(None)
    if not display:
        raise OSError("cannot connect to X11")
    state = ctypes.create_string_buffer(64)  # XkbStateRec; the group is its first byte
    x11.XkbGetState(display, _CORE_KEYBOARD, state)
    x11.XCloseDisplay(display)
    return state.raw[0]
