"""Pairs with a phone and turns what it sends into touchpad and keyboard input."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging

from .connections import Phone
from .keyboard import Keyboard
from .network import local_name
from .pad import Pad
from .platforms import NotReady, Platform
from .protocol import VERSION, ProtocolError

log = logging.getLogger("palmpad")

HELLO_TIMEOUT = 5.0
SILENCE_TIMEOUT = 4.0  # the phone pings every second
DEVICE_LINGER = 10.0  # keep the virtual devices through short dropouts
SIZE_LIMITS_MM = (20, 700)


class Laptop:
    """Everything a phone can control. One phone at a time."""

    def __init__(self, key: str, platform: Platform) -> None:
        self._key = key
        self._system = platform.name
        self.pad = Pad(platform.open_touchpad)
        self.keyboard = Keyboard(platform.open_keyboard)
        self._active: Phone | None = None
        self._linger_timer: asyncio.TimerHandle | None = None

    async def serve(self, phone: Phone) -> None:
        """Handle one phone from its first message until it leaves."""
        try:
            size = await self._handshake(phone)
            if size is None:
                return
            if self._active:
                previous, self._active = self._active, None
                self._let_go()
                await _dismiss(previous, "replaced")
            self._active = phone
            await self._control_from(phone, size)
        except ConnectionError:
            pass
        finally:
            if self._active is phone:
                self._active = None
                self._let_go()
                self._linger()
                log.info("Phone disconnected")
            await phone.close()

    async def stop(self) -> None:
        if self._active:
            await self._active.close()
        self._close_devices()

    async def _handshake(self, phone: Phone) -> tuple[float, float] | None:
        try:
            message = await asyncio.wait_for(phone.receive(), HELLO_TIMEOUT)
            hello = json.loads(message) if isinstance(message, str) else None
        except (TimeoutError, ValueError):
            hello = None
        if not isinstance(hello, dict) or hello.get("t") != "hello":
            await _dismiss(phone, "hello")
            return None

        if not hmac.compare_digest(str(hello.get("key", "")).encode(), self._key.encode()):
            log.warning("Rejected a phone with the wrong key from %s", phone.remote)
            await asyncio.sleep(1)  # slows down guessing
            await _dismiss(phone, "key")
            return None

        if hello.get("v") != VERSION:
            await _dismiss(phone, "version")
            return None
        size = _parse_size(hello)
        if size is None:
            await _dismiss(phone, "hello")
        return size

    async def _control_from(self, phone: Phone, size: tuple[float, float]) -> None:
        if self._linger_timer:
            self._linger_timer.cancel()
            self._linger_timer = None
        try:
            self.pad.open(*size)
            self.keyboard.open()
        except (OSError, NotReady) as error:
            log.error("Could not create the virtual touchpad and keyboard: %s", error)
            await _dismiss(phone, "touchpad")
            return
        self.pad.new_phone()
        log.info("Phone connected from %s", phone.remote)
        await phone.send_json({"t": "ready", "name": local_name(), "os": self._system})

        while True:
            try:
                message = await asyncio.wait_for(phone.receive(), SILENCE_TIMEOUT)
            except TimeoutError:
                log.info("Phone went silent")
                return
            # A replaced phone may still have messages queued.
            if message is None or self._active is not phone:
                return
            if isinstance(message, bytes):
                try:
                    self.pad.frame(message)
                except ProtocolError as error:
                    log.warning("Ignored a bad frame: %s", error)
            else:
                await self._handle(phone, message)

    async def _handle(self, phone: Phone, text: str) -> None:
        try:
            message = json.loads(text)
        except ValueError:
            return
        match message:
            case {"t": "ping"}:
                await phone.send_json({"t": "pong", "c": message.get("c")})
            case {"t": "key", "k": str(name), "d": bool(down)}:
                self.keyboard.key(name, down)
            case {"t": "text", "s": str(typed), "b": int(backspaces)}:
                self.keyboard.text(typed, max(0, backspaces))
            case {"t": "size"}:
                size = _parse_size(message)
                if size:
                    self.pad.let_go()
                    self.pad.open(*size)

    def _let_go(self) -> None:
        self.pad.let_go()
        self.keyboard.let_go()

    def _linger(self) -> None:
        """No phone is connected: remove the devices unless one comes back soon."""
        loop = asyncio.get_running_loop()
        self._linger_timer = loop.call_later(DEVICE_LINGER, self._close_devices)

    def _close_devices(self) -> None:
        if self._linger_timer:
            self._linger_timer.cancel()
            self._linger_timer = None
        self.pad.close()
        self.keyboard.close()


async def _dismiss(phone: Phone, why: str) -> None:
    """Tell the phone why it is being disconnected."""
    try:
        await phone.send_json({"t": "bye", "why": why})
        await asyncio.sleep(0.2)  # let it arrive before the connection goes
    except ConnectionError:
        pass
    await phone.close()


def _parse_size(message: dict) -> tuple[float, float] | None:
    low, high = SIZE_LIMITS_MM
    width, height = message.get("w"), message.get("h")
    for value in (width, height):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if not low <= value <= high:
            return None
    return float(width), float(height)
