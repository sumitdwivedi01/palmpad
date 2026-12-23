"""How fast fingers move, and what that means on the screen."""

from __future__ import annotations

import math
from collections import deque

from ..clock import TICK_NS

SPEED_WINDOW_NS = 50_000_000
GLIDE_INTERVAL_NS = 8_000_000

PIXELS_PER_MM = 11.7  # for a pointer at gain 1
SCROLL_PIXELS_PER_MM = 16.0  # about what GTK and browsers do with a real touchpad

GLIDE_TIME = 0.325  # seconds until a glide has lost two thirds of its speed
GLIDE_MIN_START = 30.0  # mm/s; slower than this, lifting the fingers just stops
GLIDE_STOP = 12.0  # pixels/s


def pointer_gain(speed: float) -> float:
    """Pointer acceleration for a finger speed in mm/s.

    The same curve as libinput's touchpad profile, which makes PalmPad feel the same
    on every system: slow movement is precise, fast movement covers the screen.
    """
    if speed < 7:
        return min(0.9, 0.1 * speed + 0.3)
    if speed < 130:
        return 0.9
    return 0.9 + 0.0025 * (min(speed, 520) - 130)


class SpeedMeter:
    """Speed over the last few frames, in mm/s."""

    def __init__(self) -> None:
        self._steps: deque[tuple[int, float, float]] = deque()

    def add(self, dx: float, dy: float, time_ns: int) -> None:
        self._steps.append((time_ns, dx, dy))
        self._forget(time_ns)

    def velocity(self, time_ns: int) -> tuple[float, float]:
        self._forget(time_ns)
        if len(self._steps) < 2:
            return 0.0, 0.0
        # The first step says where the measured time starts; its distance is older.
        start = self._steps[0][0]
        seconds = max(time_ns - start, TICK_NS) / 1e9
        moved = list(self._steps)[1:]
        return sum(s[1] for s in moved) / seconds, sum(s[2] for s in moved) / seconds

    def speed(self, time_ns: int) -> float:
        return math.hypot(*self.velocity(time_ns))

    def _forget(self, time_ns: int) -> None:
        while self._steps and time_ns - self._steps[0][0] > SPEED_WINDOW_NS:
            self._steps.popleft()


class Glide:
    """Scrolling that coasts to a stop."""

    def __init__(self, velocity: tuple[float, float], time_ns: int) -> None:
        self._vx, self._vy = (v * SCROLL_PIXELS_PER_MM for v in velocity)
        self._last_ns = time_ns
        self.next_ns = time_ns + GLIDE_INTERVAL_NS

    def advance(self, time_ns: int) -> tuple[float, float] | None:
        """Pixels to scroll since the last call, or None once it has stopped."""
        elapsed = max(0, time_ns - self._last_ns) / 1e9
        self._last_ns = time_ns
        self.next_ns = time_ns + GLIDE_INTERVAL_NS
        kept = math.exp(-elapsed / GLIDE_TIME)
        distance = GLIDE_TIME * (1 - kept)  # exact, however late the call is
        moved = self._vx * distance, self._vy * distance
        self._vx *= kept
        self._vy *= kept
        return moved if math.hypot(self._vx, self._vy) > GLIDE_STOP else None
