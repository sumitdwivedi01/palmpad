import asyncio

import pytest
from aiohttp import WSMsgType, WSServerHandshakeError

from palmpad import laptop as laptop_module
from palmpad.connections.local import WEB_DIR, page_app
from palmpad.laptop import Laptop
from palmpad.protocol import VERSION, Contact, Frame, encode_frame

KEY = "correct-horse-battery-staple"
HELLO = {"t": "hello", "v": VERSION, "key": KEY, "w": 65, "h": 130}


@pytest.fixture
async def client(platform, aiohttp_client):
    laptop = Laptop(KEY, platform)
    yield await aiohttp_client(page_app(laptop.serve))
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
    assert (await client.get("/..%2Fstore.py")).status in (403, 404)


async def test_touches_reach_the_touchpad(client, platform):
    ws = await pair(client)
    ready = await ws.receive_json()
    assert (ready["t"], ready["os"]) == ("ready", platform.name)
    await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 100, 200),))))
    await settle()
    assert platform.pads[0].size == (2600, 5200)
    assert platform.pads[0].fingers == {0: (100, 200)}


async def test_wrong_key_gets_nothing(client, platform):
    ws = await pair(client, key="guess")
    assert await why(ws) == "key"
    assert platform.pads == []


async def test_frames_before_pairing_are_refused(client, platform):
    ws = await client.ws_connect("/ws")
    await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 1, 1),))))
    assert await why(ws) == "hello"
    assert platform.pads == []


@pytest.mark.parametrize("size", [{"w": 1}, {"h": 9999}, {"w": "65"}, {"w": True}, {"h": None}])
async def test_silly_sizes_are_refused(client, platform, size):
    ws = await pair(client, **size)
    assert await why(ws) == "hello"
    assert platform.pads == []


async def test_other_websites_cannot_connect(client):
    with pytest.raises(WSServerHandshakeError) as error:
        await client.ws_connect("/ws", headers={"Origin": "https://evil.example"})
    assert error.value.status == 403


async def test_second_phone_takes_over(client, platform):
    first = await pair(client)
    await first.receive_json()
    await first.send_bytes(encode_frame(Frame(10, 1, (Contact(0, 5, 5),))))
    await settle()
    second = await pair(client)
    assert (await second.receive_json())["t"] == "ready"
    assert await why(first) == "replaced"
    await settle()
    assert not platform.pads[0].buttons, "the first phone's drag must end"
    await second.send_bytes(encode_frame(Frame(10, 0, (Contact(0, 9, 9),))))
    await settle()
    assert platform.pads[-1].fingers == {0: (9, 9)}


async def test_disconnect_lets_go(client, platform):
    ws = await pair(client)
    await ws.receive_json()
    await ws.send_bytes(encode_frame(Frame(10, 1, (Contact(0, 5, 5),))))
    await settle()
    assert platform.pads[0].fingers
    await ws.close()
    await asyncio.sleep(0.3)
    assert not platform.pads[0].fingers and not platform.pads[0].buttons


async def test_silent_phone_is_dropped(client, platform, monkeypatch):
    monkeypatch.setattr(laptop_module, "SILENCE_TIMEOUT", 0.2)
    ws = await pair(client)
    await ws.receive_json()
    await ws.send_bytes(encode_frame(Frame(10, 1, (Contact(0, 5, 5),))))
    await asyncio.sleep(0.7)
    assert not platform.pads[0].fingers and not platform.pads[0].buttons


async def test_reconnect_reuses_the_device_and_rotation_replaces_it(client, platform):
    ws = await pair(client)
    await ws.receive_json()
    await ws.close()
    ws = await pair(client)
    await ws.receive_json()
    assert len(platform.pads) == 1
    await ws.send_json({"t": "size", "w": 130, "h": 65})
    await settle()
    assert len(platform.pads) == 2 and platform.pads[0].closed
    assert platform.pads[1].size == (5200, 2600)


async def test_garbage_does_not_end_the_session(client):
    ws = await pair(client)
    await ws.receive_json()
    for junk in (
        "[]",
        "nope",
        '{"t":"size","w":-1}',
        "7",
        '{"t":"key"}',
        '{"t":"key","k":"Power","d":true}',
    ):
        await ws.send_str(junk)
    await ws.send_bytes(b"\xff" * 30)
    await ws.send_json({"t": "ping", "c": 12.5})
    assert await ws.receive_json() == {"t": "pong", "c": 12.5}


async def test_outdated_page_is_told(client, platform):
    ws = await pair(client, v=1)
    assert await why(ws) == "version"
    assert platform.pads == []


async def test_late_and_repeated_frames_are_ignored(client, platform):
    ws = await pair(client)
    await ws.receive_json()
    for sequence, x in ((65535, 10), (0, 20), (0, 20), (65535, 10), (1, 30)):
        await ws.send_bytes(encode_frame(Frame(10, 0, (Contact(0, x, 5),), sequence)))
    await settle()
    assert [f[1][0][0] for f in platform.pads[0].frames] == [10, 20, 30]


async def test_keys_and_text_reach_the_keyboard(client, platform):
    ws = await pair(client)
    await ws.receive_json()
    for name, down in (
        ("ControlLeft", True),
        ("KeyC", True),
        ("KeyC", False),
        ("ControlLeft", False),
    ):
        await ws.send_json({"t": "key", "k": name, "d": down})
    await ws.send_json({"t": "text", "s": "Helo", "b": 0})
    await ws.send_json({"t": "text", "s": "lo", "b": 1})
    await asyncio.sleep(0.3)
    assert platform.keyboards[0].log[:4] == [
        ("ControlLeft", True), ("KeyC", True), ("KeyC", False), ("ControlLeft", False)
    ]  # fmt: skip
    assert platform.keyboards[0].text == "Hello"


async def test_disconnect_releases_held_keys_and_stops_typing(client, platform):
    ws = await pair(client)
    await ws.receive_json()
    await ws.send_json({"t": "key", "k": "AltLeft", "d": True})
    await ws.send_json({"t": "text", "s": "x" * 1000, "b": 0})
    await settle()
    await ws.close()
    await settle()
    assert not platform.keyboards[0].held
    typed = len(platform.keyboards[0].log)
    await asyncio.sleep(0.1)
    assert len(platform.keyboards[0].log) == typed
