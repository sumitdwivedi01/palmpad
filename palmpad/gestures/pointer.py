"""What a system has to be able to do for gestures to work."""

from __future__ import annotations

from enum import Enum, auto
from typing import Protocol


class Button(Enum):
    LEFT = auto()
    RIGHT = auto()
    MIDDLE = auto()


class Direction(Enum):
    LEFT = auto()
    RIGHT = auto()
    UP = auto()
    DOWN = auto()


class Phase(Enum):
    """Where a scroll or zoom is. GLIDE is the coasting after the fingers lifted."""

    BEGIN = auto()
    CHANGE = auto()
    END = auto()
    GLIDE_BEGIN = auto()
    GLIDE = auto()
    GLIDE_END = auto()


class Pointer(Protocol):
    """Distances are in pixels of a normal screen; implementations scale them up on
    high-resolution ones if the system doesn't do that itself."""

    def move(self, dx: float, dy: float) -> None: ...

    def button(self, button: Button, down: bool, clicks: int = 1) -> None:
        """`clicks` is 2 for the second click of a double click, and so on."""

    def scroll(self, dx: float, dy: float, phase: Phase) -> None:
        """The content follows the fingers: positive dy means they moved down."""

    def zoom(self, change: float, phase: Phase) -> None:
        """0.02 makes things 2% larger."""

    def swipe(self, fingers: int, direction: Direction) -> None:
        """Three or more fingers moved together. Called once per swipe."""

    def close(self) -> None: ...
