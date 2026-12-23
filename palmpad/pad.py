"""Feeds the phone's touch frames to the laptop's touchpad at the right times."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from .clock import ClockMapper, now_ns
from .platforms import Touchpad
from .protocol import UNITS_PER_MM, decode_frame, is_newer

OpenTouchpad = Callable[[int, int], Touchpad]


class Pad:
    def __init__(self, open_touchpad: OpenTouchpad) -> None:
        self._open_touchpad = open_touchpad
        self._touchpad: Touchpad | None = None
        self._size: tuple[int, int] | None = None
        self._clock = ClockMapper()
        self._sequence: int | None = None
        self._timer: asyncio.TimerHandle | None = None

    def open(self, width_mm: float, height_mm: float) -> None:
        size = round(width_mm * UNITS_PER_MM), round(height_mm * UNITS_PER_MM)
        if self._touchpad and self._size == size:
            return
        self.close()
        self._touchpad = self._open_touchpad(*size)
        self._size = size

    def new_phone(self) -> None:
        self._clock.reset()
        self._sequence = None

    def frame(self, data: bytes) -> None:
        frame = decode_frame(data)
        if self._touchpad is None or not is_newer(frame.sequence, self._sequence):
            return
        self._sequence = frame.sequence
        self._touchpad.apply(frame, self._clock.map(frame.time, now_ns()))
        self._schedule()

    def let_go(self) -> None:
        if self._touchpad:
            self._touchpad.let_go(now_ns())
            self._schedule()

    def close(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self._touchpad:
            self._touchpad.close()
            self._touchpad = None

    def _schedule(self) -> None:
        assert self._touchpad is not None
        if self._timer:
            self._timer.cancel()
            self._timer = None
        due = self._touchpad.next_wake_ns()
        if due is not None:
            delay = max(0.0, (due - now_ns()) / 1e9)
            self._timer = asyncio.get_running_loop().call_later(delay, self._wake)

    def _wake(self) -> None:
        self._timer = None
        if self._touchpad:
            self._touchpad.wake(now_ns())
            self._schedule()
