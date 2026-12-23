"""Turns touch frames into the events a real multitouch touchpad produces.

The event order follows the kernel's multi-touch protocol B:
https://docs.kernel.org/input/multi-touch-protocol.html
"""

from __future__ import annotations

from dataclasses import dataclass

from ...protocol import BUTTON_LEFT, BUTTON_RIGHT, Frame
from . import evdev as e

SLOTS = 5
TOOL_BY_COUNT = {
    1: e.BTN_TOOL_FINGER,
    2: e.BTN_TOOL_DOUBLETAP,
    3: e.BTN_TOOL_TRIPLETAP,
    4: e.BTN_TOOL_QUADTAP,
    5: e.BTN_TOOL_QUINTTAP,
}

# libinput treats a finger lifted within 180 ms as a tap. A cancelled contact
# (palm, OS gesture) is held still until it is older than that, so removing it
# never clicks anything.
TAP_SAFE_NS = 200_000_000


@dataclass(slots=True)
class _Slot:
    contact_id: int | None  # None once cancelled and only waiting to be released
    x: int
    y: int
    down_ns: int
    order: int
    release_ns: int | None = None


class LinuxTouchpad:
    """`pad` gets the fingers and `mouse` the buttons; uinput.py explains why."""

    def __init__(self, pad: e.Sink, mouse: e.Sink, max_x: int, max_y: int) -> None:
        self._pad = pad
        self._mouse = mouse
        self.max_x = max_x
        self.max_y = max_y
        self._slots: list[_Slot | None] = [None] * SLOTS
        self._tracking_id = 0
        self._order = 0
        self._tool: int | None = None
        self._buttons = 0
        self._last_ns = 0

    @property
    def active(self) -> bool:
        return self._buttons != 0 or any(self._slots)

    def apply(self, frame: Frame, time_ns: int) -> None:
        events: list[e.Event] = []
        incoming = {c.id: c for c in frame.contacts}
        free = [i for i, s in enumerate(self._slots) if s is None]

        for index, slot in enumerate(self._slots):
            if slot is None:
                continue
            if slot.contact_id is None:
                if slot.release_ns is not None and time_ns >= slot.release_ns:
                    self._lift(index, events)
                continue
            contact = incoming.pop(slot.contact_id, None)
            if contact is None:
                self._lift(index, events)
            elif contact.cancelled:
                self._cancel(index, time_ns, events)
            else:
                self._move(index, contact.x, contact.y, events)

        # New fingers only use slots that were already free, because reusing one
        # in the frame that empties it would hide the lift.
        for contact in incoming.values():
            if contact.cancelled or not free:
                continue
            self._place(free.pop(0), contact.id, contact.x, contact.y, time_ns, events)

        self._finish(events, frame.buttons, time_ns)

    def let_go(self, time_ns: int) -> None:
        events: list[e.Event] = []
        for index, slot in enumerate(self._slots):
            if slot is not None and slot.contact_id is not None:
                self._cancel(index, time_ns, events)
        self._finish(events, 0, time_ns)

    def next_wake_ns(self) -> int | None:
        pending = [s.release_ns for s in self._slots if s and s.release_ns is not None]
        return min(pending, default=None)

    def wake(self, time_ns: int) -> None:
        """Remove cancelled contacts that have waited long enough."""
        events: list[e.Event] = []
        for index, slot in enumerate(self._slots):
            if slot and slot.release_ns is not None and time_ns >= slot.release_ns:
                self._lift(index, events)
        self._finish(events, self._buttons, time_ns)

    def close(self) -> None:
        self._pad.close()
        self._mouse.close()

    def _place(self, index: int, cid: int, x: int, y: int, now: int, events: list[e.Event]) -> None:
        self._tracking_id = (self._tracking_id + 1) & 0xFFFF
        self._order += 1
        x, y = self._clamp(x, y)
        self._slots[index] = _Slot(cid, x, y, now, self._order)
        events += [
            (e.EV_ABS, e.ABS_MT_SLOT, index),
            (e.EV_ABS, e.ABS_MT_TRACKING_ID, self._tracking_id),
            (e.EV_ABS, e.ABS_MT_POSITION_X, x),
            (e.EV_ABS, e.ABS_MT_POSITION_Y, y),
        ]

    def _move(self, index: int, x: int, y: int, events: list[e.Event]) -> None:
        slot = self._slots[index]
        assert slot is not None
        x, y = self._clamp(x, y)
        if (x, y) == (slot.x, slot.y):
            return
        events.append((e.EV_ABS, e.ABS_MT_SLOT, index))
        if x != slot.x:
            events.append((e.EV_ABS, e.ABS_MT_POSITION_X, x))
        if y != slot.y:
            events.append((e.EV_ABS, e.ABS_MT_POSITION_Y, y))
        slot.x, slot.y = x, y

    def _cancel(self, index: int, now: int, events: list[e.Event]) -> None:
        slot = self._slots[index]
        assert slot is not None
        slot.contact_id = None
        slot.release_ns = slot.down_ns + TAP_SAFE_NS
        if now >= slot.release_ns:
            self._lift(index, events)

    def _lift(self, index: int, events: list[e.Event]) -> None:
        self._slots[index] = None
        events += [(e.EV_ABS, e.ABS_MT_SLOT, index), (e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)]

    def _finish(self, events: list[e.Event], buttons: int, time_ns: int) -> None:
        down = [s for s in self._slots if s is not None]

        tool = TOOL_BY_COUNT.get(len(down))
        if tool != self._tool:
            if self._tool is not None:
                events.append((e.EV_KEY, self._tool, 0))
            if (tool is None) != (self._tool is None):
                events.append((e.EV_KEY, e.BTN_TOUCH, 0 if tool is None else 1))
            if tool is not None:
                events.append((e.EV_KEY, tool, 1))
            self._tool = tool

        # A timed release may already have moved the clock past this frame.
        time_ns = self._last_ns = max(self._last_ns, time_ns)
        if events:
            if down:
                # Single-touch position for software that ignores multitouch.
                oldest = min(down, key=lambda s: s.order)
                events += [(e.EV_ABS, e.ABS_X, oldest.x), (e.EV_ABS, e.ABS_Y, oldest.y)]
            self._pad.emit([*events, e.END_OF_FRAME], time_ns)

        changed = buttons ^ self._buttons
        self._buttons = buttons & (BUTTON_LEFT | BUTTON_RIGHT)
        clicks = [
            (e.EV_KEY, code, 1 if buttons & bit else 0)
            for bit, code in ((BUTTON_LEFT, e.BTN_LEFT), (BUTTON_RIGHT, e.BTN_RIGHT))
            if changed & bit
        ]
        if clicks:
            self._mouse.emit([*clicks, e.END_OF_FRAME], time_ns)

    def _clamp(self, x: int, y: int) -> tuple[int, int]:
        return min(max(x, 0), self.max_x), min(max(y, 0), self.max_y)
