"""Presses keys and types text from the phone, at a pace programs can follow."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from .keys import KEY_NAMES, REPEATING, Step, tap
from .platforms import KeyboardDevice

# Phone keyboards like to insert typographic characters nobody asked for.
PLAIN = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                       "…": "...", "\u00a0": " ", "\r": None})  # fmt: skip

# For systems that don't repeat held keys themselves. Common defaults.
REPEAT_AFTER = 0.5
REPEAT_EVERY = 0.033

MAX_TEXT = 1000
MAX_BACKSPACES = 200


class Keyboard:
    def __init__(self, open_device: Callable[[], KeyboardDevice]) -> None:
        self._open_device = open_device
        self._device: KeyboardDevice | None = None
        self._held: dict[str, None] = {}  # used as an ordered set
        self._queue: asyncio.Queue[Step] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None
        self._repeating: str | None = None
        self._repeat_timer: asyncio.TimerHandle | None = None

    def open(self) -> None:
        if self._device is None:
            self._device = self._open_device()
            self._worker = asyncio.get_running_loop().create_task(self._work())

    def key(self, name: str, down: bool) -> None:
        if name in KEY_NAMES:
            self._queue.put_nowait(Step(((name, down),)))

    def text(self, text: str, backspaces: int = 0) -> None:
        if self._device is None:
            return
        steps = tap("Backspace") * min(backspaces, MAX_BACKSPACES)
        steps += self._device.plan(text[:MAX_TEXT].translate(PLAIN))
        for step in steps:
            self._queue.put_nowait(step)

    def let_go(self) -> None:
        """Forget what is still waiting and release every key."""
        while not self._queue.empty():
            self._queue.get_nowait()
        self._perform(Step(tuple((name, False) for name in reversed(self._held))))

    def close(self) -> None:
        self.let_go()
        if self._worker:
            self._worker.cancel()
            self._worker = None
        if self._device:
            self._device.close()
            self._device = None

    async def _work(self) -> None:
        while True:
            step = await self._queue.get()
            self._perform(step)
            await asyncio.sleep(step.pause)

    def _perform(self, step: Step) -> None:
        if self._device is None:
            return
        changes = [(name, down) for name, down in step.keys if down != (name in self._held)]
        for name, down in changes:
            if down:
                self._held[name] = None
            else:
                del self._held[name]
        if changes:
            self._device.press(changes)
            if not self._device.repeats_itself:
                for name, down in changes:
                    self._choose_repeating(name, down)
        if step.text:
            self._device.write(step.text)

    def _choose_repeating(self, name: str, down: bool) -> None:
        """Like on a real keyboard, the key pressed last repeats, until it is released."""
        if name not in REPEATING or (not down and name != self._repeating):
            return
        if self._repeat_timer:
            self._repeat_timer.cancel()
            self._repeat_timer = None
        self._repeating = name if down else None
        if down:
            self._repeat_in(REPEAT_AFTER)

    def _repeat_in(self, seconds: float) -> None:
        self._repeat_timer = asyncio.get_running_loop().call_later(seconds, self._repeat)

    def _repeat(self) -> None:
        if self._device and self._repeating:
            self._device.repeat(self._repeating)
            self._repeat_in(REPEAT_EVERY)
