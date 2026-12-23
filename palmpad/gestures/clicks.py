"""Tap to click, double tap, and tap-then-slide to drag."""

from __future__ import annotations

from ..protocol import BUTTON_LEFT, BUTTON_RIGHT
from .pointer import Button, Pointer

TAP_NS = 180_000_000  # a touch longer than this is not a tap
TAP_MOVE_MM = 1.3
# After a tap the button stays down this long. If a finger returns before that, it
# drags. The same rule as on Linux touchpads.
DRAG_WAIT_NS = 180_000_000
DOUBLE_CLICK_NS = 500_000_000

_BY_FINGERS = {1: Button.LEFT, 2: Button.RIGHT, 3: Button.MIDDLE}


class Clicker:
    def __init__(self, pointer: Pointer) -> None:
        self._pointer = pointer
        self._down: set[Button] = set()
        self._clicks = 1  # of the current press
        self._count = 0  # of quick taps in a row
        self._last_click_ns = 0
        self._tapped = False  # the left button is down because of a tap
        self.release_ns: int | None = None  # when a tap's button comes up again

    def touched(self, fingers: int) -> None:
        """A finger landed, so there are now this many."""
        if not self._tapped:
            return
        if fingers == 1:
            self.release_ns = None  # maybe a drag: wait for what the finger does
        else:
            self._end_tap()

    def tapped(self, fingers: int, time_ns: int) -> None:
        self._end_tap()
        button = _BY_FINGERS.get(fingers)
        if button is None:
            return
        double = time_ns - self._last_click_ns < DOUBLE_CLICK_NS and button is Button.LEFT
        self._count = self._count + 1 if double else 1
        self._clicks = self._count
        self._last_click_ns = time_ns if button is Button.LEFT else 0
        self._set(button, True)
        if button is Button.LEFT:
            self._tapped = True
            self.release_ns = time_ns + DRAG_WAIT_NS
        else:
            self._set(button, False)

    def lifted(self) -> None:
        """All fingers are gone and it was not a tap."""
        self._end_tap()

    def moved(self) -> None:
        """The pointer went somewhere else, so the next click starts a new count."""
        self._last_click_ns = 0

    def buttons(self, bits: int) -> None:
        """Buttons the phone holds down itself."""
        if not self._tapped:
            if Button.LEFT not in self._down:
                self._clicks = 1
            self._set(Button.LEFT, bool(bits & BUTTON_LEFT))
        self._set(Button.RIGHT, bool(bits & BUTTON_RIGHT))

    def wake(self, time_ns: int) -> None:
        if self.release_ns is not None and time_ns >= self.release_ns:
            self._end_tap()

    def let_go(self) -> None:
        self._tapped, self.release_ns = False, None
        for button in list(self._down):
            self._set(button, False)

    def _end_tap(self) -> None:
        if self._tapped:
            self._tapped, self.release_ns = False, None
            self._set(Button.LEFT, False)

    def _set(self, button: Button, down: bool) -> None:
        if down == (button in self._down):
            return
        (self._down.add if down else self._down.discard)(button)
        self._pointer.button(button, down, self._clicks if button is Button.LEFT else 1)
