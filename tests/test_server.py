import asyncio

import pytest
from aiohttp import WSMsgType, WSServerHandshakeError

from palmpad import server as server_module
from palmpad.protocol import Contact, Frame, encode_frame
from palmpad.server import CLOSE_BAD_HELLO, CLOSE_BAD_KEY, CLOSE_REPLACED, PalmPadServer
from palmpad.touchpad import BTN_LEFT

from .fake_kernel import FakeKernel

KEY = "correct-horse-battery-staple"
HELLO = {"t": "hello", "key": KEY, "w": 65, "h": 130}


@pytest.fixture
def kernels():
    return []


@pytest.fixture
async def client(kernels, aiohttp_client):
    def make_sink(max_x, max_y):
        kernels.append(FakeKernel(max_x, max_y))
        return kernels[-1]

    return await aiohttp_client(PalmPadServer(KEY, make_sink).app())


@pytest.fixture
async def aiohttp_client():
    from aiohttp.test_utils import TestClient, TestServer

    clients = []

    async def make(app):
        client = TestClient(TestServer(app))
        await client.start_server()
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.close()


async def pair(client, **changes):
    ws = await client.ws_connect("/ws")
    await ws.send_json({**HELLO, **changes})
    return ws


async def settle():
    await asyncio.sleep(0.05)


async def test_page_is_served(client):
    response = await client.get("/")
    assert response.status == 200
    assert "Palm rest" in await response.text()
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    for name in ("app.js", "contacts.js", "style.css", "icon.svg"):
        assert (await client.get(f"/static/{name}")).status == 200


async def test_static_files_stay_inside_the_web_folder(client):
    assert (await client.get("/static/..%2Fconfig.py")).status in (403, 404)


async def test_touches_reach_the_touchpad(client, kernels):
    ws = await pair(client)
    assert (await ws.receive_json())["t"] == "ready"
    await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 100, 200),))))
    await settle()
    assert (kernels[0].max_x, kernels[0].max_y) == (2600, 5200)
    assert kernels[0].frames[-1][1] == {0: (100, 200)}


async def test_wrong_key_gets_nothing(client, kernels):
    ws = await pair(client, key="guess")
    message = await ws.receive()
    assert message.type is WSMsgType.CLOSE and message.data == CLOSE_BAD_KEY
    assert kernels == []


async def test_frames_before_pairing_are_refused(client, kernels):
    ws = await client.ws_connect("/ws")
    await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 1, 1),))))
    assert (await ws.receive()).data == CLOSE_BAD_HELLO
    assert kernels == []


@pytest.mark.parametrize("size", [{"w": 1}, {"h": 9999}, {"w": "65"}, {"w": True}, {"h": None}])
async def test_silly_sizes_are_refused(client, kernels, size):
    ws = await pair(client, **size)
    assert (await ws.receive()).data == CLOSE_BAD_HELLO
    assert kernels == []


async def test_other_websites_cannot_connect(client):
    with pytest.raises(WSServerHandshakeError) as error:
        await client.ws_connect("/ws", headers={"Origin": "https://evil.example"})
    assert error.value.status == 403


async def test_second_phone_takes_over(client, kernels):
    first = await pair(client)
    await first.receive_json()
    await first.send_bytes(encode_frame(Frame(10, 1, (Contact(0, 5, 5),))))
    await settle()
    second = await pair(client)
    assert (await second.receive_json())["t"] == "ready"
    assert (await first.receive()).data == CLOSE_REPLACED
    await settle()
    assert BTN_LEFT not in kernels[0].keys, "the first phone's drag must end"
    await second.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 9, 9),))))
    await settle()
    assert (9, 9) in kernels[-1].frames[-1][1].values()


async def test_disconnect_lets_go(client, kernels):
    ws = await pair(client)
    await ws.receive_json()
    await ws.send_bytes(encode_frame(Frame(10, 1, (Contact(0, 5, 5),))))
    await settle()
    assert kernels[0].fingers
    await ws.close()
    await asyncio.sleep(0.3)
    assert not kernels[0].fingers and not kernels[0].keys


async def test_silent_phone_is_dropped(client, kernels, monkeypatch):
    monkeypatch.setattr(server_module, "SILENCE_TIMEOUT", 0.2)
    ws = await pair(client)
    await ws.receive_json()
    await ws.send_bytes(encode_frame(Frame(10, 1, (Contact(0, 5, 5),))))
    await asyncio.sleep(0.7)
    assert not kernels[0].fingers and not kernels[0].keys


async def test_reconnect_reuses_the_device_and_rotation_replaces_it(client, kernels):
    ws = await pair(client)
    await ws.receive_json()
    await ws.close()
    ws = await pair(client)
    await ws.receive_json()
    assert len(kernels) == 1
    await ws.send_json({"t": "resize", "w": 130, "h": 65})
    await settle()
    assert len(kernels) == 2 and kernels[0].closed
    assert kernels[1].max_x == 5200


async def test_garbage_does_not_end_the_session(client):
    ws = await pair(client)
    await ws.receive_json()
    for junk in ("[]", "nope", '{"t":"resize","w":-1}', "7"):
        await ws.send_str(junk)
    await ws.send_bytes(b"\xff" * 30)
    await ws.send_json({"t": "ping", "c": 12.5})
    assert await ws.receive_json() == {"t": "pong", "c": 12.5}
