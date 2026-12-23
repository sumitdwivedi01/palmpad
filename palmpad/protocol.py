"""Wire format shared with web/app.js.

A touch frame is the *complete* list of fingers currently on the pad, so a
frame that is dropped or arrives late never leaves the two sides disagreeing.
Over a direct connection frames can arrive twice or out of order; `sequence`
tells which ones are old news.

    header   u8 type (1) | u8 count | u16 sequence | u32 time | u8 buttons
    contact  u8 id | u8 flags | u16 x | u16 y            (repeated `count` times)

All integers are little-endian. `time` is the phone's clock in 0.1 ms steps.
x and y are in 1/UNITS_PER_MM millimetres. Everything else is JSON:

    phone    {"t": "hello", "v": VERSION, "key": ..., "w": mm, "h": mm}   first message
             {"t": "size", "w": mm, "h": mm}
             {"t": "key", "k": "KeyA", "d": true}
             {"t": "text", "s": "typed text", "b": backspaces to send first}
             {"t": "ping", "c": anything}
    laptop   {"t": "ready", "name": ..., "os": "linux" | "windows" | "macos"}
             {"t": "pong", "c": the same}
             {"t": "bye", "why": "key" | "replaced" | "hello" | "version" | "touchpad"}
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

VERSION = 2  # also in web/app.js
UNITS_PER_MM = 40
FRAME_TYPE = 1
MAX_CONTACTS = 16

BUTTON_LEFT = 0x01
BUTTON_RIGHT = 0x02

# The phone decided this contact was a palm, or the phone's OS took it away.
# It must disappear without being mistaken for a tap.
CONTACT_CANCELLED = 0x01

_HEADER = struct.Struct("<BBHIB")
_CONTACT = struct.Struct("<BBHH")


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Contact:
    id: int
    x: int
    y: int
    cancelled: bool = False


@dataclass(frozen=True, slots=True)
class Frame:
    time: int  # 0.1 ms, phone clock
    buttons: int
    contacts: tuple[Contact, ...]
    sequence: int = 0


def decode_frame(data: bytes) -> Frame:
    if len(data) < _HEADER.size:
        raise ProtocolError("frame too short")
    kind, count, sequence, time, buttons = _HEADER.unpack_from(data)
    if kind != FRAME_TYPE:
        raise ProtocolError(f"unknown frame type {kind}")
    if count > MAX_CONTACTS or len(data) != _HEADER.size + count * _CONTACT.size:
        raise ProtocolError("frame length does not match its contact count")

    contacts = tuple(
        Contact(cid, x, y, bool(flags & CONTACT_CANCELLED))
        for cid, flags, x, y in _CONTACT.iter_unpack(data[_HEADER.size :])
    )
    if len({c.id for c in contacts}) != count:
        raise ProtocolError("duplicate contact id")
    return Frame(time, buttons, contacts, sequence)


def is_newer(sequence: int, last: int | None) -> bool:
    """Compare 16-bit counters that wrap around."""
    return last is None or 0 < (sequence - last) & 0xFFFF < 0x8000


def encode_frame(frame: Frame) -> bytes:
    """Python twin of the encoder in app.js; used by the tests and self-test."""
    count, time = len(frame.contacts), frame.time & 0xFFFFFFFF
    out = bytearray(_HEADER.pack(FRAME_TYPE, count, frame.sequence & 0xFFFF, time, frame.buttons))
    for c in frame.contacts:
        out += _CONTACT.pack(c.id, CONTACT_CANCELLED if c.cancelled else 0, c.x, c.y)
    return bytes(out)
