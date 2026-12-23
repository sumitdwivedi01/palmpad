"""Numbers and shapes of Linux input events (linux/input-event-codes.h)."""

from __future__ import annotations

from typing import Protocol

EV_SYN, EV_KEY, EV_REL, EV_ABS = 0x00, 0x01, 0x02, 0x03
SYN_REPORT = 0
REL_X, REL_Y = 0x00, 0x01
BTN_LEFT, BTN_RIGHT = 0x110, 0x111
BTN_TOOL_FINGER, BTN_TOUCH = 0x145, 0x14A
BTN_TOOL_DOUBLETAP, BTN_TOOL_TRIPLETAP = 0x14D, 0x14E
BTN_TOOL_QUADTAP, BTN_TOOL_QUINTTAP = 0x14F, 0x148
ABS_X, ABS_Y = 0x00, 0x01
ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y = 0x2F, 0x35, 0x36
ABS_MT_TRACKING_ID = 0x39

Event = tuple[int, int, int]  # (type, code, value)
END_OF_FRAME: Event = (EV_SYN, SYN_REPORT, 0)


class Sink(Protocol):
    """Somewhere to write events. In real use a device from uinput.py."""

    def emit(self, events: list[Event], time_ns: int) -> None: ...
    def close(self) -> None: ...
