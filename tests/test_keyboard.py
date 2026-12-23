import string

from palmpad.keyboard import CHARACTERS, KEYS, strokes

from .fake_kernel import FakeKeyboard
from palmpad.touchpad import EV_KEY, EV_SYN


def typed(text):
    keyboard = FakeKeyboard()
    for step in strokes(text):
        keyboard.emit([*((EV_KEY, *change) for change in step), (EV_SYN, 0, 0)], 0)
    assert not keyboard.held
    return keyboard


def test_every_ascii_character():
    text = string.ascii_letters + string.digits + string.punctuation + " \n\t"
    assert set(text) == set(CHARACTERS)
    assert typed(text).text == text


def test_typographic_characters_become_plain():
    assert typed("“Don’t” – wait…\u00a0ok\r\n").text == '"Don\'t" - wait... ok\n'


def test_other_languages_use_code_entry():
    log = typed("न").log
    pressed = [name for name, down in log if down]
    assert pressed == [
        "ControlLeft", "ShiftLeft", "KeyU", "Digit9", "Digit2", "Digit8", "Space"
    ]  # fmt: skip


def test_control_characters_are_dropped():
    assert strokes("\x00\x1b\x7f") == []


def test_no_key_can_switch_the_laptop_off():
    dangerous = {116, 142, 205}  # power, sleep, suspend
    assert not dangerous & set(KEYS.values())
