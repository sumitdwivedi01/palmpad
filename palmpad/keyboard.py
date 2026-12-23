"""Turns key presses and typed text from the phone into keyboard events.

Keys are named the way browsers name them (KeyboardEvent.code). Text is typed as
key presses on a US layout; characters that have no key there go through the
Ctrl+Shift+U code entry that Linux desktops with IBus understand.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from .touchpad import EV_KEY, EV_SYN, SYN_REPORT, Event, Sink

KEYS = {
    "Escape": 1, "Minus": 12, "Equal": 13, "Backspace": 14, "Tab": 15,
    "BracketLeft": 26, "BracketRight": 27, "Enter": 28, "ControlLeft": 29,
    "Semicolon": 39, "Quote": 40, "Backquote": 41, "ShiftLeft": 42, "Backslash": 43,
    "Comma": 51, "Period": 52, "Slash": 53, "AltLeft": 56, "Space": 57,
    "F11": 87, "F12": 88, "Home": 102, "ArrowUp": 103, "PageUp": 104,
    "ArrowLeft": 105, "ArrowRight": 106, "End": 107, "ArrowDown": 108,
    "PageDown": 109, "Insert": 110, "Delete": 111, "MetaLeft": 125,
    "AudioVolumeMute": 113, "AudioVolumeDown": 114, "AudioVolumeUp": 115,
    "MediaTrackNext": 163, "MediaPlayPause": 164, "MediaTrackPrevious": 165,
    "BrightnessDown": 224, "BrightnessUp": 225,
}  # fmt: skip
KEYS |= {f"Digit{n}": 1 + n for n in range(1, 10)} | {"Digit0": 11}
KEYS |= {f"F{n}": 58 + n for n in range(1, 11)}
for _first, _letters in ((16, "QWERTYUIOP"), (30, "ASDFGHJKL"), (44, "ZXCVBNM")):
    KEYS |= {f"Key{letter}": _first + i for i, letter in enumerate(_letters)}

_SHIFT, _CTRL = KEYS["ShiftLeft"], KEYS["ControlLeft"]

# character -> (key, needs shift)
CHARACTERS = {" ": (KEYS["Space"], False), "\n": (KEYS["Enter"], False), "\t": (KEYS["Tab"], False)}
for _letter in "abcdefghijklmnopqrstuvwxyz":
    CHARACTERS[_letter] = (KEYS[f"Key{_letter.upper()}"], False)
    CHARACTERS[_letter.upper()] = (KEYS[f"Key{_letter.upper()}"], True)
for _digit, _symbol in zip("1234567890", "!@#$%^&*()"):
    CHARACTERS[_digit] = (KEYS[f"Digit{_digit}"], False)
    CHARACTERS[_symbol] = (KEYS[f"Digit{_digit}"], True)
for _name, _plain, _shifted in (
    ("Minus", "-", "_"), ("Equal", "=", "+"), ("BracketLeft", "[", "{"),
    ("BracketRight", "]", "}"), ("Backslash", "\\", "|"), ("Semicolon", ";", ":"),
    ("Quote", "'", '"'), ("Backquote", "`", "~"), ("Comma", ",", "<"),
    ("Period", ".", ">"), ("Slash", "/", "?"),
):  # fmt: skip
    CHARACTERS[_plain] = (KEYS[_name], False)
    CHARACTERS[_shifted] = (KEYS[_name], True)

# Phone keyboards like to insert typographic characters nobody asked for.
PLAIN = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                       "…": "...", "\u00a0": " ", "\r": None})  # fmt: skip

MAX_TEXT = 1000
MAX_BACKSPACES = 200
# The kernel keeps only a few dozen unread events per program, and the desktop
# loses keys if more arrive at once. A short pause per key press avoids that.
PAUSE = 0.003
# Code entry is handled outside the program being typed into. The next character
# must wait until the previous one has arrived, or they swap places.
SETTLE = 0.04

Step = list[tuple[int, int]]  # keys that change together: [(key, 1 or 0), ...]
WAIT: Step = []  # changes nothing and lasts SETTLE instead of PAUSE


def strokes(text: str) -> list[Step]:
    """The steps that type `text`."""
    steps: list[Step] = []
    for character in text.translate(PLAIN):
        if character in CHARACTERS:
            steps += _press(*CHARACTERS[character])
        elif character.isprintable():
            steps += [[(_CTRL, 1), (_SHIFT, 1)], *_press(KEYS["KeyU"]), [(_SHIFT, 0), (_CTRL, 0)]]
            steps.append(WAIT)
            for digit in f"{ord(character):x}":
                steps += _press(*CHARACTERS[digit])
            steps += [*_press(KEYS["Space"]), WAIT]
    return steps


def pause_after(step: Step) -> float:
    return PAUSE if step else SETTLE


def _press(key: int, shift: bool = False) -> list[Step]:
    if shift:
        return [[(_SHIFT, 1)], [(key, 1)], [(key, 0)], [(_SHIFT, 0)]]
    return [[(key, 1)], [(key, 0)]]


class Keyboard:
    def __init__(self, make_sink: Callable[[], Sink]) -> None:
        self._make_sink = make_sink
        self._sink: Sink | None = None
        self._held: set[int] = set()
        self._queue: asyncio.Queue[Step] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None

    def open(self) -> None:
        if self._sink is None:
            self._sink = self._make_sink()
            self._worker = asyncio.get_running_loop().create_task(self._work())

    def key(self, name: str, down: bool) -> None:
        code = KEYS.get(name)
        if code is not None:
            self._queue.put_nowait([(code, int(down))])

    def text(self, text: str, backspaces: int = 0) -> None:
        for _ in range(min(backspaces, MAX_BACKSPACES)):
            for step in _press(KEYS["Backspace"]):
                self._queue.put_nowait(step)
        for step in strokes(text[:MAX_TEXT]):
            self._queue.put_nowait(step)

    def let_go(self) -> None:
        """Forget what is still waiting and release every key."""
        while not self._queue.empty():
            self._queue.get_nowait()
        if self._held:
            self._emit([(code, 0) for code in sorted(self._held)])

    def close(self) -> None:
        self.let_go()
        if self._worker:
            self._worker.cancel()
            self._worker = None
        close = getattr(self._sink, "close", None)
        if close:
            close()
        self._sink = None

    async def _work(self) -> None:
        while True:
            step = await self._queue.get()
            self._emit(step)
            await asyncio.sleep(pause_after(step))

    def _emit(self, step: Step) -> None:
        events: list[Event] = []
        for code, value in step:
            if bool(value) == (code in self._held):
                continue  # already in that state
            (self._held.add if value else self._held.discard)(code)
            events.append((EV_KEY, code, value))
        if events and self._sink:
            self._sink.emit([*events, (EV_SYN, SYN_REPORT, 0)], time.monotonic_ns())
