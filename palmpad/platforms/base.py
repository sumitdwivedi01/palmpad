"""What PalmPad needs from an operating system.

Each system has a folder next to this file, and nothing outside those folders may depend
on a system. The class derived from Platform is in system.py. The other files should be
importable everywhere, unless they call the system itself, so tests can run anywhere.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from typing import Protocol

from ..keys import KeyChange, Step
from ..protocol import Frame


class NotReady(RuntimeError):
    """The user has to do something first. The message says what."""


class Touchpad(Protocol):
    """A touchpad the laptop believes in. Times are clock.now_ns() values."""

    def apply(self, frame: Frame, time_ns: int) -> None:
        """These fingers and buttons are down now, and no others."""

    def let_go(self, time_ns: int) -> None:
        """The phone went away: release everything without clicking."""

    def next_wake_ns(self) -> int | None:
        """When wake() is due even if no frame arrives, or None."""

    def wake(self, time_ns: int) -> None:
        """Do what was due by now."""

    def close(self) -> None: ...


class KeyboardDevice(Protocol):
    repeats_itself: bool  # whether the system repeats a key that stays down

    def plan(self, text: str) -> Iterable[Step]:
        """The steps that type `text` on this system."""

    def press(self, changes: list[KeyChange]) -> None:
        """Keys that go down or up at the same moment."""

    def repeat(self, name: str) -> None:
        """Once more for a key that is down. Only called if not repeats_itself."""

    def write(self, text: str) -> None:
        """Enter characters without keys. Only called for steps from plan()."""

    def close(self) -> None: ...


class Platform(ABC):
    name: str  # sent to the phone, which labels its keys accordingly
    hint = ""  # shown below the QR code

    @abstractmethod
    def prepare(self) -> None:
        """Runs once at the start. Raises NotReady if PalmPad cannot work yet."""

    @abstractmethod
    def open_touchpad(self, width: int, height: int) -> Touchpad:
        """Sizes are in protocol units (1/40 mm), like the positions in a Frame."""

    @abstractmethod
    def open_keyboard(self) -> KeyboardDevice: ...
