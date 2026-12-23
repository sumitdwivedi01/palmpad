"""The macOS functions PalmPad uses (CoreGraphics, and AppKit for media keys)."""

from __future__ import annotations

import ctypes
from ctypes import (
    POINTER,
    Structure,
    c_bool,
    c_char_p,
    c_double,
    c_int32,
    c_int64,
    c_long,
    c_short,
    c_uint16,
    c_uint32,
    c_uint64,
    c_ulong,
    c_void_p,
)

_FRAMEWORKS = "/System/Library/Frameworks"
_graphics = ctypes.CDLL(f"{_FRAMEWORKS}/ApplicationServices.framework/ApplicationServices")

HID_EVENT_TAP = 0  # events posted here take the same way as those from hardware
HID_SOURCE = 1


class Point(Structure):
    _fields_ = [("x", c_double), ("y", c_double)]


class Rect(Structure):
    _fields_ = [("x", c_double), ("y", c_double), ("width", c_double), ("height", c_double)]


def _function(name: str, result: object, *arguments: object):
    function = getattr(_graphics, name)
    function.restype, function.argtypes = result, arguments
    return function


may_post_events = _function("CGPreflightPostEventAccess", c_bool)
ask_to_post_events = _function("CGRequestPostEventAccess", c_bool)

_source_create = _function("CGEventSourceCreate", c_void_p, c_int32)
_create = _function("CGEventCreate", c_void_p, c_void_p)
_create_mouse = _function("CGEventCreateMouseEvent", c_void_p, c_void_p, c_uint32, Point, c_uint32)
_create_key = _function("CGEventCreateKeyboardEvent", c_void_p, c_void_p, c_uint16, c_bool)
_create_scroll = _function(
    "CGEventCreateScrollWheelEvent2",
    c_void_p, c_void_p, c_uint32, c_uint32, c_int32, c_int32, c_int32,
)  # fmt: skip
_post = _function("CGEventPost", None, c_uint32, c_void_p)
_release = _function("CFRelease", None, c_void_p)
_location = _function("CGEventGetLocation", Point, c_void_p)
_set_type = _function("CGEventSetType", None, c_void_p, c_uint32)
_set_flags = _function("CGEventSetFlags", None, c_void_p, c_uint64)
_set_text = _function("CGEventKeyboardSetUnicodeString", None, c_void_p, c_ulong, c_char_p)
_set_integer = _function("CGEventSetIntegerValueField", None, c_void_p, c_uint32, c_int64)
_set_double = _function("CGEventSetDoubleValueField", None, c_void_p, c_uint32, c_double)
_displays_at = _function(
    "CGGetDisplaysWithPoint", c_int32, Point, c_uint32, POINTER(c_uint32), POINTER(c_uint32)
)
_display_bounds = _function("CGDisplayBounds", Rect, c_uint32)
_main_display = _function("CGMainDisplayID", c_uint32)

_source = _source_create(HID_SOURCE)


class Event:
    """An input event that is posted once and then freed."""

    def __init__(self, pointer: int) -> None:
        self._pointer = pointer

    @classmethod
    def mouse(cls, kind: int, x: float, y: float, button: int) -> Event:
        return cls(_create_mouse(_source, kind, Point(x, y), button))

    @classmethod
    def scroll(cls, dx: int, dy: int) -> Event:
        pixels, axes = 0, 2
        return cls(_create_scroll(_source, pixels, axes, dy, dx, 0))

    @classmethod
    def key(cls, code: int, down: bool) -> Event:
        return cls(_create_key(_source, code, down))

    @classmethod
    def other(cls, kind: int) -> Event:
        event = cls(_create(_source))
        _set_type(event._pointer, kind)
        return event

    def set(self, fields: dict[int, int | float]) -> Event:
        for field, value in fields.items():
            store = _set_double if isinstance(value, float) else _set_integer
            store(self._pointer, field, value)
        return self

    def flags(self, flags: int) -> Event:
        _set_flags(self._pointer, flags)
        return self

    def text(self, text: str) -> Event:
        units = text.encode("utf-16-le")
        _set_text(self._pointer, len(units) // 2, units)
        return self

    def post(self) -> None:
        _post(HID_EVENT_TAP, self._pointer)
        _release(self._pointer)


def pointer_position() -> tuple[float, float]:
    event = _create(None)
    point = _location(event)
    _release(event)
    return point.x, point.y


def display_at(x: float, y: float) -> int | None:
    display, count = c_uint32(), c_uint32()
    _displays_at(Point(x, y), 1, ctypes.byref(display), ctypes.byref(count))
    return display.value if count.value else None


def display_bounds(display: int | None = None) -> Rect:
    return _display_bounds(display if display is not None else _main_display())


# Media keys only exist as AppKit events, which are made through Objective-C.

_SYSTEM_DEFINED, _MEDIA_KEYS = 14, 8


def post_media_key(number: int, down: bool) -> None:
    ctypes.CDLL(f"{_FRAMEWORKS}/AppKit.framework/AppKit")
    objc = ctypes.CDLL("/usr/lib/libobjc.dylib")
    objc.objc_getClass.restype = objc.sel_registerName.restype = c_void_p
    objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [c_char_p]

    def send(target: int, message: str, result: object = c_void_p, *arguments: tuple):
        kinds = [kind for kind, _ in arguments]
        call = ctypes.CFUNCTYPE(result, c_void_p, c_void_p, *kinds)(("objc_msgSend", objc))
        return call(target, objc.sel_registerName(message.encode()), *[a for _, a in arguments])

    state = 0xA if down else 0xB
    pool = send(send(objc.objc_getClass(b"NSAutoreleasePool"), "alloc"), "init")
    event = send(
        objc.objc_getClass(b"NSEvent"),
        "otherEventWithType:location:modifierFlags:timestamp:windowNumber:context:"
        "subtype:data1:data2:",
        c_void_p,
        (c_ulong, _SYSTEM_DEFINED),
        (Point, Point(0, 0)),
        (c_ulong, state << 8),
        (c_double, 0.0),
        (c_long, 0),
        (c_void_p, None),
        (c_short, _MEDIA_KEYS),
        (c_long, number << 16 | state << 8),
        (c_long, -1),
    )
    _post(HID_EVENT_TAP, send(event, "CGEvent"))
    send(pool, "drain", None)
