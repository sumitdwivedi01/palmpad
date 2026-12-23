import string

import pytest

from palmpad.platforms.linux.keyboard import LinuxKeyboard
from palmpad.platforms.linux.layout import _FIXED, US

from .fake_kernel import FakeKeyboardDevice

CIRCUMFLEX = ("BracketLeft", ())  # a dead key: waits for the next one
FRENCH = {
    "a": (("KeyQ", ()),), "q": (("KeyA", ()),), "u": (("KeyU", ()),), " ": (("Space", ()),),
    "1": (("Digit1", ("ShiftLeft",)),), "3": (("Digit3", ("ShiftLeft",)),),
    "é": (("Digit2", ()),), "@": (("Digit0", ("AltRight",)),),
    "^": (CIRCUMFLEX, ("Space", ())), "â": (CIRCUMFLEX, ("KeyQ", ())),
}  # fmt: skip


class FakeTextDevice:
    MOST_CHARACTERS = 4

    def __init__(self):
        self.written = []

    def write(self, text):
        self.written.append(text)


def typed(text, layout=US):
    device = FakeKeyboardDevice(layout | _FIXED)
    keyboard = LinuxKeyboard(device, layout | _FIXED)
    for step in keyboard.plan(text):
        if step.keys:
            keyboard.press(list(step.keys))
    assert not device.held
    return device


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


def test_dead_keys():
    assert typed("â^a", FRENCH).text == "â^a"


def test_a_desktop_that_takes_text_gets_it_in_parts():
    text = FakeTextDevice()
    device = FakeKeyboardDevice(FRENCH | _FIXED)
    keyboard = LinuxKeyboard(device, FRENCH | _FIXED, text)
    for step in keyboard.plan("a नमस्ते\x00 1â"):
        if step.keys:
            keyboard.press(list(step.keys))
        if step.text:
            keyboard.write(step.text)
    assert device.text == "a  1"
    assert text.written == ["नमस्", "ते", "â"]


def test_control_characters_are_dropped():
    assert typed("\x00\x1b\x7f").pressed == []
