"""Carries out PalmPad's own gestures with the events a Mac trackpad causes.

macOS has no way to pass on raw fingers.
"""

from __future__ import annotations

from ...gestures import Button, Direction, Phase
from ...gestures.cursor import Cursor, Point, Remainder
from . import quartz
from .keyboard import shortcut
from .quartz import Event

_MOVED = 5
# button: (number, pressed, released, dragged)
_BUTTONS = {
    Button.LEFT: (0, 1, 2, 6),
    Button.RIGHT: (1, 3, 4, 7),
    Button.MIDDLE: (2, 25, 26, 27),
}

# CGEventField numbers
_CLICKS, _DELTA_X, _DELTA_Y = 1, 4, 5
_SCROLL_PHASE, _GLIDE_PHASE = 99, 123
_SCROLL_PHASES = {Phase.BEGIN: 1, Phase.CHANGE: 2, Phase.END: 4}
_GLIDE_PHASES = {Phase.GLIDE_BEGIN: 1, Phase.GLIDE: 2, Phase.GLIDE_END: 3}

# Apple has not published these. Trackpads send them, and several free tools rely on
# them. If macOS stops accepting them, pinching does nothing.
_GESTURE_EVENT = 29
_GESTURE_KIND, _GESTURE_ZOOM, _GESTURE_PHASE = 110, 113, 132
_KIND_ZOOM = 8

# Mission Control's own shortcuts. Fingers going left bring the space on the right.
_SWIPES = {
    Direction.UP: ("ControlLeft", "ArrowUp"),
    Direction.DOWN: ("ControlLeft", "ArrowDown"),
    Direction.LEFT: ("ControlLeft", "ArrowRight"),
    Direction.RIGHT: ("ControlLeft", "ArrowLeft"),
}


class MacPointer:
    def __init__(self) -> None:
        self._cursor = Cursor(quartz.pointer_position, self._on_a_screen)
        self._display: int | None = None
        self._down: dict[Button, int] = {}  # button -> click count
        self._remainders = [Remainder() for _ in range(4)]

    def move(self, dx: float, dy: float) -> None:
        x, y = self._cursor.move(dx, dy)
        button, clicks = next(iter(self._down.items()), (None, 0))
        number, _, _, dragged = _BUTTONS[button or Button.LEFT]
        event = Event.mouse(dragged if button else _MOVED, x, y, number)
        whole_x, whole_y = self._remainders[0].take(dx), self._remainders[1].take(dy)
        event.set({_CLICKS: clicks, _DELTA_X: whole_x, _DELTA_Y: whole_y}).post()

    def button(self, button: Button, down: bool, clicks: int = 1) -> None:
        number, pressed, released, _ = _BUTTONS[button]
        x, y = self._cursor.position()
        if down:
            self._down[button] = clicks
        else:
            self._down.pop(button, None)
        Event.mouse(pressed if down else released, x, y, number).set({_CLICKS: clicks}).post()

    def scroll(self, dx: float, dy: float, phase: Phase) -> None:
        whole_x, whole_y = self._remainders[2].take(dx), self._remainders[3].take(dy)
        Event.scroll(whole_x, whole_y).set(
            {
                _SCROLL_PHASE: _SCROLL_PHASES.get(phase, 0),
                _GLIDE_PHASE: _GLIDE_PHASES.get(phase, 0),
            }
        ).post()

    def zoom(self, change: float, phase: Phase) -> None:
        fields = {
            _GESTURE_KIND: _KIND_ZOOM,
            _GESTURE_PHASE: _SCROLL_PHASES[phase],
            _GESTURE_ZOOM: float(change),
        }
        Event.other(_GESTURE_EVENT).set(fields).post()

    def swipe(self, fingers: int, direction: Direction) -> None:
        shortcut(*_SWIPES[direction])

    def close(self) -> None:
        pass

    def _on_a_screen(self, point: Point) -> Point:
        display = quartz.display_at(*point)
        if display is not None:
            self._display = display
            return point
        bounds = quartz.display_bounds(self._display)
        x, y = point
        return (
            min(max(x, bounds.x), bounds.x + bounds.width - 1),
            min(max(y, bounds.y), bounds.y + bounds.height - 1),
        )
