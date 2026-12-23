"""Presses keys by position and enters text as characters, whatever the layout."""

from __future__ import annotations

from ...keys import KeyChange, Step, plan_characters
from . import backlight, user32
from .keycodes import BRIGHTNESS, EXTENDED, KEYCODES


def press(changes: list[KeyChange]) -> None:
    inputs = []
    for name, down in changes:
        code = KEYCODES[name]
        flags = user32.KEY_SCAN_CODE | (0 if down else user32.KEY_UP)
        flags |= user32.KEY_EXTENDED if code & EXTENDED else 0
        inputs.append(user32.key(code & 0xFF, flags))
    user32.send(*inputs)


def shortcut(*names: str) -> None:
    press([(name, True) for name in names] + [(name, False) for name in reversed(names)])


class WindowsKeyboard:
    repeats_itself = False

    def plan(self, text: str) -> list[Step]:
        return plan_characters(text)

    def press(self, changes: list[KeyChange]) -> None:
        for name, down in changes:
            if name in BRIGHTNESS and down:
                backlight.change(BRIGHTNESS[name])
        press([change for change in changes if change[0] not in BRIGHTNESS])

    def repeat(self, name: str) -> None:
        self.press([(name, True)])

    def write(self, text: str) -> None:
        units = text.encode("utf-16-le")
        inputs = []
        for low, high in zip(units[::2], units[1::2]):
            unit = low | high << 8
            inputs.append(user32.key(unit, user32.KEY_UNICODE))
            inputs.append(user32.key(unit, user32.KEY_UNICODE | user32.KEY_UP))
        user32.send(*inputs)

    def close(self) -> None:
        pass
