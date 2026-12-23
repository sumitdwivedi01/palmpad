"""Runs the phone page against a recording touchpad, so nothing on this laptop
moves. For working on the page: open http://127.0.0.1:47801/#dev"""

from aiohttp import web

from palmpad.server import PalmPadServer
from tests.fake_kernel import FakeKernel

kernels: list[FakeKernel] = []


def make_sink(max_x, max_y):
    kernels.append(FakeKernel(max_x, max_y))
    return kernels[-1]


async def recorded(_):
    return web.json_response(
        [
            {"size": [k.max_x, k.max_y], "closed": k.closed,
             "frames": [[t / 1e6, f, sorted(keys)] for t, f, keys in k.frames[-400:]]}
            for k in kernels
        ]
    )


if __name__ == "__main__":
    app = PalmPadServer("dev", make_sink).app()
    app.router.add_get("/recorded", recorded)
    web.run_app(app, host="127.0.0.1", port=47801)
