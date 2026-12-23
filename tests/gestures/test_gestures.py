import random

import pytest

from palmpad.gestures import GestureTouchpad
from palmpad.gestures.motion import pointer_gain
from palmpad.protocol import BUTTON_LEFT
from tests.hand import Hand

from .fake_pointer import FakePointer

CLICK = ["press left 1", "release left 1"]


@pytest.fixture
def pointer():
    return FakePointer()


@pytest.fixture
def hand(pointer):
    return Hand(GestureTouchpad(pointer))


def test_one_finger_moves_the_pointer(hand, pointer):
    hand.glide([(10, 40)], [(40, 40)])
    hand.wait(500)
    assert 250 < pointer.x < 450 and pointer.y == 0
    assert pointer.log == []


def test_slow_movement_is_more_precise(hand, pointer):
    hand.glide([(10, 40)], [(15, 40)], ms=1600)  # 3 mm/s
    slow, pointer.x = pointer.x / 5, 0
    hand.glide([(10, 40)], [(50, 40)], ms=120)  # 330 mm/s
    assert pointer.x / 40 > 2 * slow


def test_acceleration_never_jumps():
    gains = [pointer_gain(speed / 10) for speed in range(8000)]
    assert all(0 <= b - a < 0.02 for a, b in zip(gains, gains[1:]))


@pytest.mark.parametrize(("fingers", "button"), [(1, "left"), (2, "right"), (3, "middle")])
def test_taps_click(hand, pointer, fingers, button):
    hand.tap(fingers)
    hand.wait(300)
    assert pointer.log == [f"press {button} 1", f"release {button} 1"]
    assert (pointer.x, pointer.y) == (0, 0)


def test_fingers_of_a_tap_need_not_land_together(hand, pointer):
    hand.put({1: (20, 40)})
    hand.wait(30)
    hand.put({1: (20, 40), 2: (35, 40)})
    hand.wait(50)
    hand.put({2: (35, 40)})
    hand.wait(20)
    hand.put({})
    assert pointer.log == ["press right 1", "release right 1"]


def test_resting_fingers_do_not_click(hand, pointer):
    hand.tap(1, ms=400)
    hand.tap(2, ms=400)
    hand.wait(500)
    assert pointer.log == []


def test_double_tap(hand, pointer):
    hand.tap()
    hand.wait(80)
    hand.tap()
    hand.wait(500)
    assert pointer.log == [*CLICK, "press left 2", "release left 2"]


def test_two_separate_taps_are_not_a_double_click(hand, pointer):
    hand.tap()
    hand.wait(700)
    hand.tap()
    hand.wait(700)
    assert pointer.log == CLICK * 2


def test_clicks_in_different_places_are_not_a_double_click(hand, pointer):
    hand.tap()
    hand.wait(200)
    hand.glide([(20, 40)], [(30, 40)], ms=80)
    hand.tap()
    hand.wait(300)
    assert pointer.log == CLICK * 2


def test_tap_then_slide_drags(hand, pointer):
    hand.tap()
    hand.wait(80)
    hand.glide([(20, 40)], [(40, 40)], lift=False)
    assert pointer.log == ["press left 1"] and pointer.x > 100
    hand.wait(400)
    assert pointer.log == ["press left 1"], "a drag may pause"
    hand.put([])
    assert pointer.log == CLICK


def test_scroll_follows_the_fingers_and_glides(hand, pointer):
    hand.glide([(20, 60), (35, 60)], [(20, 30), (35, 30)], ms=160)
    assert pointer.scrolled[1] < -250 and pointer.scrolled[0] == 0
    hand.wait(3000)
    assert pointer.glided[1] < -300
    assert pointer.log == ["scroll begin", "scroll end", "scroll glide_begin", "scroll glide_end"]
    assert hand.touchpad.next_wake_ns() is None
    assert (pointer.x, pointer.y) == (0, 0)


def test_scroll_stops_where_the_fingers_stop(hand, pointer):
    hand.glide([(20, 60), (35, 60)], [(20, 30), (35, 30)], lift=False)
    for _ in range(12):
        hand.wait(8)
        hand.put([(20, 30), (35, 30)])
    hand.put([])
    hand.wait(1000)
    assert pointer.log == ["scroll begin", "scroll end"]


def test_touching_stops_the_glide_without_clicking(hand, pointer):
    hand.glide([(20, 60), (35, 60)], [(20, 30), (35, 30)], ms=160)
    hand.wait(100)
    glided = pointer.glided[1]
    hand.tap()
    hand.wait(500)
    assert pointer.log[-1] == "scroll glide_end" and pointer.glided[1] == glided
    hand.tap()
    assert pointer.log[-1] == "press left 1"


