"""What the checks expect from a window."""

import threading
import time


class Window:
    """Subclasses call log() with these, using the same directions on every system:

    move x y | press button | release button | scroll dx dy (the content's movement)
    | zoom (1.02 = 2% larger) | text characters | shortcut key | active on
    """

    def __init__(self):
        self._events = []
        self._lock = threading.Lock()

    def log(self, kind, **data):
        with self._lock:
            self._events.append((kind, data))

    def take(self, wait=0.5):
        """What arrived since the last call, after giving late events time to arrive."""
        time.sleep(wait)
        with self._lock:
            events, self._events = self._events, []
        return events

    def start_typing(self):
        """The remaining checks type text."""

    def come_to_front(self):
        """Only Windows needs this: it shows messages of its own at any time."""

    def run(self, script):
        """Opens the window, runs `script` in another thread, then closes."""
        raise NotImplementedError
