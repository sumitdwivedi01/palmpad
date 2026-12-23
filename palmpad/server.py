"""Serves the phone page and turns its touch stream into touchpad input."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import WSCloseCode, WSMsgType, web

from .clock import ClockMapper
from .protocol import UNITS_PER_MM, ProtocolError, decode_frame
from .touchpad import Sink, Touchpad

log = logging.getLogger("palmpad")

WEB_DIR = Path(__file__).parent / "web"
HELLO_TIMEOUT = 5.0
SILENCE_TIMEOUT = 4.0  # the phone pings every second
DEVICE_LINGER = 10.0  # keep the virtual touchpad through short dropouts
SIZE_LIMITS_MM = (20, 400)

CLOSE_BAD_KEY = 4001
CLOSE_REPLACED = 4002
CLOSE_BAD_HELLO = 4003

SinkFactory = Callable[[int, int], Sink]


class Pad:
    """The virtual touchpad plus the clock and timers that belong to it."""

    def __init__(self, make_sink: SinkFactory) -> None:
        self._make_sink = make_sink
        self._sink: Sink | None = None
        self._touchpad: Touchpad | None = None
        self._clock = ClockMapper()
        self._release_timer: asyncio.TimerHandle | None = None
        self._linger_timer: asyncio.TimerHandle | None = None

    def open(self, width_mm: float, height_mm: float) -> None:
        if self._linger_timer:
            self._linger_timer.cancel()
            self._linger_timer = None
        self._clock.reset()
        max_x, max_y = round(width_mm * UNITS_PER_MM), round(height_mm * UNITS_PER_MM)
        if self._touchpad and (self._touchpad.max_x, self._touchpad.max_y) == (max_x, max_y):
            return
        self.close()
        self._sink = self._make_sink(max_x, max_y)
        self._touchpad = Touchpad(self._sink, max_x, max_y)

    def frame(self, data: bytes) -> None:
        if self._touchpad is None:
            return
        frame = decode_frame(data)
        self._touchpad.apply(frame, self._clock.map(frame.time, time.monotonic_ns()))
        self._schedule_release()

    def let_go(self) -> None:
        if self._touchpad:
            self._touchpad.release_all(time.monotonic_ns())
            self._schedule_release()

    def linger(self) -> None:
        """No phone is connected: remove the touchpad unless one comes back soon."""
        self.let_go()
        if self._linger_timer:
            self._linger_timer.cancel()
        self._linger_timer = asyncio.get_running_loop().call_later(DEVICE_LINGER, self.close)

    def close(self) -> None:
        for timer in (self._release_timer, self._linger_timer):
            if timer:
                timer.cancel()
        self._release_timer = self._linger_timer = None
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


class PalmPadServer:
    def __init__(self, key: str, make_sink: SinkFactory) -> None:
        self._key = key
        self.pad = Pad(make_sink)
        self._active: web.WebSocketResponse | None = None

    def app(self) -> web.Application:
        app = web.Application(middlewares=[_security_headers])
        app.router.add_get("/", _index)
        app.router.add_get("/ws", self._websocket)
        app.router.add_static("/static/", WEB_DIR)
        app.on_shutdown.append(self._shutdown)
        return app

    async def _shutdown(self, _: web.Application) -> None:
        if self._active:
            await self._active.close(code=WSCloseCode.GOING_AWAY)
        self.pad.close()

    async def _websocket(self, request: web.Request) -> web.WebSocketResponse:
        # Another website open on the phone must not be able to talk to us.
        origin = request.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text="wrong origin")

        ws = web.WebSocketResponse(max_msg_size=4096, compress=False)
        await ws.prepare(request)

        size = await self._handshake(ws, request.remote)
        if size is None:
            return ws

        if self._active and not self._active.closed:
            old, self._active = self._active, None
            self.pad.let_go()
            await old.close(code=CLOSE_REPLACED, message=b"another phone connected")
        self._active = ws

        try:
            self.pad.open(*size)
        except OSError as error:
            log.error("Could not create the virtual touchpad: %s", error)
            await ws.close(code=WSCloseCode.INTERNAL_ERROR, message=b"touchpad unavailable")
            self._active = None
            return ws

        log.info("Phone connected from %s (%.0f x %.0f mm)", request.remote, *size)
        try:
            await ws.send_json({"t": "ready"})
            await self._receive(ws)
        except ConnectionError:
            pass
        finally:
            if self._active is ws:
                self._active = None
                self.pad.linger()
                log.info("Phone disconnected")
            if not ws.closed:
                await ws.close()
        return ws

    async def _handshake(
        self, ws: web.WebSocketResponse, remote: str | None
    ) -> tuple[float, float] | None:
        try:
            message = await ws.receive(timeout=HELLO_TIMEOUT)
            hello = json.loads(message.data) if message.type is WSMsgType.TEXT else None
        except (TimeoutError, ValueError):
            hello = None
        if not isinstance(hello, dict) or hello.get("t") != "hello":
            await ws.close(code=CLOSE_BAD_HELLO, message=b"expected hello")
            return None

        if not hmac.compare_digest(str(hello.get("key", "")).encode(), self._key.encode()):
            log.warning("Rejected a phone with the wrong key from %s", remote)
            await asyncio.sleep(1)  # slows down guessing
            await ws.close(code=CLOSE_BAD_KEY, message=b"wrong key")
            return None

        size = _parse_size(hello)
        if size is None:
            await ws.close(code=CLOSE_BAD_HELLO, message=b"bad size")
        return size

    async def _receive(self, ws: web.WebSocketResponse) -> None:
        while True:
            try:
                message = await ws.receive(timeout=SILENCE_TIMEOUT)
            except TimeoutError:
                log.info("Phone went silent")
                return
            if message.type is WSMsgType.BINARY:
                # A replaced connection may still have frames queued.
                if self._active is not ws:
                    return
                try:
                    self.pad.frame(message.data)
                except ProtocolError as error:
                    log.warning("Ignored a bad frame: %s", error)
            elif message.type is WSMsgType.TEXT:
                await self._control(ws, message.data)
            else:
                return

    async def _control(self, ws: web.WebSocketResponse, text: str) -> None:
        try:
            message = json.loads(text)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        if message.get("t") == "ping":
            await ws.send_json({"t": "pong", "c": message.get("c")})
        elif message.get("t") == "resize" and self._active is ws:
            size = _parse_size(message)
            if size:
                self.pad.let_go()
                self.pad.open(*size)


def _parse_size(message: dict) -> tuple[float, float] | None:
    low, high = SIZE_LIMITS_MM
    width, height = message.get("w"), message.get("h")
    for value in (width, height):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if not low <= value <= high:
            return None
    return float(width), float(height)


async def _index(_: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB_DIR / "index.html")


@web.middleware
async def _security_headers(request: web.Request, handler) -> web.StreamResponse:
    response = await handler(request)
    if not response.prepared:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self' ws: wss:; frame-ancestors 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-cache"
    return response
