"""Map the phone's clock onto the laptop's.

Wi-Fi delivers touch frames in bursts: three frames made 8 ms apart can arrive
within the same millisecond. libinput works out finger speed from event times,
so arrival times would make the pointer lurch, and fast bursts get discarded as
hardware "jumps". So we rebuild the phone's original spacing here, and hand every frame
on together with the time it was made.

The packet with the smallest (arrival - sent) difference is the one that was
delayed least, so that minimum is the best estimate of the clock offset. It is
taken over a sliding window because the two clocks drift apart slowly.
"""

from __future__ import annotations

import time

# The finest steady clock everywhere. On Linux it is the clock the kernel uses for
# input events; time.monotonic_ns() can advance in steps of 16 ms on Windows.
now_ns = time.perf_counter_ns

WINDOW_NS = 5_000_000_000
TICK_NS = 100_000  # phone time unit: 0.1 ms
_WRAP = 1 << 32


class ClockMapper:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._current: int | None = None
        self._previous: int | None = None
        self._window_start = 0
        self._last_ticks: int | None = None
        self._wraps = 0
        self._last_out = 0

    def map(self, ticks: int, now_ns: int) -> int:
        """Return the laptop-clock time (ns) at which the phone made this frame."""
        if self._last_ticks is not None and ticks < self._last_ticks - _WRAP // 2:
            self._wraps += 1
        self._last_ticks = ticks
        phone_ns = (ticks + self._wraps * _WRAP) * TICK_NS

        offset = now_ns - phone_ns
        if self._current is None or now_ns - self._window_start > WINDOW_NS:
            self._previous = self._current
            self._current = offset
            self._window_start = now_ns
        else:
            self._current = min(self._current, offset)
        best = self._current if self._previous is None else min(self._current, self._previous)

        # Never in the future (the kernel would ignore it), never backwards.
        stamp = max(min(phone_ns + best, now_ns), self._last_out)
        self._last_out = stamp
        return stamp
