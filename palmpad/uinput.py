"""Linux backend: create a virtual touchpad and keyboard through /dev/uinput.

Three properties decide how libinput treats the touchpad:

* Bluetooth bus: libinput calls the touchpad "external". Built-in touchpads are
  switched off while you type and when the lid is closed, and have dead edges.
* Separate left/right buttons, no BUTTONPAD property: on a "clickpad" the bottom
  strip is reserved for clicking and does not move the pointer.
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

from . import touchpad as t
from .keyboard import KEYS
from .protocol import UNITS_PER_MM

DEVICE_PATH = "/dev/uinput"

BUS_BLUETOOTH = 0x05
VENDOR = 0  # "none"
TOUCHPAD_PRODUCT, KEYBOARD_PRODUCT = 1, 2
INPUT_PROP_POINTER = 0x00

_TOUCHPAD_KEYS = (
    t.BTN_LEFT, t.BTN_RIGHT, t.BTN_TOUCH, t.BTN_TOOL_FINGER, t.BTN_TOOL_DOUBLETAP,
    t.BTN_TOOL_TRIPLETAP, t.BTN_TOOL_QUADTAP, t.BTN_TOOL_QUINTTAP,
)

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
UI_SET_ABSBIT = _ioc(_WRITE, 103, 4)
UI_SET_PROPBIT = _ioc(_WRITE, 110, 4)
UI_GET_SYSNAME = _ioc(_READ, 44, 64)


class UinputUnavailable(RuntimeError):
    pass


def check_access() -> None:
    if not os.path.exists(DEVICE_PATH):
        raise UinputUnavailable(f"{DEVICE_PATH} does not exist. Try: sudo modprobe uinput")
    if not os.access(DEVICE_PATH, os.W_OK):
        raise UinputUnavailable(
            f"No permission to use {DEVICE_PATH}. See 'Permission' in the README."
        )


class _Device:
    """A virtual input device that exists until close()."""

    def __init__(
        self,
        name: str,
        product: int,
        keys: Iterable[int],
        axes: Mapping[int, tuple[int, int]] | None = None,  # code -> (maximum, resolution)
        properties: Iterable[int] = (),
    ) -> None:
        check_access()
        self._fd = os.open(DEVICE_PATH, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            self._create(name, product, keys, axes or {}, properties)
        except BaseException:
            os.close(self._fd)
            raise

    def _create(
        self,
        name: str,
        product: int,
        keys: Iterable[int],
        axes: Mapping[int, tuple[int, int]],
        properties: Iterable[int],
    ) -> None:
        fd = self._fd
        fcntl.ioctl(fd, UI_SET_EVBIT, t.EV_KEY)
        for key in keys:
            fcntl.ioctl(fd, UI_SET_KEYBIT, key)
        for prop in properties:
            fcntl.ioctl(fd, UI_SET_PROPBIT, prop)
        if axes:
            fcntl.ioctl(fd, UI_SET_EVBIT, t.EV_ABS)
        for code, (maximum, resolution) in axes.items():
            fcntl.ioctl(fd, UI_SET_ABSBIT, code)
            # code, value, min, max, fuzz, flat, resolution
            fcntl.ioctl(fd, UI_ABS_SETUP, _ABS_SETUP.pack(code, 0, 0, maximum, 0, 0, resolution))
        setup = _SETUP.pack(BUS_BLUETOOTH, VENDOR, product, 1, name.encode(), 0)
        fcntl.ioctl(fd, UI_DEV_SETUP, setup)
        fcntl.ioctl(fd, UI_DEV_CREATE)

    @property
    def sysname(self) -> str:
        raw = fcntl.ioctl(self._fd, UI_GET_SYSNAME, bytes(64))
        return raw.split(b"\0", 1)[0].decode()

    def emit(self, events: list[t.Event], time_ns: int) -> None:
        seconds, rest = divmod(time_ns, 1_000_000_000)
        micros = rest // 1000
        os.write(self._fd, b"".join(_INPUT_EVENT.pack(seconds, micros, *e) for e in events))

    def close(self) -> None:
        if self._fd >= 0:
            try:
                fcntl.ioctl(self._fd, UI_DEV_DESTROY)
            finally:
                os.close(self._fd)
                self._fd = -1


class TouchpadDevice(_Device):
    def __init__(self, max_x: int, max_y: int) -> None:
        super().__init__(
            "PalmPad Virtual Touchpad",
            TOUCHPAD_PRODUCT,
            _TOUCHPAD_KEYS,
            {
                t.ABS_X: (max_x, UNITS_PER_MM),
                t.ABS_Y: (max_y, UNITS_PER_MM),
                t.ABS_MT_SLOT: (t.SLOTS - 1, 0),
                t.ABS_MT_TRACKING_ID: (0xFFFF, 0),
                t.ABS_MT_POSITION_X: (max_x, UNITS_PER_MM),
                t.ABS_MT_POSITION_Y: (max_y, UNITS_PER_MM),
            },
            [INPUT_PROP_POINTER],
        )


class KeyboardDevice(_Device):
    def __init__(self) -> None:
        super().__init__("PalmPad Virtual Keyboard", KEYBOARD_PRODUCT, KEYS.values())
