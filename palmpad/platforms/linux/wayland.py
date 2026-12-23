"""Reads the keyboard layout from a Wayland desktop.

A Wayland compositor gives its keymap to every program that asks for the keyboard,
even one without a window. That takes three requests, so this speaks the protocol
directly instead of needing a library: https://wayland.app/protocols/wayland
"""

from __future__ import annotations

import mmap
import os
import socket
import struct
from collections.abc import Iterator
from pathlib import Path

from .xkb import Keymap

_TIMEOUT = 1.0
# Numbers for the objects of this conversation. They have to be given out in order.
_DISPLAY, _REGISTRY, _SYNC, _SEAT, _KEYBOARD = 1, 2, 3, 4, 5
_XKB_V1 = 1


def open_keymap() -> Keymap:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(_TIMEOUT)
        connection.connect(_socket_path())
        return Keymap.from_text(_ask(connection))


def _socket_path() -> str:
    name = os.environ.get("WAYLAND_DISPLAY")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not name or not runtime:
        raise FileNotFoundError("no Wayland desktop")
    return str(Path(runtime) / name)


def _ask(connection: socket.socket) -> bytes:
    connection.sendall(
        _request(_DISPLAY, 1, struct.pack("=I", _REGISTRY))  # get_registry
        + _request(_DISPLAY, 0, struct.pack("=I", _SYNC))
    )
    files: list[int] = []
    has_seat = False
    try:
        for sender, event, body in _events(connection, files):
            if (sender, event) == (_REGISTRY, 0):  # global: an interface it offers
                (name, length) = struct.unpack_from("=II", body)
                if body[8 : 8 + length - 1] == b"wl_seat":
                    text = struct.pack("=I", 8) + b"wl_seat\0"
                    bind = struct.pack("=I", name) + text + struct.pack("=II", 1, _SEAT)
                    connection.sendall(_request(_REGISTRY, 0, bind))
                    has_seat = True
            elif sender == _SYNC and not has_seat:  # that was everything it offers
                raise OSError("the desktop has no input devices")
            elif (sender, event) == (_SEAT, 0):  # capabilities
                if not struct.unpack("=I", body)[0] & 2:
                    raise OSError("the desktop has no keyboard")
                connection.sendall(_request(_SEAT, 1, struct.pack("=I", _KEYBOARD)))
            elif (sender, event) == (_KEYBOARD, 0):  # keymap
                kind, size = struct.unpack("=II", body)
                if kind != _XKB_V1 or not files:
                    raise OSError("the desktop has no XKB keymap")
                with mmap.mmap(files[0], size, mmap.MAP_PRIVATE, mmap.PROT_READ) as text:
                    return text[:].rstrip(b"\0")
            elif (sender, event) == (_DISPLAY, 0):
                raise OSError("the desktop refused")
    finally:
        for file in files:
            os.close(file)
    raise OSError("the desktop closed the connection")


def _request(target: int, opcode: int, body: bytes) -> bytes:
    return struct.pack("=IHH", target, opcode, 8 + len(body)) + body


def _events(connection: socket.socket, files: list[int]) -> Iterator[tuple[int, int, bytes]]:
    """(object, event, arguments). File descriptors arrive separately in `files`."""
    data = b""
    while True:
        received, new_files, _, _ = socket.recv_fds(connection, 65536, 8)
        files += new_files
        if not received:
            return
        data += received
        while len(data) >= 8:
            sender, event, size = struct.unpack_from("=IHH", data)
            if len(data) < size:
                break
            yield sender, event, data[8:size]
            data = data[size:]
