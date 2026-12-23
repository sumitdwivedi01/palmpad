"""Reads the keyboard layout from an X11 desktop."""

from __future__ import annotations

import ctypes
import os
from ctypes import c_char_p, c_int, c_int32, c_uint16, c_uint32, c_void_p

from .xkb import Context, Keymap, load

_STATE_LAYOUT_EFFECTIVE = 1 << 7


def open_keymap() -> Keymap:
    if not os.environ.get("DISPLAY"):
        raise FileNotFoundError("no X11 desktop")
    xcb = load(
        "libxcb.so.1",
        {
            "xcb_connect": (c_void_p, [c_char_p, c_void_p]),
            "xcb_connection_has_error": (c_int, [c_void_p]),
            "xcb_disconnect": (None, [c_void_p]),
        },
    )
    context = Context()
    x11 = load(
        "libxkbcommon-x11.so.0",
        {
            "xkb_x11_setup_xkb_extension": (
                c_int, [c_void_p, c_uint16, c_uint16, c_int, *[c_void_p] * 4],
            ),
            "xkb_x11_get_core_keyboard_device_id": (c_int32, [c_void_p]),
            "xkb_x11_keymap_new_from_device": (c_void_p, [c_void_p, c_void_p, c_int32, c_int]),
            "xkb_x11_state_new_from_device": (c_void_p, [c_void_p, c_void_p, c_int32]),
        },
    )  # fmt: skip
    connection = xcb.xcb_connect(None, None)
    try:
        if xcb.xcb_connection_has_error(connection):
            raise OSError("cannot connect to X11")
        x11.xkb_x11_setup_xkb_extension(connection, 1, 0, 0, None, None, None, None)
        device = x11.xkb_x11_get_core_keyboard_device_id(connection)
        pointer = x11.xkb_x11_keymap_new_from_device(context.pointer, connection, device, 0)
        group = _active_group(context.library, x11, connection, pointer, device) if pointer else 0
        return Keymap(context, pointer, group)
    finally:
        xcb.xcb_disconnect(connection)


def _active_group(
    xkb: ctypes.CDLL, x11: ctypes.CDLL, connection: int, keymap: int, device: int
) -> int:
    xkb.xkb_state_serialize_layout.argtypes = [c_void_p, c_int]
    xkb.xkb_state_serialize_layout.restype = c_uint32
    xkb.xkb_state_unref.argtypes = [c_void_p]
    state = x11.xkb_x11_state_new_from_device(keymap, connection, device)
    if not state:
        return 0
    try:
        return xkb.xkb_state_serialize_layout(state, _STATE_LAYOUT_EFFECTIVE)
    finally:
        xkb.xkb_state_unref(state)
