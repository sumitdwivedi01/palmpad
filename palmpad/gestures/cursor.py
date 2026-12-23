"""Where the pointer is, in fractions of a pixel."""

from __future__ import annotations

from collections.abc import Callable

from ..clock import now_ns

Point = tuple[float, float]

# While it moves, the system may report a position that is one event old.
_TRUST_NS = 50_000_000


class Cursor:
    """`read` asks the system for the position; `contain` keeps a point on a screen."""

    def __init__(self, read: Callable[[], Point], contain: Callable[[Point], Point]) -> None:
        self._read = read
        self._contain = contain
        self._position: Point = (0.0, 0.0)
        self._moved_ns: int | None = None

    def position(self) -> Point:
        if self._moved_ns is None or now_ns() - self._moved_ns > _TRUST_NS:
            self._position = self._read()  # another mouse may have moved it
        return self._position

    def move(self, dx: float, dy: float) -> Point:
        x, y = self.position()
        self._position = self._contain((x + dx, y + dy))
        self._moved_ns = now_ns()
        return self._position


class Remainder:
    """Collects fractions until they make a whole unit."""

    def __init__(self) -> None:
        self._rest = 0.0

    def take(self, amount: float) -> int:
        self._rest += amount
        whole = int(self._rest)
        self._rest -= whole
        return whole
