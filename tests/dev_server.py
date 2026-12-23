"""Runs the phone page against recording devices, so nothing on this laptop moves.

    python -m tests.dev_server [linux|windows|macos]

http://localhost:47802/app/#dev uses the WebSocket connection. /pairing gives the part
after "#" that makes the same page connect directly instead. /recorded shows what the
laptop was told. The argument is the system the phone believes it controls.
"""

import asyncio
import sys
import tempfile
from pathlib import Path

from aiohttp import web

from palmpad.connections.direct import DirectEndpoint, fingerprint, load_certificate
from palmpad.connections.local import page_app
from palmpad.laptop import Laptop
from palmpad.network import local_addresses
from palmpad.store import Store
from tests.fakes import FakePlatform

PORT = 47802
KEY = "dev"


def main():
    platform = FakePlatform()
    platform.name = sys.argv[1] if len(sys.argv) > 1 else "linux"
    laptop = Laptop(KEY, platform)
    pem = Store(Path(tempfile.mkdtemp(prefix="palmpad-dev-"))).identity()

    async def recorded(_):
        return web.json_response(
            {
                "pads": [
                    {
                        "size": pad.size,
                        "closed": pad.closed,
                        "frames": [
                            {"ms": time_ns / 1e6, "fingers": fingers, "buttons": buttons}
                            for time_ns, fingers, buttons in pad.frames[-400:]
                        ],
                    }
                    for pad in platform.pads
                ],
                "text": "".join(keyboard.text for keyboard in platform.keyboards),
                "keys": [change for k in platform.keyboards for change in k.log][-200:],
            }
        )

    async def pairing(_):
        address = local_addresses()[0]
        return web.Response(text=f"k={KEY}&f={fingerprint(pem)}&a={address}&p={PORT}&n=x")

    async def listen(_):
        await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: DirectEndpoint(KEY, load_certificate(pem), laptop.serve),
            local_addr=("0.0.0.0", PORT),
        )

    app = web.Application()
    app.on_startup.append(listen)
    app.router.add_get("/recorded", recorded)
    app.router.add_get("/pairing", pairing)
    app.add_subapp("/app/", page_app(laptop.serve))
    web.run_app(app, host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
