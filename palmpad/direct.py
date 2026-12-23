"""Direct, encrypted connection from a page on another website to this laptop.

Browsers refuse plain connections from an https page to a laptop, and warn about
self-made certificates. WebRTC data channels avoid both: they are encrypted, and
the browser checks the laptop's certificate against a fingerprint instead of
asking a certificate authority. The QR code carries that fingerprint, so no
server on the internet is involved in connecting.

Normally both sides of a WebRTC connection exchange descriptions first. Here the
phone writes the laptop's description itself (see web/link.js), which works
because the laptop's side never changes:

* ICE: the laptop is an "ICE-lite" agent with one fixed UDP port. It only answers
  the phone's checks. Their password comes from the pairing key, so a stranger
  gets no reply at all.
* DTLS: the laptop is always the server, with a permanent certificate. The phone's
  certificate is unknown and not checked; the phone proves itself with the pairing
  key in its first message, inside the encrypted channel.

DTLS and SCTP themselves come from aiortc. This file uses some of its internals,
which is why requirements.txt pins the version.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable

from aioice import stun
from aiortc import (
    RTCCertificate,
    RTCDataChannel,
    RTCDtlsFingerprint,
    RTCDtlsParameters,
    RTCDtlsTransport,
    RTCSctpCapabilities,
    RTCSctpTransport,
)
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

log = logging.getLogger("palmpad")

ICE_NAME = "palmpad"
SCTP_PORT = 5000  # the value browsers expect; it is inside the encrypted tunnel
MAX_LINKS = 8
HANDSHAKE_TIMEOUT = 10.0
IDLE_TIMEOUT = 30.0  # browsers repeat their checks every few seconds

Address = tuple[str, int]


def ice_password(key: str) -> str:
    """Must match icePassword() in web/link.js."""
    return hashlib.sha256(f"palmpad-ice:{key}".encode()).hexdigest()


def load_certificate(pem: bytes) -> RTCCertificate:
    return RTCCertificate(
        key=serialization.load_pem_private_key(pem, None),
        cert=x509.load_pem_x509_certificate(pem),
    )


def fingerprint(pem: bytes) -> str:
    digest = x509.load_pem_x509_certificate(pem).fingerprint(hashes.SHA256())
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


class _Dtls(RTCDtlsTransport):
    """DTLS without the parts that need a description of the phone or media."""

    def _validate_peer_identity(self, remoteParameters: RTCDtlsParameters) -> None:
        pass

    def _setup_srtp(self) -> None:
        pass


class DirectLink:
    """One phone's connection. Also stands in for aiortc's ICE transport."""

    role = "controlled"
    state = "completed"

    def __init__(self, endpoint: DirectEndpoint, name: str, certificate: RTCCertificate) -> None:
        self._endpoint = endpoint
        self._name = name
        self._address: Address | None = None
        self._incoming: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=512)
        self._dtls = _Dtls(self, [certificate])  # type: ignore[arg-type]
        self._sctp: RTCSctpTransport | None = None
        self._control: RTCDataChannel | None = None
        self._messages: asyncio.Queue[str | bytes | None] = asyncio.Queue()
        self._closed = False
        self.last_seen = time.monotonic()

    # What the rest of PalmPad uses

    @property
    def remote(self) -> str:
        return self._address[0] if self._address else "?"

    async def receive(self) -> str | bytes | None:
        """The next message, or None once the phone is gone."""
        return await self._messages.get()

    async def send_json(self, message: dict) -> None:
        if self._closed or self._control is None or self._control.readyState != "open":
            raise ConnectionError("phone is gone")
        self._control.send(json.dumps(message))

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._messages.put_nowait(None)
        self._endpoint.forget(self._name)
        try:
            if self._sctp:
                await self._sctp.stop()
            await self._dtls.stop()
        except (ConnectionError, OSError):
            pass
        self._wake_reader()

    # Called by the endpoint

    def datagram(self, data: bytes, address: Address) -> None:
        self._address = address
        if not self._incoming.full():
            self._incoming.put_nowait(data)

    async def handshake(self) -> None:
        self._dtls._set_role("server")
        unused = RTCDtlsParameters(fingerprints=[RTCDtlsFingerprint("sha-256", "")])
        await self._dtls.start(unused)
        if self._dtls.state != "connected":
            raise ConnectionError("encryption handshake failed")
        self._dtls.on("statechange", self._on_dtls_state)
        self._sctp = RTCSctpTransport(self._dtls, SCTP_PORT)
        self._sctp.on("datachannel", self._on_channel)
        await self._sctp.start(RTCSctpCapabilities(maxMessageSize=65536), SCTP_PORT)

    def _on_channel(self, channel: RTCDataChannel) -> None:
        if channel.label == "control":
            self._control = channel
            channel.on("close", lambda: self._messages.put_nowait(None))
        channel.on("message", self._messages.put_nowait)

    def _on_dtls_state(self) -> None:
        if self._dtls.state in ("closed", "failed"):
            self._messages.put_nowait(None)

    # Called by aiortc, as if this were its RTCIceTransport

    async def _recv(self) -> bytes:
        data = await self._incoming.get()
        if data is None:
            raise ConnectionError("closed")
        return data

    async def _send(self, data: bytes) -> None:
        if self._address:
            self._endpoint.send(data, self._address)

    def _wake_reader(self) -> None:
        while self._incoming.full():
            self._incoming.get_nowait()
        self._incoming.put_nowait(None)


class DirectEndpoint(asyncio.DatagramProtocol):
    """The UDP port that every directly connected phone talks to."""

    def __init__(
        self, key: str, certificate: RTCCertificate, serve: Callable[[DirectLink], Awaitable[None]]
    ) -> None:
        self._password = ice_password(key).encode()
        self._certificate = certificate
        self._serve = serve
        self._transport: asyncio.DatagramTransport | None = None
        self._links: dict[str, DirectLink] = {}
        self._names: dict[Address, str] = {}  # which phone uses which address
        self._tasks: set[asyncio.Task[None]] = set()

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        assert isinstance(transport, asyncio.DatagramTransport)
        self._transport = transport

    def send(self, data: bytes, address: Address) -> None:
        if self._transport and not self._transport.is_closing():
            self._transport.sendto(data, address)

    def datagram_received(self, data: bytes, addr: Address) -> None:
        if not data:
            return
        if data[0] < 4:
            self._check(data, addr)
        elif 20 <= data[0] <= 63:
            link = self._links.get(self._names.get(addr, ""))
            if link:
                link.datagram(data, addr)

    def _check(self, data: bytes, addr: Address) -> None:
        """Answer an ICE connectivity check, if it proves knowledge of the key."""
        try:
            request = stun.parse_message(data)
            if (
                request.message_method != stun.Method.BINDING
                or request.message_class != stun.Class.REQUEST
                or not request.check_message_integrity(self._password)
            ):
                return
            ours, _, name = request.attributes.get("USERNAME", "").partition(":")
        except ValueError:
            return
        if ours != ICE_NAME or not name:
            return

        link = self._links.get(name)
        if link is None:
            self._drop_idle()
            if len(self._links) >= MAX_LINKS:
                return
            link = self._links[name] = DirectLink(self, name, self._certificate)
            task = asyncio.get_running_loop().create_task(self._run(link))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        link.last_seen = time.monotonic()
        self._names[addr] = name

        response = stun.Message(
            message_method=stun.Method.BINDING,
            message_class=stun.Class.RESPONSE,
            transaction_id=request.transaction_id,
        )
        response.attributes["XOR-MAPPED-ADDRESS"] = addr
        response.add_message_integrity(self._password)
        response.add_fingerprint()
        self.send(bytes(response), addr)

    async def _run(self, link: DirectLink) -> None:
        try:
            await asyncio.wait_for(link.handshake(), HANDSHAKE_TIMEOUT)
            await self._serve(link)
        except (TimeoutError, ConnectionError):
            pass
        except Exception:
            log.exception("Direct connection failed")
        finally:
            await link.close()

    def forget(self, name: str) -> None:
        self._links.pop(name, None)
        self._names = {a: n for a, n in self._names.items() if n != name}

    def _drop_idle(self) -> None:
        limit = time.monotonic() - IDLE_TIMEOUT
        for link in [x for x in self._links.values() if x.last_seen < limit]:
            task = asyncio.get_running_loop().create_task(link.close())
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def stop(self) -> None:
        for link in list(self._links.values()):
            await link.close()
        if self._transport:
            self._transport.close()
