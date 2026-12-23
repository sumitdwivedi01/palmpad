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
