"""Which key types which character on this laptop.

Programs only see key numbers from PalmPad. The desktop turns those into characters
with the keyboard layout the user has chosen, so typing text means doing that in
reverse. Every desktop publishes its layout in the same format (XKB), through Wayland
or X11, whichever is running.
"""

from __future__ import annotations

import logging

from . import wayland, x11, xkb
from .keycodes import KEYCODES

log = logging.getLogger("palmpad")

Stroke = tuple[str, xkb.Modifiers]  # (key, modifiers to hold)
Layout = dict[str, tuple[Stroke, ...]]  # some characters take two keys, such as ´ and e

_SHIFT = ("ShiftLeft",)

# Used when the desktop doesn't tell.
US: Layout = {" ": (("Space", ()),)}
for _letter in "abcdefghijklmnopqrstuvwxyz":
    US[_letter] = ((f"Key{_letter.upper()}", ()),)
    US[_letter.upper()] = ((f"Key{_letter.upper()}", _SHIFT),)
for _digit, _symbol in zip("1234567890", "!@#$%^&*()"):
    US[_digit] = ((f"Digit{_digit}", ()),)
    US[_symbol] = ((f"Digit{_digit}", _SHIFT),)
for _name, _plain, _shifted in (
    ("Minus", "-", "_"), ("Equal", "=", "+"), ("BracketLeft", "[", "{"),
    ("BracketRight", "]", "}"), ("Backslash", "\\", "|"), ("Semicolon", ";", ":"),
    ("Quote", "'", '"'), ("Backquote", "`", "~"), ("Comma", ",", "<"),
    ("Period", ".", ">"), ("Slash", "/", "?"),
):  # fmt: skip
    US[_plain] = ((_name, ()),)
    US[_shifted] = ((_name, _SHIFT),)

# These are the same everywhere.
_FIXED: Layout = {"\n": (("Enter", ()),), "\t": (("Tab", ()),)}

_TYPING_KEYS = [
    name
    for name in KEYCODES
    if name.startswith(("Key", "Digit", "Bracket", "Intl"))
    or name in {key for strokes in US.values() for key, _ in strokes}
]


def read_layout() -> Layout:
    for source in (wayland, x11):
        try:
            with source.open_keymap() as keymap:
                layout = _reverse(keymap)
        except (OSError, xkb.Unavailable) as error:
            log.debug("No keyboard layout from %s: %s", source.__name__, error)
            continue
        if layout:
            return layout | _FIXED
    log.warning("The desktop did not say which keyboard layout it uses. Assuming US.")
    return US | _FIXED


def _reverse(keymap: xkb.Keymap) -> Layout:
    strokes: dict[int, Stroke] = {}  # keysym -> the easiest way to get it
    # Many keyboards lack the key next to the left Shift, so it only fills gaps.
    for name in sorted(_TYPING_KEYS, key=lambda name: name == "IntlBackslash"):
        for keysym, modifiers in keymap.symbols(KEYCODES[name]):
            known = strokes.get(keysym)
            if known is None or (name != "IntlBackslash" and len(modifiers) < len(known[1])):
                strokes[keysym] = (name, modifiers)

    characters = {keysym: keymap.character(keysym) for keysym in strokes}
    layout: Layout = {c: (strokes[keysym],) for keysym, c in characters.items() if c}
    dead = [keysym for keysym in strokes if xkb.is_dead(keysym)]
    plain = [keysym for keysym, c in characters.items() if c]
    for first, second, character in keymap.compositions(dead, plain):
        layout.setdefault(character, (strokes[first], strokes[second]))
    return layout
