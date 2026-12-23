"""Key names, and the steps that typing consists of.

Keys are named the way browsers name them (KeyboardEvent.code): by their position,
so "KeyQ" is the key right of Tab whatever is printed on it.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

# The main block of every PC keyboard has had the same numbers since the 1980s
# ("scan code set 1"). Linux and Windows both still use them.
SCAN_CODES = {
    "Escape": 1, "Digit0": 11, "Minus": 12, "Equal": 13, "Backspace": 14, "Tab": 15,
    "BracketLeft": 26, "BracketRight": 27, "Enter": 28, "ControlLeft": 29,
    "Semicolon": 39, "Quote": 40, "Backquote": 41, "ShiftLeft": 42, "Backslash": 43,
    "Comma": 51, "Period": 52, "Slash": 53, "AltLeft": 56, "Space": 57,
    "IntlBackslash": 86, "F11": 87, "F12": 88,
}  # fmt: skip
SCAN_CODES |= {f"Digit{n}": 1 + n for n in range(1, 10)}
SCAN_CODES |= {f"F{n}": 58 + n for n in range(1, 11)}
for _first, _letters in ((16, "QWERTYUIOP"), (30, "ASDFGHJKL"), (44, "ZXCVBNM")):
    SCAN_CODES |= {f"Key{letter}": _first + i for i, letter in enumerate(_letters)}

# These came later, and every system numbers them in its own way.
OTHER_KEYS = {
    "AltRight", "MetaLeft",
    "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
    "Home", "End", "PageUp", "PageDown", "Insert", "Delete",
    "AudioVolumeMute", "AudioVolumeDown", "AudioVolumeUp",
    "MediaTrackNext", "MediaPlayPause", "MediaTrackPrevious",
    "BrightnessDown", "BrightnessUp",
}  # fmt: skip

# Every key a phone may press. Power and sleep are left out on purpose.
KEY_NAMES = frozenset(SCAN_CODES) | OTHER_KEYS

# What a keyboard repeats while it is held. Muting and unmuting in turn helps nobody.
REPEATING = KEY_NAMES - {
    "ShiftLeft", "ControlLeft", "AltLeft", "AltRight", "MetaLeft",
    "AudioVolumeMute", "MediaPlayPause", "MediaTrackNext", "MediaTrackPrevious",
}  # fmt: skip

KeyChange = tuple[str, bool]  # (key name, is down)

# Programs lose keys if too many arrive at once. A short pause avoids that.
PAUSE = 0.003


@dataclass(frozen=True, slots=True)
class Step:
    """One moment of typing, and how long to wait after it."""

    keys: tuple[KeyChange, ...] = ()  # keys that change together
    text: str = ""  # characters the system can enter without keys
    pause: float = PAUSE


def tap(key: str, *modifiers: str) -> list[Step]:
    """Press and release a key while holding the modifiers."""
    hold = [Step(((name, True),)) for name in modifiers]
    release = [Step(((name, False),)) for name in reversed(modifiers)]
    return [*hold, Step(((key, True),)), Step(((key, False),)), *release]


def is_typable(character: str) -> bool:
    """False for control characters. Invisible joiners count: Hindi and emoji use them."""
    return unicodedata.category(character) not in ("Cc", "Cs", "Co", "Cn")


def plan_characters(text: str) -> list[Step]:
    """Typing on a system that accepts characters without a key."""
    steps = []
    for character in text:
        if character in "\n\t":
            steps += tap("Enter" if character == "\n" else "Tab")
        elif is_typable(character):
            steps.append(Step(text=character))
    return steps
