import asyncio

import pytest
from aiohttp import WSMsgType, WSServerHandshakeError

from palmpad import server as server_module
from palmpad.protocol import VERSION, Contact, Frame, encode_frame
from palmpad.server import WEB_DIR, Laptop, page_app
from palmpad.touchpad import BTN_LEFT

from .fake_kernel import FakeKernel, FakeKeyboard

KEY = "correct-horse-battery-staple"
HELLO = {"t": "hello", "v": VERSION, "key": KEY, "w": 65, "h": 130}


@pytest.fixture
def kernels():
    return []


@pytest.fixture
def keyboards():
    return []


@pytest.fixture
async def client(kernels, keyboards, aiohttp_client):
    def make_sink(max_x, max_y):
        kernels.append(FakeKernel(max_x, max_y))
        return kernels[-1]

    def make_keyboard():
        keyboards.append(FakeKeyboard())
        return keyboards[-1]

    laptop = Laptop(KEY, make_sink, make_keyboard)
    yield await aiohttp_client(page_app(laptop))
    await laptop.stop()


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


async def why(ws):
    message = await ws.receive_json()
    assert message["t"] == "bye"
    assert (await ws.receive()).type is WSMsgType.CLOSE
    return message["why"]


async def settle():
    await asyncio.sleep(0.05)


async def test_page_is_served(client):
    response = await client.get("/")
    assert response.status == 200
    assert "Palm rest" in await response.text()
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    for file in WEB_DIR.iterdir():
        assert (await client.get(f"/{file.name}")).status == 200


def test_offline_copy_has_every_file():
    listed = (WEB_DIR / "sw.js").read_text().split("FILES = [")[1].split("]")[0]
    names = {part.strip().strip('"') for part in listed.split(",")} - {""}
    assert names == {f.name for f in WEB_DIR.iterdir()} - {"index.html", "sw.js"} | {"./"}


async def test_static_files_stay_inside_the_web_folder(client):
    assert (await client.get("/..%2Fconfig.py")).status in (403, 404)


async def test_touches_reach_the_touchpad(client, kernels):
    ws = await pair(client)
    assert (await ws.receive_json())["t"] == "ready"
    await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 100, 200),))))
    await settle()
    assert (kernels[0].max_x, kernels[0].max_y) == (2600, 5200)
    assert kernels[0].frames[-1][1] == {0: (100, 200)}


async def test_wrong_key_gets_nothing(client, kernels):
    ws = await pair(client, key="guess")
    assert await why(ws) == "key"
    assert kernels == []


async def test_frames_before_pairing_are_refused(client, kernels):
    ws = await client.ws_connect("/ws")
    await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 1, 1),))))
    assert await why(ws) == "hello"
    assert kernels == []


@pytest.mark.parametrize("size", [{"w": 1}, {"h": 9999}, {"w": "65"}, {"w": True}, {"h": None}])
async def test_silly_sizes_are_refused(client, kernels, size):
    ws = await pair(client, **size)
    assert await why(ws) == "hello"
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
    assert await why(first) == "replaced"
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
    await ws.send_json({"t": "size", "w": 130, "h": 65})
    await settle()
    assert len(kernels) == 2 and kernels[0].closed
    assert kernels[1].max_x == 5200


async def test_garbage_does_not_end_the_session(client):
    ws = await pair(client)
    await ws.receive_json()
    for junk in ("[]", "nope", '{"t":"size","w":-1}', "7", '{"t":"key"}', '{"t":"key","k":"Power","d":true}'):
        await ws.send_str(junk)
    await ws.send_bytes(b"\xff" * 30)
    await ws.send_json({"t": "ping", "c": 12.5})
    assert await ws.receive_json() == {"t": "pong", "c": 12.5}


async def test_outdated_page_is_told(client, kernels):
    ws = await pair(client, v=1)
    assert await why(ws) == "version"
    assert kernels == []


async def test_late_and_repeated_frames_are_ignored(client, kernels):
    ws = await pair(client)
    await ws.receive_json()
    for sequence, x in ((65535, 10), (0, 20), (0, 20), (65535, 10), (1, 30)):
        await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, x, 5),), sequence)))
    await settle()
    assert [f[1][0][0] for f in kernels[0].frames] == [10, 20, 30]


async def test_keys_and_text_reach_the_keyboard(client, keyboards):
    ws = await pair(client)
    await ws.receive_json()
    for name, down in (("ControlLeft", True), ("KeyC", True), ("KeyC", False), ("ControlLeft", False)):
        await ws.send_json({"t": "key", "k": name, "d": down})
    await ws.send_json({"t": "text", "s": "Helo", "b": 0})
    await ws.send_json({"t": "text", "s": "lo", "b": 1})
    await asyncio.sleep(0.3)
    assert keyboards[0].log[:4] == [
        ("ControlLeft", True), ("KeyC", True), ("KeyC", False), ("ControlLeft", False)
    ]  # fmt: skip
    assert keyboards[0].text == "Hello"


async def test_disconnect_releases_held_keys_and_stops_typing(client, keyboards):
    ws = await pair(client)
    await ws.receive_json()
    await ws.send_json({"t": "key", "k": "AltLeft", "d": True})
    await ws.send_json({"t": "text", "s": "x" * 1000, "b": 0})
    await settle()
    await ws.close()
    await settle()
    assert not keyboards[0].held
    typed = len(keyboards[0].log)
    await asyncio.sleep(0.1)
    assert len(keyboards[0].log) == typed