def test_slightly_crooked_scrolling_stays_straight(hand, pointer):
    hand.glide([(20, 60), (35, 60)], [(23, 30), (38, 30)], lift=False)
    assert pointer.scrolled[0] == 0 and pointer.scrolled[1] < -250


def test_diagonal_scrolling_is_possible(hand, pointer):
    hand.glide([(20, 60), (35, 60)], [(40, 30), (55, 30)], lift=False)
    assert pointer.scrolled[0] > 150 and pointer.scrolled[1] < -250


def test_the_last_finger_does_not_twitch_the_pointer(hand, pointer):
    hand.glide([(20, 60), (35, 60)], [(20, 30), (35, 30)], lift=False)
    for i in range(5):
        hand.put({1: (35 + i, 30 - i)})
        hand.wait(8)
    hand.put([])
    assert (pointer.x, pointer.y) == (0, 0)


def test_pointing_can_go_on_after_a_scroll(hand, pointer):
    hand.glide([(20, 60), (35, 60)], [(20, 30), (35, 30)], lift=False)
    hand.wait(8)
    for i in range(50):
        hand.put({1: (35 + i / 2, 30)})
        hand.wait(8)
    assert pointer.x > 100


@pytest.mark.parametrize(
    ("end", "grows"), [([(10, 80), (55, 20)], True), ([(28, 55), (32, 45)], False)]
)
def test_pinch(hand, pointer, end, grows):
    hand.glide([(25, 60), (40, 40)], end, lift=False)
    assert (pointer.scale > 1.5) if grows else (pointer.scale < 0.6)
    hand.put([])
    assert pointer.log == ["zoom begin", "zoom end"]
    assert pointer.scrolled == [0, 0]


def test_pinch_with_a_resting_thumb(hand, pointer):
    hand.glide([(20, 80), (30, 60)], [(20, 80), (45, 30)])
    assert pointer.log == ["zoom begin", "zoom end"] and pointer.scale > 2


@pytest.mark.parametrize("fingers", [3, 4])
@pytest.mark.parametrize(
    ("dx", "dy", "name"), [(-25, 2, "left"), (25, -2, "right"), (3, -25, "up"), (-3, 25, "down")]
)
def test_swipes_happen_once(hand, pointer, fingers, dx, dy, name):
    start = [(28 + 10 * i, 60) for i in range(fingers)]
    hand.glide(start, [(x + dx, y + dy) for x, y in start])
    hand.wait(500)
    assert pointer.log == [f"swipe {fingers} {name}"]
    assert (pointer.x, pointer.y) == (0, 0)


def test_cancelled_touches_do_not_click(hand, pointer):
    hand.put([(20, 40)])
    hand.wait(30)
    hand.put([(20, 40)], cancelled=True)
    hand.put([])
    hand.wait(500)
    assert pointer.log == []


def test_phone_can_hold_the_button(hand, pointer):
    hand.put([(20, 40)])
    hand.wait(400)
    hand.glide([(20, 40)], [(40, 40)], lift=False, buttons=BUTTON_LEFT)
    assert pointer.log == ["press left 1"] and pointer.x > 100
    hand.put([])
    assert pointer.log == CLICK


def test_losing_the_phone_releases_everything(hand, pointer):
    hand.tap()
    hand.touchpad.let_go(hand.now)
    assert not pointer.down
    hand.glide([(20, 60), (35, 60)], [(20, 30), (35, 30)], ms=160)
    hand.touchpad.let_go(hand.now)
    assert pointer.log[-1] == "scroll glide_end"
    assert hand.touchpad.next_wake_ns() is None


def test_random_input_never_leaves_anything_behind(hand, pointer):
    rng = random.Random(2)
    points = {}
    for _ in range(20_000):
        if rng.random() < 0.1:
            points[rng.randrange(6)] = (rng.uniform(0, 65), rng.uniform(0, 130))
        if points and rng.random() < 0.1:
            del points[rng.choice(list(points))]
        points = {
            i: (x + rng.uniform(-3, 3), y + rng.uniform(-3, 3)) for i, (x, y) in points.items()
        }
        points = {i: (max(0, x), max(0, y)) for i, (x, y) in points.items()}
        hand.put(points, cancelled=rng.random() < 0.02, buttons=rng.random() < 0.1)
        hand.wait(rng.randrange(1, 30))
        if rng.random() < 0.01:
            hand.touchpad.let_go(hand.now)
            points = {}
            assert not pointer.down
    hand.put({})
    hand.wait(5000)
    assert not pointer.down and hand.touchpad.next_wake_ns() is None
    begins, ends = (sum(e.endswith(end) for e in pointer.log) for end in ("begin", "end"))
    assert begins == ends > 100
