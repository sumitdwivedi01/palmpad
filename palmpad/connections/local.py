"""The phone page served by the laptop itself, for use without internet (--local)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from . import Phone

WEB_DIR = Path(__file__).parent.parent / "web"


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


def page_app(serve: Callable[[Phone], Awaitable[None]]) -> web.Application:
    async def index(_: web.Request) -> web.FileResponse:
        return web.FileResponse(WEB_DIR / "index.html")

    async def websocket(request: web.Request) -> web.WebSocketResponse:
        # Another website open on the phone must not be able to talk to us.
        origin = request.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text="wrong origin")
        ws = web.WebSocketResponse(max_msg_size=16384, compress=False)
        await ws.prepare(request)
        await serve(SocketPhone(ws, request.remote))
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
