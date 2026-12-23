"""The Windows functions and structures PalmPad uses (winuser.h)."""

from __future__ import annotations

import ctypes
from ctypes import POINTER, Structure, Union, c_int, c_int32, c_size_t, c_uint16, c_uint32, c_uint64
from ctypes import c_void_p as handle

from ..base import NotReady

library = ctypes.WinDLL("user32", use_last_error=True)

# Mouse and keyboard ----------------------------------------------------------

MOUSE, KEYBOARD = 0, 1

MOVE, ABSOLUTE, WHOLE_DESKTOP = 0x0001, 0x8000, 0x4000
LEFT_DOWN, LEFT_UP = 0x0002, 0x0004
RIGHT_DOWN, RIGHT_UP = 0x0008, 0x0010
MIDDLE_DOWN, MIDDLE_UP = 0x0020, 0x0040
WHEEL, SIDE_WHEEL = 0x0800, 0x1000

KEY_EXTENDED, KEY_UP, KEY_UNICODE, KEY_SCAN_CODE = 0x1, 0x2, 0x4, 0x8


class POINT(Structure):
    _fields_ = [("x", c_int32), ("y", c_int32)]


class _MouseInput(Structure):
    _fields_ = [
        ("dx", c_int32), ("dy", c_int32), ("data", c_int32),
        ("flags", c_uint32), ("time", c_uint32), ("extra", c_size_t),
    ]  # fmt: skip


class _KeyInput(Structure):
    _fields_ = [
        ("virtual_key", c_uint16), ("scan", c_uint16),
        ("flags", c_uint32), ("time", c_uint32), ("extra", c_size_t),
    ]  # fmt: skip


class _AnyInput(Union):
    _fields_ = [("mouse", _MouseInput), ("key", _KeyInput)]


class INPUT(Structure):
    _fields_ = [("kind", c_uint32), ("any", _AnyInput)]


def mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    return INPUT(MOUSE, _AnyInput(mouse=_MouseInput(dx, dy, data, flags, 0, 0)))


def key(scan: int, flags: int) -> INPUT:
    return INPUT(KEYBOARD, _AnyInput(key=_KeyInput(0, scan, flags, 0, 0)))


def send(*inputs: INPUT) -> None:
    """Windows drops these silently while a window of an administrator is in front."""
    library.SendInput(len(inputs), (INPUT * len(inputs))(*inputs), ctypes.sizeof(INPUT))


library.SendInput.argtypes = [c_uint32, POINTER(INPUT), c_int]
library.GetCursorPos.argtypes = [POINTER(POINT)]

# Touchpad --------------------------------------------------------------------
# https://learn.microsoft.com/windows/win32/input-precisiontouchpad/precision-touchpad-guide

PT_TOUCHPAD = 5
NO_FEEDBACK = 3
PHYSICAL_SIZE = 1

IN_RANGE, IN_CONTACT, CONFIDENCE = 0x0002, 0x0004, 0x4000


class _Rect(Structure):
    _fields_ = [(side, c_int32) for side in ("left", "top", "right", "bottom")]


class _PointerInfo(Structure):
    _fields_ = [
        ("type", c_uint32), ("id", c_uint32), ("frame", c_uint32), ("flags", c_uint32),
        ("device", handle), ("window", handle),
        ("pixel", POINT), ("himetric", POINT), ("raw_pixel", POINT), ("raw_himetric", POINT),
        ("time_ms", c_uint32), ("history", c_uint32), ("data", c_int32), ("keys", c_uint32),
        ("counter", c_uint64), ("button_change", c_uint32),
    ]  # fmt: skip


class _TouchInfo(Structure):
    _fields_ = [
        ("pointer", _PointerInfo), ("flags", c_uint32), ("mask", c_uint32),
        ("contact", _Rect), ("raw_contact", _Rect),
        ("orientation", c_uint32), ("pressure", c_uint32),
    ]  # fmt: skip


class POINTER_TYPE_INFO(Structure):
    _fields_ = [("type", c_uint32), ("touch", _TouchInfo)]


class _DeviceParameters(Structure):
    _fields_ = [
        ("type", c_uint32), ("most_contacts", c_uint32), ("feedback", c_uint32),
        ("monitor", handle), ("width", c_uint32), ("height", c_uint32), ("options", c_uint32),
    ]  # fmt: skip


class SyntheticTouchpad:
    """A touchpad Windows treats like a built-in one. Needs Windows 11 (24H2 or so)."""

    def __init__(self, width: int, height: int, most_contacts: int) -> None:
        create = getattr(library, "CreateSyntheticPointerDevice2", None)
        if create is None:
            raise NotReady("this Windows does not accept touchpads from programs")
        create.argtypes, create.restype = [POINTER(_DeviceParameters)], handle
        self._inject = library.InjectSyntheticPointerInput
        self._inject.argtypes = [handle, POINTER(POINTER_TYPE_INFO), c_uint32]
        library.DestroySyntheticPointerDevice.argtypes = [handle]
        library.DestroySyntheticPointerDevice.restype = None
        self._device = create(
            _DeviceParameters(
                PT_TOUCHPAD, most_contacts, NO_FEEDBACK, None, width, height, PHYSICAL_SIZE
            )
        )
        if not self._device:
            raise NotReady(f"Windows refused a touchpad (error {ctypes.get_last_error()})")

    def inject(self, contacts: list[tuple[int, int, int, int]], time_ms: int) -> None:
        """All contacts as (id, x, y, flags), positions in 1/100 mm."""
        infos = (POINTER_TYPE_INFO * len(contacts))()
        for info, (contact_id, x, y, flags) in zip(infos, contacts):
            info.type = info.touch.pointer.type = PT_TOUCHPAD
            info.touch.pointer.id = contact_id
            info.touch.pointer.flags = flags
            info.touch.pointer.himetric = POINT(x, y)
            info.touch.pointer.time_ms = time_ms
        if not self._inject(self._device, infos, len(contacts)):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        if self._device:
            library.DestroySyntheticPointerDevice(self._device)
            self._device = None
