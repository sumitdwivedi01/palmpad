"""Runs the phone page against recording devices, so nothing on this laptop moves.

    python -m tests.dev_server

http://localhost:47802/#dev uses the WebSocket connection. /pairing gives the part
after "#" that makes the same page connect directly instead."""

import asyncio
import tempfile
from pathlib import Path

from aiohttp import web

from palmpad import config
from palmpad.direct import DirectEndpoint, fingerprint, load_certificate
from palmpad.server import Laptop, page_app
from tests.fake_kernel import FakeKernel, FakeKeyboard

PORT = 47802
KEY = "dev"
pads: list[FakeKernel] = []
keyboards: list[FakeKeyboard] = []


def make_pad(max_x, max_y):
    pads.append(FakeKernel(max_x, max_y))
    return pads[-1]


def make_keyboard():
    keyboards.append(FakeKeyboard())
    return keyboards[-1]


async def recorded(_):
    return web.json_response(
        {
            "pads": [
                {"size": [p.max_x, p.max_y], "closed": p.closed,
                 "frames": [[t / 1e6, f, sorted(k)] for t, f, k in p.frames[-400:]]}
                for p in pads
            ],
            "text": "".join(k.text for k in keyboards),
            "keys": [event for k in keyboards for event in k.log][-200:],
        }
    )


if __name__ == "__main__":
    config.CONFIG_DIR = Path(tempfile.mkdtemp(prefix="palmpad-dev-"))
    pem = config.identity()
    laptop = Laptop(KEY, make_pad, make_keyboard)
    app = web.Application()
    app.router.add_get("/recorded", recorded)
    app.router.add_get(
        "/pairing",
        lambda _: _text(f"k={KEY}&f={fingerprint(pem)}&a={config.local_addresses()[0]}&p={PORT}&n=x"),
    )
    page = page_app(laptop)

    async def start(_):
        await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: DirectEndpoint(KEY, load_certificate(pem), laptop.serve),
            local_addr=("0.0.0.0", PORT),
        )

    async def _text(text):
        return web.Response(text=text)

    app.on_startup.append(start)
    app.add_subapp("/app/", page)
    web.run_app(app, host="127.0.0.1", port=PORT)
