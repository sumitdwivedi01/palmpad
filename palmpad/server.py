"""Pairs with a phone and turns what it sends into touchpad and keyboard input."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import socket
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from .clock import ClockMapper
from .keyboard import Keyboard
from .protocol import UNITS_PER_MM, VERSION, ProtocolError, decode_frame, is_newer
from .touchpad import Sink, Touchpad

log = logging.getLogger("palmpad")

WEB_DIR = Path(__file__).parent / "web"
HELLO_TIMEOUT = 5.0
SILENCE_TIMEOUT = 4.0  # the phone pings every second
DEVICE_LINGER = 10.0  # keep the virtual devices through short dropouts
SIZE_LIMITS_MM = (20, 700)

TouchpadFactory = Callable[[int, int], Sink]
KeyboardFactory = Callable[[], Sink]


class Phone(Protocol):
    """A connected phone, whichever way it connected."""

    @property
    def remote(self) -> str: ...
    async def receive(self) -> str | bytes | None: ...
    async def send_json(self, message: dict) -> None: ...
    async def close(self) -> None: ...


class Pad:
    """The virtual touchpad plus the clock and timer that belong to it."""

    def __init__(self, make_sink: TouchpadFactory) -> None:
        self._make_sink = make_sink
        self._sink: Sink | None = None
        self._touchpad: Touchpad | None = None
        self._clock = ClockMapper()
        self._sequence: int | None = None
        self._release_timer: asyncio.TimerHandle | None = None

    def open(self, width_mm: float, height_mm: float) -> None:
        max_x, max_y = round(width_mm * UNITS_PER_MM), round(height_mm * UNITS_PER_MM)
        if self._touchpad and (self._touchpad.max_x, self._touchpad.max_y) == (max_x, max_y):
            return
        self.close()
        self._sink = self._make_sink(max_x, max_y)
        self._touchpad = Touchpad(self._sink, max_x, max_y)

    def new_phone(self) -> None:
        self._clock.reset()
        self._sequence = None

    def frame(self, data: bytes) -> None:
        frame = decode_frame(data)
        if self._touchpad is None or not is_newer(frame.sequence, self._sequence):
            return
        self._sequence = frame.sequence
        self._touchpad.apply(frame, self._clock.map(frame.time, time.monotonic_ns()))
        self._schedule_release()

    def let_go(self) -> None:
        if self._touchpad:
            self._touchpad.release_all(time.monotonic_ns())
            self._schedule_release()

    def close(self) -> None:
        if self._release_timer:
            self._release_timer.cancel()
            self._release_timer = None
        close = getattr(self._sink, "close", None)
        if close:
            close()
        self._sink = self._touchpad = None

    def _schedule_release(self) -> None:
        assert self._touchpad is not None
        due = self._touchpad.next_release_ns()
        if due is None or self._release_timer:
            return
        delay = max(0.0, (due - time.monotonic_ns()) / 1e9)
        self._release_timer = asyncio.get_running_loop().call_later(delay, self._release_due)

    def _release_due(self) -> None:
        self._release_timer = None
        if self._touchpad:
            self._touchpad.expire(time.monotonic_ns())
            self._schedule_release()


class Laptop:
    """Everything a phone can control. One phone at a time."""

    def __init__(self, key: str, touchpad: TouchpadFactory, keyboard: KeyboardFactory) -> None:
        self._key = key
        self.pad = Pad(touchpad)
        self.keyboard = Keyboard(keyboard)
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
        except (OSError, RuntimeError) as error:
            log.error("Could not create the virtual touchpad and keyboard: %s", error)
            await _dismiss(phone, "touchpad")
            return
        self.pad.new_phone()
        log.info("Phone connected from %s", phone.remote)
        await phone.send_json({"t": "ready", "name": socket.gethostname()})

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


# ------------------------------------------- the page, served by the laptop


class SocketPhone:
    """A phone that opened the page from this laptop and uses a WebSocket."""

    def __init__(self, ws: web.WebSocketResponse, remote: str | None) -> None:
        self._ws = ws
        self.remote = remote or "?"

    async def receive(self) -> str | bytes | None:
        message = await self._ws.receive()
        return message.data if message.type in (WSMsgType.TEXT, WSMsgType.BINARY) else None

    async def send_json(self, message: dict) -> None:
        await self._ws.send_json(message)

    async def close(self) -> None:
        if not self._ws.closed:
            await self._ws.close()


def page_app(laptop: Laptop) -> web.Application:
    async def index(_: web.Request) -> web.FileResponse:
        return web.FileResponse(WEB_DIR / "index.html")

    async def websocket(request: web.Request) -> web.WebSocketResponse:
        # Another website open on the phone must not be able to talk to us.
        origin = request.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text="wrong origin")
        ws = web.WebSocketResponse(max_msg_size=16384, compress=False)
        await ws.prepare(request)
        await laptop.serve(SocketPhone(ws, request.remote))
        return ws

    app = web.Application(middlewares=[_security_headers])
    app.router.add_get("/", index)
    app.router.add_get("/ws", websocket)
    app.router.add_static("/", WEB_DIR)
    return app


@web.middleware
async def _security_headers(request: web.Request, handler) -> web.StreamResponse:
    response = await handler(request)
    if not response.prepared:
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-cache"
    return response
