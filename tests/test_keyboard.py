import asyncio

import pytest

from palmpad.keyboard import MAX_BACKSPACES, MAX_TEXT, Keyboard
from palmpad.keys import KEY_NAMES, Step, tap


@pytest.fixture
async def keyboard(platform):
    keyboard = Keyboard(platform.open_keyboard)
    keyboard.open()
    keyboard.device = platform.keyboards[0]
    yield keyboard
    keyboard.close()


async def settle(keyboard):
    while not keyboard._queue.empty():
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.01)


async def test_typographic_characters_become_plain(keyboard):
    keyboard.text("“Don’t” – wait…\u00a0ok\r\n")
    await settle(keyboard)
    assert keyboard.device.text == '"Don\'t" - wait... ok\n'


async def test_corrections_erase_first(keyboard):
    keyboard.text("Helo")
    keyboard.text("lo", backspaces=1)
    await settle(keyboard)
    assert keyboard.device.text == "Hello"


async def test_huge_requests_are_cut(keyboard):
    keyboard.text("x" * 5000, backspaces=5000)
    assert keyboard._queue.qsize() == 2 * MAX_BACKSPACES + MAX_TEXT


async def test_repeated_and_unknown_keys_do_nothing(keyboard):
    for name, down in (
        ("KeyA", True),
        ("KeyA", True),
        ("Power", True),
        ("KeyB", False),
        ("KeyA", False),
    ):
        keyboard.key(name, down)
    await settle(keyboard)
    assert keyboard.device.log == [("KeyA", True), ("KeyA", False)]


async def test_held_keys_repeat_where_the_system_does_not_do_it(keyboard, monkeypatch):
    monkeypatch.setattr("palmpad.keyboard.REPEAT_AFTER", 0.05)
    monkeypatch.setattr("palmpad.keyboard.REPEAT_EVERY", 0.01)
    keyboard.device.repeats_itself = False
    log = keyboard.device.log

    keyboard.key("ShiftLeft", True)
    keyboard.key("Backspace", True)
    await asyncio.sleep(0.15)
    keyboard.key("Backspace", False)
    await settle(keyboard)
    assert log[:2] == [("ShiftLeft", True), ("Backspace", True)]
    assert log[-1] == ("Backspace", False)
    assert 3 <= log.count(("Backspace", "repeat")) <= 12

    quiet = len(log)
    await asyncio.sleep(0.1)  # Shift is still down, but modifiers don't repeat
    assert len(log) == quiet

    keyboard.key("ArrowLeft", True)
    await settle(keyboard)
    keyboard.let_go()
    quiet = len(log)
    await asyncio.sleep(0.1)
    assert len(log) == quiet


async def test_letting_go_releases_the_last_key_first(keyboard):
    for name in ("ControlLeft", "AltLeft", "KeyT"):
        keyboard.key(name, True)
    await settle(keyboard)
    keyboard.let_go()
    assert [name for name, down in keyboard.device.log if not down] == [
        "KeyT",
        "AltLeft",
        "ControlLeft",
    ]


def test_tap_wraps_the_key_in_its_modifiers():
    assert tap("KeyA", "ShiftLeft") == [
        Step((("ShiftLeft", True),)), Step((("KeyA", True),)),
        Step((("KeyA", False),)), Step((("ShiftLeft", False),)),
    ]  # fmt: skip


def test_no_key_can_switch_the_laptop_off():
    assert not {"Power", "Sleep", "WakeUp", "Suspend"} & KEY_NAMES
