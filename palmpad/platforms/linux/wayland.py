"""Speaks to a Wayland desktop.

PalmPad needs so few requests that this uses the protocol directly instead of a
library: https://wayland.app/protocols/wayland
"""

from __future__ import annotations

import mmap
import os
import socket
import struct
from collections.abc import Iterator, Sequence
from pathlib import Path

from .xkb import Keymap

_TIMEOUT = 1.0
_DISPLAY = 1  # the object every conversation starts with
XKB_V1 = 1  # the only keymap format there is
_KEYBOARD_CAPABILITY = 2


class Connection:
    """Requests and events are (object, number, arguments), as in the protocol's list."""

    def __init__(self) -> None:
        name, runtime = os.environ.get("WAYLAND_DISPLAY"), os.environ.get("XDG_RUNTIME_DIR")
        if not name or not runtime:
            raise FileNotFoundError("no Wayland desktop")
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._received = b""
        self.files: list[int] = []  # file descriptors that came with events
        self._last_id = _DISPLAY
        try:
            self._socket.settimeout(_TIMEOUT)
            self._socket.connect(str(Path(runtime) / name))
            self._registry = self.new_id()
            self.request(_DISPLAY, 1, _uints(self._registry))
            self._offers = {}  # interface -> number
            for target, event, body in self.finish_requests():
                if (target, event) == (self._registry, 0):
                    number, length = struct.unpack_from("=II", body)
                    self._offers[body[8 : 8 + length - 1].decode()] = number
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        for file in self.files:
            os.close(file)
        self.files.clear()
        self._socket.close()

    def new_id(self) -> int:
        """Objects are numbered in the order in which they are made."""
        self._last_id += 1
        return self._last_id

    def bind(self, interface: str) -> int:
        """Start using something the desktop offers."""
        if interface not in self._offers:
            raise OSError(f"the desktop has no {interface}")
        new = self.new_id()
        name = interface.encode() + b"\0"
        name = _uints(len(name)) + name.ljust((len(name) + 3) // 4 * 4, b"\0")
        self.request(self._registry, 0, _uints(self._offers[interface]) + name + _uints(1, new))
        return new

    def request(
        self, target: int, number: int, body: bytes = b"", files: Sequence[int] = ()
    ) -> None:
        header = struct.pack("=IHH", target, number, 8 + len(body))
        socket.send_fds(self._socket, [header + body], files)

    def events(self) -> Iterator[tuple[int, int, bytes]]:
        while True:
            while len(self._received) >= 8:
                target, event, size = struct.unpack_from("=IHH", self._received)
                if len(self._received) < size:
                    break
                body, self._received = self._received[8:size], self._received[size:]
                if (target, event) == (_DISPLAY, 0):
                    raise OSError(f"the desktop refused: {body[12:].rstrip(bytes(1))!r}")
                yield target, event, body
            data, files, _, _ = socket.recv_fds(self._socket, 65536, 8)
            self.files += files
            if not data:
                raise OSError("the desktop closed the connection")
            self._received += data

    def finish_requests(self) -> list[tuple[int, int, bytes]]:
        """Wait until the desktop has handled everything so far."""
        done = self.new_id()
        self.request(_DISPLAY, 0, _uints(done))
        seen = []
        for event in self.events():
            if event[0] == done:
                return seen
            seen.append(event)
        raise AssertionError("events() never just ends")


def _uints(*values: int) -> bytes:
    return struct.pack(f"={len(values)}I", *values)


def open_keymap() -> Keymap:
    """The user's layout. Every program that asks for the keyboard gets it, even one
    without a window."""
    connection = Connection()
    try:
        seat, keyboard = connection.bind("wl_seat"), connection.new_id()
        for target, event, body in connection.events():
            if (target, event) == (seat, 0):  # what the seat has
                if not struct.unpack("=I", body)[0] & _KEYBOARD_CAPABILITY:
                    raise OSError("the desktop has no keyboard")
                connection.request(seat, 1, _uints(keyboard))
            elif (target, event) == (keyboard, 0):
                kind, size = struct.unpack("=II", body)
                if kind != XKB_V1 or not connection.files:
                    raise OSError("the desktop has no XKB keymap")
                file = connection.files[0]
                with mmap.mmap(file, size, mmap.MAP_PRIVATE, mmap.PROT_READ) as text:
                    return Keymap.from_text(text[:].rstrip(b"\0"))
        raise AssertionError("events() never just ends")
    finally:
        connection.close()


class TextKeyboard:
    """Types any character, on desktops that let programs bring their own keyboard.

    Sway, Hyprland, niri, COSMIC and others do; GNOME and KDE don't. The trick is a
    keyboard layout made for the text: its Q key types the first character, and so on.
    https://wayland.app/protocols/virtual-keyboard-unstable-v1
    """

    # Letter keys, because some programs give other keys a meaning of their own.
    _KEYS = [*range(16, 26), *range(30, 39), *range(44, 51)]
    MOST_CHARACTERS = len(_KEYS)

    def __init__(self) -> None:
        self._connection = Connection()
        try:
            seat = self._connection.bind("wl_seat")
            manager = self._connection.bind("zwp_virtual_keyboard_manager_v1")
            self._keyboard = self._connection.new_id()
            self._connection.request(manager, 0, _uints(seat, self._keyboard))
            self._connection.finish_requests()
        except BaseException:
            self._connection.close()
            raise

    def write(self, text: str) -> None:
        keys = dict(zip(dict.fromkeys(text), self._KEYS))
        keymap = _keymap_for(keys)
        file = os.memfd_create("palmpad-keymap")
        try:
            os.write(file, keymap)
            self._connection.request(self._keyboard, 0, _uints(XKB_V1, len(keymap)), [file])
        finally:
            os.close(file)
        for time_ms, character in enumerate(text):
            for state in (1, 0):
                self._connection.request(self._keyboard, 1, _uints(time_ms, keys[character], state))
        self._connection.finish_requests()

    def close(self) -> None:
        self._connection.close()


def _keymap_for(keys: dict[str, int]) -> bytes:
    codes = "".join(f"<K{key}> = {key + 8};" for key in keys.values())
    symbols = "".join(f"key <K{key}> {{[U{ord(c):04X}]}};" for c, key in keys.items())
    return (
        f'xkb_keymap {{ xkb_keycodes "palmpad" {{ minimum = 8; maximum = 255; {codes} }};'
        'xkb_types "palmpad" { include "complete" };'
        'xkb_compatibility "palmpad" { include "complete" };'
        f'xkb_symbols "palmpad" {{ {symbols} }}; }};\0'
    ).encode()
