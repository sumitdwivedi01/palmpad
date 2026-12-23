"""Types through a virtual keyboard."""

from __future__ import annotations

import logging
from typing import Protocol

from ...clock import now_ns
from ...keys import KeyChange, Step, is_typable, tap
from . import evdev as e
from .keycodes import KEYCODES
from .layout import Layout

log = logging.getLogger("palmpad")

# Characters without a key are handled outside the program being typed into. What
# follows must wait until they have arrived, or they swap places.
_SETTLE = Step(pause=0.04)
_CODE_ENTRY = (("ControlLeft", True), ("ShiftLeft", True))


class TextDevice(Protocol):
    """See TextKeyboard in wayland.py."""

    MOST_CHARACTERS: int

    def write(self, text: str) -> None: ...
    def close(self) -> None: ...


class LinuxKeyboard:
    repeats_itself = True

    def __init__(self, device: e.Sink, layout: Layout, text: TextDevice | None = None) -> None:
        self._device = device
        self._layout = layout
        self._text = text  # for characters without a key, if the desktop allows it

    def plan(self, text: str) -> list[Step]:
        # Some programs ignore dead keys on the desktops that take text directly.
        most_strokes = 1 if self._text else 2
        steps: list[Step] = []
        without_key = ""
        for character in text:
            strokes = self._layout.get(character)
            if not strokes or len(strokes) > most_strokes:
                without_key += character if is_typable(character) else ""
                continue
            steps += self._without_keys(without_key)
            without_key = ""
            for key, modifiers in strokes:
                steps += tap(key, *modifiers)
        return steps + self._without_keys(without_key)

    def press(self, changes: list[KeyChange]) -> None:
        events = [(e.EV_KEY, KEYCODES[name], int(down)) for name, down in changes]
        self._device.emit([*events, e.END_OF_FRAME], now_ns())

    def repeat(self, name: str) -> None:
        raise AssertionError("the desktop does this")

    def write(self, text: str) -> None:
        assert self._text, "plan() only asks for this if there is a text device"
        try:
            self._text.write(text)
        except OSError as error:
            log.warning("Could not type %d characters: %s", len(text), error)

    def close(self) -> None:
        self._device.close()
        if self._text:
            self._text.close()

    def _without_keys(self, text: str) -> list[Step]:
        if self._text and text:
            size = self._text.MOST_CHARACTERS
            parts = [text[i : i + size] for i in range(0, len(text), size)]
            return [_SETTLE, *(Step(text=part, pause=_SETTLE.pause) for part in parts)]
        return [step for character in text for step in self._by_code(character)]

    def _by_code(self, character: str) -> list[Step]:
        """Ctrl+Shift+U, the character's number, space. GTK programs, IBus and Fcitx
        understand this."""
        steps = [Step(_CODE_ENTRY), *tap(self._key("u", "KeyU"))]
        steps += [Step(tuple((name, False) for name, _ in reversed(_CODE_ENTRY))), _SETTLE]
        for digit in f"{ord(character):x}":
            # Without Shift, even where digits need it, as in France. GTK and IBus know
            # that key means a digit here, and take letting go of Shift for the end.
            steps += tap(self._key(digit, f"Digit{digit}"))
        return [*steps, *tap("Space"), _SETTLE]

    def _key(self, character: str, usual: str) -> str:
        strokes = self._layout.get(character)
        return strokes[0][0] if strokes else usual
