"""Every system has to know every key the phone can press."""

from palmpad.keys import KEY_NAMES
from palmpad.platforms.linux.keycodes import KEYCODES as LINUX
from palmpad.platforms.macos.keycodes import KEYCODES as MAC
from palmpad.platforms.macos.keycodes import MEDIA_KEYS, MODIFIERS
from palmpad.platforms.windows.keycodes import BRIGHTNESS
from palmpad.platforms.windows.keycodes import KEYCODES as WINDOWS


def test_no_key_is_missing():
    assert set(LINUX) == KEY_NAMES
    assert set(WINDOWS) | set(BRIGHTNESS) == KEY_NAMES
    assert set(MAC) | set(MEDIA_KEYS) == KEY_NAMES


def test_no_number_is_used_twice():
    for table in (LINUX, WINDOWS, MAC, MEDIA_KEYS):
        assert len(set(table.values())) == len(table)


def test_modifiers_are_keys():
    assert set(MODIFIERS) <= set(MAC)
