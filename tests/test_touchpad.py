import random

import pytest

from palmpad.protocol import BUTTON_LEFT, Contact, Frame, ProtocolError, decode_frame, encode_frame
from palmpad.touchpad import BTN_LEFT, TAP_SAFE_NS, Touchpad

from .fake_kernel import FakeKernel

MS = 1_000_000


@pytest.fixture
def kernel():
    return FakeKernel()


@pytest.fixture
def pad(kernel):
    return Touchpad(kernel, kernel.max_x, kernel.max_y)


def frame(*contacts, buttons=0):
    return Frame(0, buttons, tuple(Contact(*c) for c in contacts))


def test_tap(pad, kernel):
    pad.apply(frame((7, 100, 200)), 1 * MS)
    pad.apply(frame(), 60 * MS)
    assert [f[1] for f in kernel.frames] == [{0: (100, 200)}, {}]


def test_unchanged_frame_sends_nothing(pad, kernel):
    pad.apply(frame((1, 5, 5)), 1 * MS)
    pad.apply(frame((1, 5, 5)), 2 * MS)
    assert len(kernel.frames) == 1


def test_three_finger_swipe_keeps_slots(pad, kernel):
    for step in range(10):
        pad.apply(frame(*[(i, 300 * i + 50 * step, 900) for i in (1, 2, 3)]), step * 8 * MS)
    assert all(set(f[1]) == {0, 1, 2} for f in kernel.frames)
    assert kernel.frames[-1][1][0] == (750, 900)


def test_lifting_first_finger_keeps_the_other_in_place(pad, kernel):
    pad.apply(frame((1, 10, 10), (2, 500, 500)), 1 * MS)
    pad.apply(frame((2, 500, 500)), 2 * MS)
    assert kernel.frames[-1][1] == {1: (500, 500)}


def test_replacing_all_fingers_at_once(pad, kernel):
    pad.apply(frame(*[(i, i, i) for i in range(5)]), 1 * MS)
    pad.apply(frame(*[(i, i, i) for i in range(5, 10)]), 2 * MS)
    pad.apply(frame(*[(i, i, i) for i in range(5, 10)]), 3 * MS)
    assert len(kernel.fingers) == 5


def test_cancel_waits_until_it_cannot_be_a_tap(pad, kernel):
    pad.apply(frame((1, 10, 10)), 1 * MS)
    pad.apply(frame((1, 90, 90, True)), 30 * MS)
    pad.apply(frame(), 40 * MS)
    assert kernel.fingers, "lifted too early: libinput would click"
    assert kernel.frames[-1][1] == {0: (10, 10)}, "a cancelled finger must not move"
    due = pad.next_release_ns()
    assert due == 1 * MS + TAP_SAFE_NS
    pad.expire(due)
    assert not kernel.fingers and not pad.active


def test_old_contact_is_cancelled_immediately(pad, kernel):
    pad.apply(frame((1, 10, 10)), 1 * MS)
    pad.apply(frame((1, 10, 10, True)), 500 * MS)
    assert not kernel.fingers


def test_same_id_can_return_while_the_cancelled_one_waits(pad, kernel):
    pad.apply(frame((1, 10, 10)), 1 * MS)
    pad.apply(frame((1, 10, 10, True)), 20 * MS)
    pad.apply(frame((1, 700, 700)), 30 * MS)
    assert kernel.frames[-1][1] == {0: (10, 10), 1: (700, 700)}


def test_disconnect_releases_button_and_fingers(pad, kernel):
    pad.apply(frame((1, 10, 10), buttons=BUTTON_LEFT), 1 * MS)
    assert BTN_LEFT in kernel.keys
    pad.release_all(20 * MS)
    assert BTN_LEFT not in kernel.keys
    pad.expire(pad.next_release_ns())
    assert not kernel.fingers


def test_out_of_range_positions_are_clamped(pad, kernel):
    pad.apply(frame((1, 65535, 65535)), 1 * MS)
    assert kernel.frames[-1][1] == {0: (kernel.max_x, kernel.max_y)}


def test_random_input_never_breaks_the_rules(pad, kernel):
    rng = random.Random(4)
    now = 0
    for _ in range(20_000):
        now += rng.randrange(1, 40) * MS
        ids = rng.sample(range(16), rng.randrange(0, 8))
        contacts = [(i, rng.randrange(65536), rng.randrange(65536), rng.random() < 0.1) for i in ids]
        action = rng.random()
        if action < 0.02:
            pad.release_all(now)
        elif action < 0.1:
            pad.expire(now)
        else:
            pad.apply(frame(*contacts, buttons=rng.randrange(4)), now)
    pad.release_all(now)
    pad.expire(now + TAP_SAFE_NS)
    assert not kernel.fingers and not kernel.keys


def test_frame_round_trip():
    original = Frame(123456, 1, (Contact(3, 10, 65535), Contact(4, 0, 1, True)))
    assert decode_frame(encode_frame(original)) == original


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x01\x00\x00",
        b"\x02" + bytes(7),
        b"\x01\x00\x02\x00" + bytes(4) + bytes(6),
        b"\x01\x00\x02\x00" + bytes(4) + bytes(12),  # same id twice
        b"\x01\x00\xff\x00" + bytes(4) + bytes(255 * 6),
    ],
)
def test_bad_frames_are_rejected(data):
    with pytest.raises(ProtocolError):
        decode_frame(data)
