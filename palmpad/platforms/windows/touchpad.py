"""Hands the phone's fingers to Windows, which works out the gestures itself."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ...protocol import BUTTON_LEFT, BUTTON_RIGHT, UNITS_PER_MM, Contact, Frame
from ..base import NotReady

log = logging.getLogger("palmpad")

HIMETRIC = 100 / UNITS_PER_MM  # Windows measures in 1/100 mm
MOST_CONTACTS = 5
# Windows forgets a finger it hears nothing about, even if it only rests.
REPEAT_NS = 50_000_000
# The lock screen and permission prompts refuse input. Then try again this often.
RETRY_NS = 500_000_000

LIFTED, ON_PAD, TRUSTED = 0x0000, 0x0006, 0x4000  # see IN_RANGE and so on in user32.py


class Device(Protocol):
    def inject(self, contacts: list[tuple[int, int, int, int]], time_ms: int) -> None: ...
    def close(self) -> None: ...


@dataclass(slots=True)
class _Finger:
    slot: int
    x: int
    y: int


class SystemTouchpad:
    def __init__(
        self, open_device: Callable[[], Device], set_button: Callable[[int, bool], None]
    ) -> None:
        self._open_device = open_device
        self._device: Device | None = open_device()
        self._retry_ns = 0
        self._set_button = set_button  # for buttons the phone holds down
        self._buttons = 0
        self._fingers: dict[int, _Finger] = {}
        self._first_ns: int | None = None
        self._last_ns = 0
        self._time_ms = 0

    def apply(self, frame: Frame, time_ns: int) -> None:
        # Windows wants every finger in every frame, including the ones that lift.
        present = {c.id for c in frame.contacts}
        lifting = [self._fingers.pop(i) for i in list(self._fingers) if i not in present]
        contacts = [(f.slot, f.x, f.y, LIFTED | TRUSTED) for f in lifting]
        taken = {f.slot for f in [*lifting, *self._fingers.values()]}
        free = [slot for slot in range(MOST_CONTACTS) if slot not in taken]
        for contact in frame.contacts:
            if not contact.cancelled:
                self._place(contact, free)
        self._inject([*contacts, *self._resting()], time_ns)
        self._reject([c.id for c in frame.contacts if c.cancelled], time_ns)
        self._set_buttons(frame.buttons)

    def let_go(self, time_ns: int) -> None:
        self._reject(list(self._fingers), time_ns)
        self._set_buttons(0)

    def next_wake_ns(self) -> int | None:
        return self._last_ns + REPEAT_NS if self._fingers else None

    def wake(self, time_ns: int) -> None:
        if self._fingers and time_ns - self._last_ns >= REPEAT_NS:
            self._inject(self._resting(), time_ns)

    def close(self) -> None:
        self._set_buttons(0)
        if self._device:
            self._device.close()

    def _place(self, contact: Contact, free: list[int]) -> None:
        x, y = round(contact.x * HIMETRIC), round(contact.y * HIMETRIC)
        finger = self._fingers.get(contact.id)
        if finger:
            finger.x, finger.y = x, y
        elif free:
            self._fingers[contact.id] = _Finger(free.pop(0), x, y)

    def _resting(self) -> list[tuple[int, int, int, int]]:
        return [(f.slot, f.x, f.y, ON_PAD | TRUSTED) for f in self._fingers.values()]

    def _reject(self, ids: list[int], time_ns: int) -> None:
        """Without the "trusted" mark Windows takes a contact for a palm: no click."""
        rejected = [self._fingers.pop(i) for i in ids if i in self._fingers]
        if not rejected:
            return
        for flags in (ON_PAD, LIFTED):
            contacts = [(f.slot, f.x, f.y, flags) for f in rejected]
            self._inject([*contacts, *self._resting()], time_ns)
            if self._device is None:
                return  # a new one would not know these fingers

    def _inject(self, contacts: list[tuple[int, int, int, int]], time_ns: int) -> None:
        if not contacts:
            return
        # Windows insists that time moves on between frames.
        self._first_ns = self._first_ns or time_ns
        self._time_ms = max(self._time_ms + 1, (time_ns - self._first_ns) // 1_000_000)
        self._last_ns = max(self._last_ns, time_ns)
        if self._device is None and not self._reopen(time_ns):
            self._fingers.clear()  # they land again once there is a device
            return
        try:
            self._device.inject(contacts, self._time_ms)
        except OSError as error:
            # It lost track of the fingers. A new device starts with a clean slate.
            log.warning("Windows rejected a touch, restarting the touchpad: %s", error)
            self._device.close()
            self._device = None
            self._fingers.clear()

    def _reopen(self, time_ns: int) -> bool:
        if time_ns < self._retry_ns:
            return False
        self._retry_ns = time_ns + RETRY_NS
        try:
            self._device = self._open_device()
        except NotReady:
            return False
        return True

    def _set_buttons(self, buttons: int) -> None:
        for bit in (BUTTON_LEFT, BUTTON_RIGHT):
            if (buttons ^ self._buttons) & bit:
                self._set_button(bit, bool(buttons & bit))
        self._buttons = buttons & (BUTTON_LEFT | BUTTON_RIGHT)
