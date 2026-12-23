"""Moves fingers over a touchpad on a clock that tests control."""

from palmpad.protocol import UNITS_PER_MM, Contact, Frame

MS = 1_000_000
STEP_MS = 8


class Hand:
    def __init__(self, touchpad):
        self.touchpad = touchpad
        self.now = 1000 * MS

    def put(self, points, cancelled=False, buttons=0):
        """Fingers at these places (mm) and nowhere else. Keys name the fingers."""
        points = points if isinstance(points, dict) else dict(enumerate(points))
        contacts = tuple(
            Contact(i, round(x * UNITS_PER_MM), round(y * UNITS_PER_MM), cancelled)
            for i, (x, y) in points.items()
        )
        self.touchpad.apply(Frame(0, buttons, contacts), self.now)

    def wait(self, ms):
        """Lets time pass, waking the touchpad exactly when it asked for it."""
        end = self.now + ms * MS
        while (due := self.touchpad.next_wake_ns()) is not None and due <= end:
            self.now = max(self.now, due)
            self.touchpad.wake(self.now)
        self.now = end

    def tap(self, fingers=1, ms=60, at=(20, 40)):
        self.put([(at[0] + 15 * i, at[1]) for i in range(fingers)])
        self.wait(ms)
        self.put([])

    def glide(self, start, end, ms=240, lift=True, buttons=0):
        steps = ms // STEP_MS
        for step in range(steps + 1):
            k = step / steps
            points = [(a + (c - a) * k, b + (d - b) * k) for (a, b), (c, d) in zip(start, end)]
            self.put(points, buttons=buttons)
            self.wait(STEP_MS)
        if lift:
            self.put([])
