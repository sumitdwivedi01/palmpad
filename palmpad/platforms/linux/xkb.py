"""The few functions PalmPad needs from libxkbcommon, which every desktop has."""

from __future__ import annotations

import ctypes
from collections.abc import Iterator
from ctypes import POINTER, c_char_p, c_int, c_size_t, c_uint32, c_void_p

_EVDEV_OFFSET = 8  # XKB numbers keys 8 higher than the kernel, for historical reasons
_TEXT_V1 = 1
_RIGHT_ALT = 100
_ISO_LEVEL3_SHIFT = 0xFE03


class Unavailable(RuntimeError):
    pass


def load(name: str, functions: dict[str, tuple[object, list]]) -> ctypes.CDLL:
    """Open a system library and declare {function: (result, arguments)}."""
    try:
        library = ctypes.CDLL(name)
        for function, (result, arguments) in functions.items():
            getattr(library, function).restype = result
            getattr(library, function).argtypes = arguments
    except (OSError, AttributeError) as error:
        raise Unavailable(str(error)) from error
    return library


def _library() -> ctypes.CDLL:
    keymap_key = [c_void_p, c_uint32, c_uint32]
    return load(
        "libxkbcommon.so.0",
        {
            "xkb_context_new": (c_void_p, [c_int]),
            "xkb_context_unref": (None, [c_void_p]),
            "xkb_keymap_new_from_string": (c_void_p, [c_void_p, c_char_p, c_int, c_int]),
            "xkb_keymap_unref": (None, [c_void_p]),
            "xkb_keymap_num_levels_for_key": (c_uint32, keymap_key),
            "xkb_keymap_key_get_syms_by_level": (
                c_int, [*keymap_key, c_uint32, POINTER(POINTER(c_uint32))],
            ),
            "xkb_keymap_key_get_mods_for_level": (
                c_size_t, [*keymap_key, c_uint32, POINTER(c_uint32), c_size_t],
            ),
            "xkb_keymap_mod_get_index": (c_uint32, [c_void_p, c_char_p]),
            "xkb_keysym_to_utf32": (c_uint32, [c_uint32]),
        },
    )  # fmt: skip


class Context:
    def __init__(self) -> None:
        self.library = _library()
        self.pointer = self.library.xkb_context_new(0)
        if not self.pointer:
            raise Unavailable("libxkbcommon did not start")

    def close(self) -> None:
        self.library.xkb_context_unref(self.pointer)


class Keymap:
    """One layout ("group") of a keymap. Use it in a with statement."""

    def __init__(self, context: Context, pointer: int | None, group: int = 0) -> None:
        if not pointer:
            context.close()
            raise Unavailable("the keymap is not readable")
        self._context = context
        self._library = context.library
        self._pointer = pointer
        self._group = group
        self._modifiers = {self._mask(b"Shift"): "ShiftLeft"}
        if _ISO_LEVEL3_SHIFT in self._keysyms(_RIGHT_ALT, 0):
            self._modifiers[self._mask(b"Mod5")] = "AltRight"  # labelled AltGr

    @classmethod
    def from_text(cls, text: bytes) -> Keymap:
        context = Context()
        pointer = context.library.xkb_keymap_new_from_string(context.pointer, text, _TEXT_V1, 0)
        return cls(context, pointer)

    def __enter__(self) -> Keymap:
        return self

    def __exit__(self, *_: object) -> None:
        self._library.xkb_keymap_unref(self._pointer)
        self._context.close()

    def characters(self, keycode: int) -> Iterator[tuple[str, tuple[str, ...]]]:
        """What a key types, each with the modifiers that takes."""
        key = keycode + _EVDEV_OFFSET
        levels = self._library.xkb_keymap_num_levels_for_key(self._pointer, key, self._group)
        for level in range(levels):
            keysyms = self._keysyms(keycode, level)
            code = self._library.xkb_keysym_to_utf32(keysyms[0]) if len(keysyms) == 1 else 0
            modifiers = self._modifiers_for(key, level)
            # Dead keys, which wait for a second key, have no character here.
            if code >= 0x20 and code != 0x7F and modifiers is not None:
                yield chr(code), modifiers

    def _mask(self, name: bytes) -> int:
        index = self._library.xkb_keymap_mod_get_index(self._pointer, name)
        return 1 << index if index < 32 else 0

    def _keysyms(self, keycode: int, level: int) -> list[int]:
        found = POINTER(c_uint32)()
        count = self._library.xkb_keymap_key_get_syms_by_level(
            self._pointer, keycode + _EVDEV_OFFSET, self._group, level, ctypes.byref(found)
        )
        return found[:count]

    def _modifiers_for(self, key: int, level: int) -> tuple[str, ...] | None:
        """The fewest modifiers that reach a level, or None if ours can't."""
        masks = (c_uint32 * 16)()
        count = self._library.xkb_keymap_key_get_mods_for_level(
            self._pointer, key, self._group, level, masks, len(masks)
        )
        known = 0
        for mask in self._modifiers:
            known |= mask
        usable = [mask for mask in masks[:count] if mask & ~known == 0]
        if not usable:
            return None
        best = min(usable, key=int.bit_count)
        return tuple(name for mask, name in self._modifiers.items() if best & mask)
