import string

import pytest

from palmpad.keys import KEY_NAMES
from palmpad.platforms.linux.keyboard import LinuxKeyboard
from palmpad.platforms.linux.keycodes import KEYCODES
from palmpad.platforms.linux.layout import _FIXED, US

from .fake_kernel import FakeKeyboardDevice

FRENCH = {
    "a": ("KeyQ", ()), "q": ("KeyA", ()), "u": ("KeyU", ()), " ": ("Space", ()),
    "1": ("Digit1", ("ShiftLeft",)), "3": ("Digit3", ("ShiftLeft",)),
    "é": ("Digit2", ()), "@": ("Digit0", ("AltRight",)),
}  # fmt: skip


def typed(text, layout=US):
    device = FakeKeyboardDevice(layout | _FIXED)
    keyboard = LinuxKeyboard(device, layout | _FIXED)
    for step in keyboard.plan(text):
        if step.keys:
            keyboard.press(list(step.keys))
    assert not device.held
    return device


def test_every_key_exists():
    assert set(KEYCODES) == KEY_NAMES


def test_every_ascii_character():
    text = string.ascii_letters + string.digits + string.punctuation + " \n\t"
    assert set(text) == set(US | _FIXED)
    assert typed(text).text == text


def test_other_layouts():
    assert typed("a1é@", FRENCH).text == "a1é@"
    assert typed("a1é@", FRENCH).pressed == [
        "KeyQ", "ShiftLeft", "Digit1", "Digit2", "AltRight", "Digit0"
    ]  # fmt: skip


@pytest.mark.parametrize("layout", [US, FRENCH])
def test_characters_without_a_key_use_code_entry(layout):
    shift = ["ShiftLeft"] if layout is FRENCH else []
    assert typed("ı", layout).pressed == [  # U+0131
        "ControlLeft", "ShiftLeft", "KeyU",
        *shift, "Digit1", *shift, "Digit3", *shift, "Digit1", "Space",
    ]  # fmt: skip


def test_control_characters_are_dropped():
    assert typed("\x00\x1b\x7f").pressed == []
