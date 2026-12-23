import random

import pytest

from palmpad.platforms import NotReady
from palmpad.platforms.windows.touchpad import LIFTED, ON_PAD, REPEAT_NS, TRUSTED, SystemTouchpad
from palmpad.protocol import BUTTON_LEFT, Contact, Frame

MS = 1_000_000


class FakeDevice:
    """Refuses what Windows refuses."""

    def __init__(self):
        self.down = {}  # slot -> (x, y)
        self.time = 0
        self.log = []
        self.palms = set()
        self.closed = False

    def inject(self, contacts, time_ms):
        slots = [c[0] for c in contacts]
        if (
            not 1 <= len(contacts) <= 5
            or len(set(slots)) != len(slots)
            or not all(0 <= slot < 5 for slot in slots)
            or time_ms <= self.time
            or not set(self.down) <= set(slots)
            or any(slot not in self.down for slot, _, _, flags in contacts if not flags & ON_PAD)
        ):
            raise OSError(87, "The parameter is incorrect.")
        self.time = time_ms
        for slot, x, y, flags in contacts:
            if flags & ON_PAD:
                self.down[slot] = (x, y)
                if not flags & TRUSTED:
                    self.palms.add(slot)
            else:
                assert flags in (LIFTED, LIFTED | TRUSTED)
                was_palm = slot in self.palms
                assert was_palm != bool(flags & TRUSTED)
                self.log.append(("palm" if was_palm else "lift", slot, (x, y)))
                self.palms.discard(slot)
                del self.down[slot]

    def close(self):
        self.closed = True


class Setup:
    def __init__(self):
        self.devices, self.buttons = [], []
        self.pad = SystemTouchpad(self.open, lambda bit, down: self.buttons.append((bit, down)))

    def open(self):
        self.devices.append(FakeDevice())
        return self.devices[-1]

    @property
    def device(self):
        assert len(self.devices) == 1, "Windows rejected a frame"
        return self.devices[0]


@pytest.fixture
def windows():
    return Setup()


def frame(*contacts, buttons=0):
    return Frame(0, buttons, tuple(Contact(*c) for c in contacts))


def test_positions_are_in_hundredths_of_a_millimetre(windows):
    windows.pad.apply(frame((7, 400, 800)), MS)  # 10 mm, 20 mm
    assert windows.device.down == {0: (1000, 2000)}


def test_a_lifted_finger_is_reported_where_it_was(windows):
    windows.pad.apply(frame((1, 40, 40), (2, 80, 80)), MS)
    windows.pad.apply(frame((2, 120, 80)), 9 * MS)
    assert windows.device.log == [("lift", 0, (100, 100))]
    assert windows.device.down == {1: (300, 200)}


def test_replacing_all_fingers_at_once(windows):
    windows.pad.apply(frame(*[(i, i, i) for i in range(5)]), 1 * MS)
    for ms in (2, 3):
        windows.pad.apply(frame(*[(i, i, i) for i in range(5, 10)]), ms * MS)
    assert len(windows.device.down) == 5


def test_cancelled_touches_leave_as_palms(windows):
    windows.pad.apply(frame((1, 40, 40), (2, 80, 80)), MS)
    windows.pad.apply(frame((1, 40, 40, True), (2, 90, 80)), 9 * MS)
    assert [entry[:2] for entry in windows.device.log] == [("palm", 0)]
    assert windows.device.down == {1: (225, 200)}


def test_resting_fingers_are_repeated(windows):
    windows.pad.apply(frame((1, 40, 40)), MS)
    due = windows.pad.next_wake_ns()
    assert due == MS + REPEAT_NS
    before = windows.device.time
    windows.pad.wake(due)
    assert windows.device.time > before
    windows.pad.apply(frame(), due + MS)
    assert windows.pad.next_wake_ns() is None


def test_buttons_go_through_the_mouse(windows):
    windows.pad.apply(frame((1, 40, 40), buttons=BUTTON_LEFT), MS)
    windows.pad.apply(frame((1, 50, 40), buttons=BUTTON_LEFT), 9 * MS)
    windows.pad.let_go(20 * MS)
    assert windows.buttons == [(BUTTON_LEFT, True), (BUTTON_LEFT, False)]
    assert not windows.device.down and windows.device.log[0][0] == "palm"


def test_a_rejected_frame_starts_over(windows):
    windows.pad.apply(frame((1, 40, 40)), MS)
    windows.devices[0].time = 10**9
    windows.pad.apply(frame((1, 50, 40)), 9 * MS)
    assert windows.devices[0].closed
    windows.pad.apply(frame((1, 60, 40)), 17 * MS)
    assert len(windows.devices) == 2
    assert windows.devices[1].down == {0: (150, 100)}


def test_a_screen_that_refuses_input(windows):
    """Such as the lock screen: no flood of attempts, and it recovers by itself."""
    windows.pad.apply(frame((1, 40, 40)), MS)
    windows.devices[0].time = 10**9
    refused = []

    def refuse():
        refused.append(None)
        raise NotReady("no")

    windows.pad._open_device = refuse
    for i in range(125):  # one second
        windows.pad.apply(frame((1, 40 + i, 40)), (9 + 8 * i) * MS)
    assert len(refused) == 2
    windows.pad._open_device = windows.open
    windows.pad.apply(frame((1, 200, 40)), 2000 * MS)
    assert windows.devices[1].down == {0: (500, 100)}


def test_losing_the_device_while_rejecting_a_palm(windows):
    windows.pad.apply(frame((1, 40, 40)), MS)
    windows.devices[0].time = 10**9
    windows.pad.let_go(9 * MS)
    assert len(windows.devices) == 1  # nothing to tell a new one
    windows.pad.apply(frame((2, 40, 40)), 17 * MS)
    assert windows.devices[1].down == {0: (100, 100)}


def test_random_input_never_breaks_the_rules(windows):
    rng, now = random.Random(4), 0
    for _ in range(20_000):
        now += rng.randrange(0, 40) * MS // 4
        ids = rng.sample(range(16), rng.randrange(0, 8))
        contacts = [
            (i, rng.randrange(65536), rng.randrange(65536), rng.random() < 0.1) for i in ids
        ]
        action = rng.random()
        if action < 0.02:
            windows.pad.let_go(now)
        elif action < 0.1:
            windows.pad.wake(now)
        else:
            windows.pad.apply(frame(*contacts, buttons=rng.randrange(4)), now)
    windows.pad.let_go(now)
    assert not windows.device.down
