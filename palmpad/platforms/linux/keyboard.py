"""Types through a virtual keyboard."""

from __future__ import annotations

from ...clock import now_ns
from ...keys import KeyChange, Step, is_typable, tap
from . import evdev as e
from .keycodes import KEYCODES
from .layout import Layout

# Code entry is handled outside the program being typed into. The next character
# must wait until the previous one has arrived, or they swap places.
_SETTLE = Step(pause=0.04)
_CODE_ENTRY = (("ControlLeft", True), ("ShiftLeft", True))


class LinuxKeyboard:
    def __init__(self, device: e.Sink, layout: Layout) -> None:
        self._device = device
        self._layout = layout

    def plan(self, text: str) -> list[Step]:
        steps: list[Step] = []
        for character in text:
            stroke = self._layout.get(character)
            if stroke:
                key, modifiers = stroke
                steps += tap(key, *modifiers)
            elif is_typable(character):
                steps += self._by_code(character)
        return steps

    def press(self, changes: list[KeyChange]) -> None:
        events = [(e.EV_KEY, KEYCODES[name], int(down)) for name, down in changes]
        self._device.emit([*events, e.END_OF_FRAME], now_ns())

    def write(self, text: str) -> None:
        raise AssertionError("plan() never asks for this")

    def close(self) -> None:
        self._device.close()

    def _by_code(self, character: str) -> list[Step]:
        """Ctrl+Shift+U, the character's number, space. GTK programs, IBus and Fcitx
        understand this."""
        u_key = self._layout.get("u", ("KeyU", ()))[0]
        steps = [Step(_CODE_ENTRY), *tap(u_key)]
        steps += [Step(tuple((name, False) for name, _ in reversed(_CODE_ENTRY))), _SETTLE]
        for digit in f"{ord(character):x}":
            key, modifiers = self._layout.get(digit, (f"Digit{digit}", ()))
            steps += tap(key, *modifiers)
        return [*steps, *tap("Space"), _SETTLE]
