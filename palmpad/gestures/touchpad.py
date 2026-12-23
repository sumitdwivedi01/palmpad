"""Decides which gesture the fingers are making and carries it out."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum, auto

from ..protocol import UNITS_PER_MM, Frame
from .clicks import TAP_MOVE_MM, TAP_NS, Clicker
from .motion import (
    GLIDE_MIN_START,
    PIXELS_PER_MM,
    SCROLL_PIXELS_PER_MM,
    Glide,
    SpeedMeter,
    pointer_gain,
)
from .pointer import Direction, Phase, Pointer

DECIDE_MM = 1.0  # how far two fingers move before it is clear what they do
SWIPE_MM = 9.0
RAIL_RATIO = 2.0  # scrolling this much straighter than diagonal stays on its axis,
RAIL_LEAVE_MM = 5.0  # until the fingers have gone this far to the side
# Fingers never lift at exactly the same time. What the last one does right after a
# gesture is not meant to move the pointer.
SETTLE_NS = 120_000_000


class Mode(Enum):
    NONE = auto()  # no fingers
    WAITING = auto()  # too early to tell
    POINT = auto()
    SCROLL = auto()
    ZOOM = auto()
    DONE = auto()  # nothing more happens until the fingers change


@dataclass(slots=True)
class _Finger:
    x: float  # mm
    y: float
    start_x: float
    start_y: float

    @property
    def travel(self) -> float:
        return math.hypot(self.x - self.start_x, self.y - self.start_y)


class GestureTouchpad:
    def __init__(self, pointer: Pointer) -> None:
        self._pointer = pointer
        self._clicker = Clicker(pointer)
        self._fingers: dict[int, _Finger] = {}
        self._mode = Mode.NONE
        self._meter = SpeedMeter()
        self._glide: Glide | None = None
        self._rail: str | None = None
        self._since_ns = 0  # when the current set of fingers formed
        self._settle_ns = 0
        self._touch_ns = 0  # when the first finger landed
        self._most = 0  # fingers since then
        self._tap_possible = False

    def apply(self, frame: Frame, time_ns: int) -> None:
        now = {c.id: c for c in frame.contacts}
        if any(c.cancelled for c in frame.contacts):
            self._tap_possible = False
            now = {i: c for i, c in now.items() if not c.cancelled}

        lost = [i for i in self._fingers if i not in now]
        for i in lost:
            del self._fingers[i]
        before = self._shape()
        for i, finger in self._fingers.items():
            finger.x, finger.y = now[i].x / UNITS_PER_MM, now[i].y / UNITS_PER_MM
        added = [i for i in now if i not in self._fingers]
        if self._fingers and not lost and not added:
            self._move(before, time_ns)
        for i in added:
            x, y = now[i].x / UNITS_PER_MM, now[i].y / UNITS_PER_MM
            self._fingers[i] = _Finger(x, y, x, y)

        if lost or added:
            self._regroup(bool(added), time_ns)
        self._clicker.buttons(frame.buttons)

    def let_go(self, time_ns: int) -> None:
        self._end_gesture(time_ns, glide=False)
        self._stop_glide()
        self._fingers.clear()
        self._mode = Mode.NONE
        self._clicker.let_go()

    def next_wake_ns(self) -> int | None:
        due = [self._clicker.release_ns, self._glide.next_ns if self._glide else None]
        return min((ns for ns in due if ns is not None), default=None)

    def wake(self, time_ns: int) -> None:
        self._clicker.wake(time_ns)
        if self._glide and time_ns >= self._glide.next_ns:
            moved = self._glide.advance(time_ns)
            if moved:
                self._pointer.scroll(*moved, Phase.GLIDE)
            else:
                self._stop_glide()

    def close(self) -> None:
        self._clicker.let_go()
        self._stop_glide()
        self._pointer.close()

    def _regroup(self, added: bool, time_ns: int) -> None:
        """The number of fingers changed."""
        had_gesture = self._mode in (Mode.SCROLL, Mode.ZOOM, Mode.DONE)
        self._end_gesture(time_ns, glide=not added)
        count = len(self._fingers)

        if added:
            if self._mode is Mode.NONE:
                # A touch that stops a glide only does that; it doesn't click too.
                self._tap_possible = self._glide is None
                self._touch_ns, self._most = time_ns, 0
            self._stop_glide()
            self._most = max(self._most, count)
            self._clicker.touched(count)
        elif count == 0:
            if self._tap_possible and time_ns - self._touch_ns <= TAP_NS + 40_000_000 * (
                self._most - 1  # several fingers take a little longer
            ):
                self._clicker.tapped(self._most, time_ns)
            else:
                self._clicker.lifted()
        elif had_gesture:
            self._settle_ns = time_ns + SETTLE_NS

        self._mode = Mode.WAITING if count else Mode.NONE
        self._since_ns = time_ns
        self._meter = SpeedMeter()
        self._rail = None
        for finger in self._fingers.values():
            finger.start_x, finger.start_y = finger.x, finger.y

    def _move(self, before: tuple[float, float, float], time_ns: int) -> None:
        after = self._shape()
        dx, dy = after[0] - before[0], after[1] - before[1]
        self._meter.add(dx, dy, time_ns)
        if any(f.travel > TAP_MOVE_MM for f in self._fingers.values()):
            self._tap_possible = False

        if self._mode is Mode.WAITING and time_ns >= self._settle_ns:
            self._decide(time_ns)
            if self._mode is Mode.WAITING:
                return
        if self._mode is Mode.POINT:
            gain = pointer_gain(self._meter.speed(time_ns)) * PIXELS_PER_MM
            if dx or dy:
                self._clicker.moved()
                self._pointer.move(dx * gain, dy * gain)
        elif self._mode is Mode.SCROLL:
            dx, dy = self._on_rail(dx, dy)
            if dx or dy:
                scale = SCROLL_PIXELS_PER_MM
                self._pointer.scroll(dx * scale, dy * scale, Phase.CHANGE)
        elif self._mode is Mode.ZOOM and before[2] and after[2] != before[2]:
            self._pointer.zoom(after[2] / before[2] - 1, Phase.CHANGE)

    def _decide(self, time_ns: int) -> None:
        count = len(self._fingers)
        if count == 1:
            if not self._tap_possible or time_ns - self._since_ns > TAP_NS:
                self._mode = Mode.POINT
            return

        x, y, size = self._shape()
        start_x, start_y, start_size = self._shape(at_start=True)
        dx, dy = x - start_x, y - start_y
        moved, stretched = math.hypot(dx, dy), abs(size - start_size)
        if count == 2 and max(moved, stretched) > DECIDE_MM:
            if stretched > 1.2 * moved:
                self._mode = Mode.ZOOM
                self._pointer.zoom(0.0, Phase.BEGIN)
            else:
                self._mode = Mode.SCROLL
                if abs(dy) > RAIL_RATIO * abs(dx):
                    self._rail = "y"
                elif abs(dx) > RAIL_RATIO * abs(dy):
                    self._rail = "x"
                self._pointer.scroll(0.0, 0.0, Phase.BEGIN)
        elif count > 2 and moved > SWIPE_MM:
            self._mode = Mode.DONE
            if abs(dx) > abs(dy):
                direction = Direction.RIGHT if dx > 0 else Direction.LEFT
            else:
                direction = Direction.DOWN if dy > 0 else Direction.UP
            self._pointer.swipe(count, direction)

    def _on_rail(self, dx: float, dy: float) -> tuple[float, float]:
        if self._rail:
            x, y, _ = self._shape()
            start_x, start_y, _ = self._shape(at_start=True)
            aside = abs(x - start_x) if self._rail == "y" else abs(y - start_y)
            if aside > RAIL_LEAVE_MM:
                self._rail = None
            else:
                return (0.0, dy) if self._rail == "y" else (dx, 0.0)
        return dx, dy

    def _end_gesture(self, time_ns: int, glide: bool) -> None:
        if self._mode is Mode.ZOOM:
            self._pointer.zoom(0.0, Phase.END)
        elif self._mode is Mode.SCROLL:
            self._pointer.scroll(0.0, 0.0, Phase.END)
            velocity = self._on_rail(*self._meter.velocity(time_ns))
            if glide and math.hypot(*velocity) > GLIDE_MIN_START:
                self._glide = Glide(velocity, time_ns)
                self._pointer.scroll(0.0, 0.0, Phase.GLIDE_BEGIN)

    def _stop_glide(self) -> None:
        if self._glide:
            self._glide = None
            self._pointer.scroll(0.0, 0.0, Phase.GLIDE_END)

    def _shape(self, at_start: bool = False) -> tuple[float, float, float]:
        """Centre of the fingers and how far apart they are, in mm."""
        if not self._fingers:
            return 0.0, 0.0, 0.0
        points = [
            (f.start_x, f.start_y) if at_start else (f.x, f.y) for f in self._fingers.values()
        ]
        x = sum(p[0] for p in points) / len(points)
        y = sum(p[1] for p in points) / len(points)
        return x, y, 2 * sum(math.dist(p, (x, y)) for p in points) / len(points)
