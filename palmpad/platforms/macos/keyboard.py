"""Presses keys by position and enters text as characters, whatever the layout."""

from __future__ import annotations

from ...keys import KeyChange, Step, plan_characters
from .keycodes import EXTRA_FLAGS, KEYCODES, MEDIA_KEYS, MODIFIERS
from .quartz import Event, post_media_key

_IS_REPEAT = 8  # a CGEventField number


class MacKeyboard:
    repeats_itself = False

    def __init__(self) -> None:
        self._modifiers: set[str] = set()

    def plan(self, text: str) -> list[Step]:
        return plan_characters(text)

    def press(self, changes: list[KeyChange]) -> None:
        for name, down in changes:
            if name in MEDIA_KEYS:
                post_media_key(MEDIA_KEYS[name], down)
                continue
            if name in MODIFIERS:
                (self._modifiers.add if down else self._modifiers.discard)(name)
            self._event(name, down).post()

    def repeat(self, name: str) -> None:
        if name in MEDIA_KEYS:
            post_media_key(MEDIA_KEYS[name], True)
        else:
            self._event(name, True).set({_IS_REPEAT: 1}).post()

    def write(self, text: str) -> None:
        for down in (True, False):
            Event.key(0, down).flags(0).text(text).post()

    def close(self) -> None:
        pass

    def _event(self, name: str, down: bool) -> Event:
        flags = EXTRA_FLAGS.get(name, 0)
        for modifier in self._modifiers:
            flags |= MODIFIERS[modifier]
        return Event.key(KEYCODES[name], down).flags(flags)


def shortcut(*names: str) -> None:
    keyboard = MacKeyboard()
    keyboard.press([(name, True) for name in names] + [(name, False) for name in reversed(names)])
