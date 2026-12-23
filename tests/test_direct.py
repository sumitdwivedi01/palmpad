"""Connects the way link.js does, using aiortc in place of a browser."""

import asyncio
import base64
import json

import pytest
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription

from palmpad import config
from palmpad.direct import DirectEndpoint, fingerprint, ice_password, load_certificate
from palmpad.protocol import VERSION, Contact, Frame, encode_frame
from palmpad.server import Laptop

from .fake_kernel import FakeKernel, FakeKeyboard

KEY = "correct-horse-battery-staple"


class Setup:
    def __init__(self):
        self.pads, self.keyboards = [], []


@pytest.fixture
async def laptop(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    setup = Setup()

    def pad(x, y):
        setup.pads.append(FakeKernel(x, y))
        return setup.pads[-1]

    def keyboard():
        setup.keyboards.append(FakeKeyboard())
        return setup.keyboards[-1]

    setup.pem = config.identity()
    laptop = Laptop(KEY, pad, keyboard)
    transport, endpoint = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: DirectEndpoint(KEY, load_certificate(setup.pem), laptop.serve),
        local_addr=("0.0.0.0", 0),
    )
    setup.port = transport.get_extra_info("sockname")[1]
    setup.endpoint = endpoint
    yield setup
    await laptop.stop()
    await endpoint.stop()


class Browser:
    def __init__(self, setup, key=KEY, print_=None):
        self.setup, self.key = setup, key
        self.print = print_ or fingerprint(setup.pem)
        self.peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        self.control = self.peer.createDataChannel("control")
        self.touch = self.peer.createDataChannel("touch", ordered=False, maxRetransmits=0)
        self.messages = asyncio.Queue()
        self.control.on("message", lambda m: self.messages.put_nowait(json.loads(m)))
        self.opened = asyncio.Event()
        self.control.on("open", self.opened.set)

    async def connect(self, timeout=5):
        await self.peer.setLocalDescription(await self.peer.createOffer())
        digest = base64.urlsafe_b64decode(self.print + "=")
        address = config.local_addresses()[0]
        await self.peer.setRemoteDescription(RTCSessionDescription(type="answer", sdp="\r\n".join([
            "v=0", "o=- 1 1 IN IP4 127.0.0.1", "s=-", "t=0 0", "a=ice-lite", "a=group:BUNDLE 0",
            "m=application 9 UDP/DTLS/SCTP webrtc-datachannel", "c=IN IP4 0.0.0.0", "a=mid:0",
            "a=ice-ufrag:palmpad", f"a=ice-pwd:{ice_password(self.key)}",
            f"a=fingerprint:sha-256 {digest.hex(':').upper()}", "a=setup:passive",
            "a=sctp-port:5000", "a=max-message-size:65536",
            f"a=candidate:1 1 udp 2130706431 {address} {self.setup.port} typ host",
            "a=end-of-candidates", "",
        ])))  # fmt: skip
        await asyncio.wait_for(self.opened.wait(), timeout)

    async def hello(self, **changes):
        self.control.send(json.dumps(
            {"t": "hello", "v": VERSION, "key": self.key, "w": 65, "h": 130, **changes}
        ))  # fmt: skip
        return await asyncio.wait_for(self.messages.get(), 5)


async def test_touch_and_typing(laptop):
    browser = Browser(laptop)
    await browser.connect()
    assert (await browser.hello())["t"] == "ready"
    browser.touch.send(encode_frame(Frame(10, 0, (Contact(0, 100, 200),), 1)))
    browser.control.send(json.dumps({"t": "text", "s": "hi", "b": 0}))
    await asyncio.sleep(0.2)
    assert laptop.pads[0].frames[-1][1] == {0: (100, 200)}
    assert laptop.keyboards[0].text == "hi"

    await browser.peer.close()
    await asyncio.sleep(0.6)
    assert not laptop.pads[0].fingers
    assert not laptop.endpoint._links


async def test_wrong_key_gets_no_answer_at_all(laptop):
    browser = Browser(laptop, key="guess")
    with pytest.raises(TimeoutError):
        await browser.connect(timeout=1.5)
    assert not laptop.endpoint._links and laptop.pads == []
    await browser.peer.close()


async def test_key_is_checked_again_inside_the_channel(laptop):
    browser = Browser(laptop)
    await browser.connect()
    assert await browser.hello(key="guess") == {"t": "bye", "why": "key"}
    assert laptop.pads == []
    await browser.peer.close()


async def test_phone_refuses_an_impostor(laptop):
    """Someone who learned the key but lacks the laptop's certificate."""
    impostor = base64.urlsafe_b64encode(bytes(32)).decode().rstrip("=")
    browser = Browser(laptop, print_=impostor)
    with pytest.raises(TimeoutError):
        await browser.connect(timeout=1.5)
    await browser.peer.close()


async def test_junk_is_ignored(laptop):
    for junk in (b"", b"\x00", b"\x00\x01" + bytes(18), b"\x16" * 40, b"\xff" * 1200):
        laptop.endpoint.datagram_received(junk, ("127.0.0.1", 9))
    assert not laptop.endpoint._links


def test_identity_is_permanent_and_private(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    first = config.identity()
    assert config.identity() == first
    assert (tmp_path / "identity.pem").stat().st_mode & 0o777 == 0o600
