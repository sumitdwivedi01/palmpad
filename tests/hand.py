"""Moves fingers over a touchpad, in millimetres."""

import time

from palmpad.clock import now_ns
from palmpad.protocol import UNITS_PER_MM, Contact, Frame

MS = 1_000_000
STEP_MS = 8


class Hand:
    """On a clock of its own, so tests take no time."""

    def __init__(self, touchpad):
        self.touchpad = touchpad
        self.now = 1000 * MS

    def put(self, points, cancelled=False, buttons=0, stamp=None):
        """Fingers at these places and nowhere else. Keys, if any, name the fingers."""
        points = points if isinstance(points, dict) else dict(enumerate(points))
        contacts = tuple(
            Contact(i, round(x * UNITS_PER_MM), round(y * UNITS_PER_MM), cancelled)
            for i, (x, y) in points.items()
        )
        self.touchpad.apply(Frame(0, buttons, contacts), stamp or self.now)

    def wait(self, ms):
        """Lets time pass, waking the touchpad when it asked for it."""
        end = self.now + ms * MS
        while (due := self.touchpad.next_wake_ns()) is not None and due <= end:
            self._pass_time(due)
            self.touchpad.wake(self.now)
        self._pass_time(end)

    def tap(self, fingers=1, ms=60, at=(20, 40)):
        self.put([(at[0] + 15 * i, at[1]) for i in range(fingers)])
        self.wait(ms)
        self.put([])

    def glide(self, start, end, ms=240, lift=True, buttons=0, ease=False):
        steps = round(ms / STEP_MS)
        for step in range(steps + 1):
            k = step / steps
            if ease:
                k = k * k * (3 - 2 * k)  # speeds up and slows down like a hand
            points = [(a + (c - a) * k, b + (d - b) * k) for (a, b), (c, d) in zip(start, end)]
            self.put(points, buttons=buttons)
            self.wait(STEP_MS)
        if lift:
            self.put([])

    def _pass_time(self, until):
        self.now = max(self.now, until)


class RealHand(Hand):
    """On the real clock, for checks on a real system."""

    @property
    def now(self):
        return now_ns()

    @now.setter
    def now(self, _):
        pass

    def _pass_time(self, until):
        time.sleep(max(0, until - now_ns()) / 1e9)
