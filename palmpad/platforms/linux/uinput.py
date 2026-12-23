"""Creates virtual input devices through /dev/uinput.

These properties decide how libinput, which nearly every Linux desktop uses, treats
the touchpad:

* Bluetooth bus: libinput calls the touchpad "external". Built-in touchpads are
  switched off while you type and when the lid is closed, and have dead edges.
* No buttons at all: libinput then turns tap-to-click on by itself. With buttons it
  leaves that to each desktop, and many keep it off. Clicks that don't come from a
  tap go through a separate mouse.
* A true resolution in units/mm: tap, scroll and swipe thresholds are in
  millimetres, so the phone has to report its real size.

The keyboard needs a different product number. libinput pairs an external touchpad
with a keyboard that has the same numbers, and then ignores the touchpad while that
keyboard is typing.
"""

from __future__ import annotations

import fcntl
import os
import struct
from collections.abc import Iterable, Mapping

from ...protocol import UNITS_PER_MM
from ..base import NotReady
from . import evdev as e
from .keycodes import KEYCODES
from .touchpad import SLOTS

DEVICE_PATH = "/dev/uinput"

BUS_BLUETOOTH, BUS_VIRTUAL = 0x05, 0x06
VENDOR = 0  # "none"
TOUCHPAD_PRODUCT, KEYBOARD_PRODUCT, MOUSE_PRODUCT = 1, 2, 3
INPUT_PROP_POINTER = 0x00

_TOUCHPAD_KEYS = (
    e.BTN_TOUCH, e.BTN_TOOL_FINGER, e.BTN_TOOL_DOUBLETAP, e.BTN_TOOL_TRIPLETAP,
    e.BTN_TOOL_QUADTAP, e.BTN_TOOL_QUINTTAP,
)  # fmt: skip

_INPUT_EVENT = struct.Struct("@llHHi")
_SETUP = struct.Struct("@HHHH80sI")
_ABS_SETUP = struct.Struct("@H2xiiiiii")


def _ioc(direction: int, number: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (ord("U") << 8) | number


_WRITE, _READ = 1, 2
UI_DEV_CREATE = _ioc(0, 1, 0)
UI_DEV_DESTROY = _ioc(0, 2, 0)
UI_DEV_SETUP = _ioc(_WRITE, 3, _SETUP.size)
UI_ABS_SETUP = _ioc(_WRITE, 4, _ABS_SETUP.size)
UI_SET_EVBIT = _ioc(_WRITE, 100, 4)
UI_SET_KEYBIT = _ioc(_WRITE, 101, 4)
UI_SET_RELBIT = _ioc(_WRITE, 102, 4)
UI_SET_ABSBIT = _ioc(_WRITE, 103, 4)
UI_SET_PROPBIT = _ioc(_WRITE, 110, 4)
UI_GET_SYSNAME = _ioc(_READ, 44, 64)


def check_access() -> None:
    if not os.path.exists(DEVICE_PATH):
        raise NotReady(f"{DEVICE_PATH} does not exist. Try: sudo modprobe uinput")
    if not os.access(DEVICE_PATH, os.W_OK):
        raise NotReady(
            f"No permission to use {DEVICE_PATH}. See https://github.com/sumitdwivedi01/palmpad#permission"
        )


class Device:
    """A virtual input device that exists until close()."""

    def __init__(
        self,
        name: str,
        product: int,
        *,
        bus: int = BUS_BLUETOOTH,
        keys: Iterable[int] = (),
        movements: Iterable[int] = (),
        positions: Mapping[int, tuple[int, int]] | None = None,  # code -> (maximum, resolution)
        properties: Iterable[int] = (),
    ) -> None:
        check_access()
        self._fd = fd = os.open(DEVICE_PATH, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            self._declare(e.EV_KEY, UI_SET_KEYBIT, keys)
            self._declare(e.EV_REL, UI_SET_RELBIT, movements)
            self._declare(e.EV_ABS, UI_SET_ABSBIT, positions or {})
            for code, (maximum, resolution) in (positions or {}).items():
                # code, value, min, max, fuzz, flat, resolution
                axis = _ABS_SETUP.pack(code, 0, 0, maximum, 0, 0, resolution)
                fcntl.ioctl(fd, UI_ABS_SETUP, axis)
            for prop in properties:
                fcntl.ioctl(fd, UI_SET_PROPBIT, prop)
            setup = _SETUP.pack(bus, VENDOR, product, 1, f"PalmPad {name}".encode(), 0)
            fcntl.ioctl(fd, UI_DEV_SETUP, setup)
            fcntl.ioctl(fd, UI_DEV_CREATE)
        except BaseException:
            os.close(fd)
            raise

    def _declare(self, kind: int, request: int, codes: Iterable[int]) -> None:
        for code in codes:
            fcntl.ioctl(self._fd, UI_SET_EVBIT, kind)
            fcntl.ioctl(self._fd, request, code)

    @property
    def sysname(self) -> str:
        raw = fcntl.ioctl(self._fd, UI_GET_SYSNAME, bytes(64))
        return raw.split(b"\0", 1)[0].decode()

    def emit(self, events: list[e.Event], time_ns: int) -> None:
        seconds, rest = divmod(time_ns, 1_000_000_000)
        micros = rest // 1000
        os.write(self._fd, b"".join(_INPUT_EVENT.pack(seconds, micros, *event) for event in events))

    def close(self) -> None:
        if self._fd >= 0:
            try:
                fcntl.ioctl(self._fd, UI_DEV_DESTROY)
            finally:
                os.close(self._fd)
                self._fd = -1


def touchpad_device(max_x: int, max_y: int) -> Device:
    return Device(
        "Virtual Touchpad",
        TOUCHPAD_PRODUCT,
        keys=_TOUCHPAD_KEYS,
        positions={
            e.ABS_X: (max_x, UNITS_PER_MM),
            e.ABS_Y: (max_y, UNITS_PER_MM),
            e.ABS_MT_SLOT: (SLOTS - 1, 0),
            e.ABS_MT_TRACKING_ID: (0xFFFF, 0),
            e.ABS_MT_POSITION_X: (max_x, UNITS_PER_MM),
            e.ABS_MT_POSITION_Y: (max_y, UNITS_PER_MM),
        },
        properties=[INPUT_PROP_POINTER],
    )


def mouse_device() -> Device:
    # Some people have their touchpad switched off while a mouse is plugged in. That
    # only looks at USB and Bluetooth mice, so this one says it is neither.
    return Device(
        "Virtual Buttons",
        MOUSE_PRODUCT,
        bus=BUS_VIRTUAL,
        keys=(e.BTN_LEFT, e.BTN_RIGHT),
        movements=(e.REL_X, e.REL_Y),  # without movement it would not count as a mouse
    )


def keyboard_device() -> Device:
    return Device("Virtual Keyboard", KEYBOARD_PRODUCT, keys=KEYCODES.values())
