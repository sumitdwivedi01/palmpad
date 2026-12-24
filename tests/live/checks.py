"""Performs gestures and typing, and compares what arrived with what should have."""

import asyncio
import math
import random
import time
import traceback

from palmpad.clock import ClockMapper, now_ns
from palmpad.keyboard import Keyboard
from palmpad.keys import tap
from palmpad.protocol import BUTTON_LEFT, UNITS_PER_MM
from tests.hand import MS, STEP_MS, RealHand

WIDTH_MM, HEIGHT_MM = 300, 300  # about what the phone page asks for

CLICK = [("press", "left"), ("release", "left")]
RIGHT_CLICK = [("press", "right"), ("release", "right")]
TEXTS = {
    "typing every symbol": "Hello, World! 0123456789 @#$%^&*()_+-=[]{};:'\"\\|,.<>/?`~",
    "typing 200 characters at once": "the quick brown fox jumps " * 8,
    "typing Hindi and emoji": "नमस्ते, आप कैसे हैं? 👍🏽 é ñ ₹500",
}


class Checks:
    def __init__(self, platform, window, swipes=False):
        self.platform = platform
        self.window = window
        self.swipes = swipes
        self.results = []  # (passed or None, name, what happened)

    def __call__(self):
        try:
            self.run()
        except Exception as error:  # the window has to close in any case
            traceback.print_exc()
            self.report("checks ran to the end", False, repr(error))

    def report(self, name, passed, detail=""):
        self.results.append((passed, name, detail))
        mark = {True: "ok    ", False: "FAILED", None: "      "}[passed]
        print(f"{mark} {name}: {detail}", flush=True)

    def run(self):
        time.sleep(1.0)
        size = WIDTH_MM * UNITS_PER_MM, HEIGHT_MM * UNITS_PER_MM
        touchpad = self.platform.open_touchpad(*size)
        keyboard = self.platform.open_keyboard()
        print(f"       touchpad: {type(touchpad).__name__}", flush=True)
        self.hand = RealHand(touchpad)
        self.keyboard = keyboard
        try:
            time.sleep(1.5)
            self.centre()
            self.hand.glide([(15, 30)], [(40, 40)], 500, ease=True)
            moved = travel(self.window.take())
            if moved < 50:
                raise RuntimeError(f"the pointer moved {moved:.0f} px in the test window")
            self.report("moving the pointer", True, f"{moved:.0f} px for 27 mm")
            for check in (
                self.taps, self.dragging, self.scrolling, self.pinching, self.uneven_delivery,
                self.typing,
            ):  # fmt: skip
                self.centre()
                check()
            if self.swipes:
                self.swiping()
        finally:
            touchpad.let_go(now_ns())
            self.hand.wait(300)
            touchpad.close()
            keyboard.close()

    def taps(self):
        hand, window = self.hand, self.window
        hand.tap(1)
        hand.wait(300)
        self.expect("tap", clicks(window.take()), CLICK)
        hand.tap(2)
        hand.wait(300)
        self.expect("two-finger tap", clicks(window.take()), RIGHT_CLICK)
        hand.tap(1)
        hand.wait(80)
        hand.tap(1)
        hand.wait(300)
        events = window.take()
        # Macs are told that it is a double click; other systems work it out.
        counts = [data["clicks"] for kind, data in events if kind == "press" and "clicks" in data]
        self.report("counting a double tap", counts in ([], [1, 2]), str(counts or "by system"))
        self.expect("double tap", clicks(events), CLICK * 2)
        hand.put([(20, 40)])
        hand.wait(50)
        hand.put([(20, 40)], cancelled=True)
        hand.wait(300)
        self.expect("cancelled touch", clicks(window.take()), [])
        hand.put([(20, 40)])
        hand.wait(700)
        hand.put([])
        hand.wait(300)
        self.expect("resting finger", clicks(window.take()), [])

    def dragging(self):
        hand, window = self.hand, self.window
        hand.tap(1)
        hand.wait(70)
        hand.glide([(20, 40)], [(45, 40)], 500, ease=True)
        hand.wait(300)
        events = window.take()
        self.expect("tap, then slide", clicks(events), CLICK, f"{travel(events):.0f} px")
        hand.put([(45, 40)])
        hand.wait(600)
        hand.glide([(45, 40)], [(20, 40)], 500, buttons=BUTTON_LEFT, ease=True)
        hand.wait(300)
        events = window.take()
        self.expect("hold still, then slide", clicks(events), CLICK, f"{travel(events):.0f} px")

    def scrolling(self):
        # Content follows the fingers, unless a Linux desktop is set the other way round.
        directions = {1, -1} if self.platform.name == "linux" else {1}
        for name, dx, dy in (("down", 0, 25), ("up", 0, -25), ("right", 25, 0)):
            start = [(45, 60), (60, 60)]
            self.hand.glide(start, [(x + dx, y + dy) for x, y in start], 350, ease=True)
            self.hand.wait(1200)
            events = self.window.take(0.2)
            steps = [data for kind, data in events if kind == "scroll"]
            x, y = sum(s["dx"] for s in steps), sum(s["dy"] for s in steps)
            along, across = (x * dx + y * dy) / 25, abs(x * dy + y * dx) / 25
            directions &= {1 if along > 0 else -1}
            detail = f"{along:.0f} px in {len(steps)} steps, {across:.0f} px sideways"
            passed = abs(along) > 100 and across < abs(along) / 4
            passed = passed and bool(directions) and not clicks(events)
            self.report(f"scrolling with fingers moving {name}", passed, detail)

    def pinching(self):
        for name, start, end in (
            ("open", [(40, 60), (55, 50)], [(20, 80), (75, 30)]),
            ("close", [(20, 80), (75, 30)], [(40, 60), (55, 50)]),
        ):
            self.hand.glide(start, end, 500, ease=True)
            self.hand.wait(500)
            events = self.window.take()
            scale = math.prod(data["change"] for kind, data in events if kind == "zoom")
            passed = scale > 1.3 if name == "open" else scale < 0.77
            self.report(f"pinch {name}", passed, f"scale {scale:.2f}")

    def uneven_delivery(self):
        distances = {}
        for name, bursts in (("steady", False), ("bursts", True)):
            self.centre()
            self.glide_over_wifi(bursts)
            distances[name] = travel(self.window.take())
        steady, uneven = distances.values()
        detail = f"{uneven:.0f} px, and {steady:.0f} px on a perfect connection"
        self.report("30 mm delivered in bursts", abs(uneven - steady) < 0.15 * steady, detail)

    def glide_over_wifi(self, bursts):
        rng, clock = random.Random(7), ClockMapper()
        steps, begin, arrival = 60, now_ns(), 0
        for step in range(steps + 1):
            made = step * STEP_MS
            arrival = max(arrival, made + (30 if bursts and step > 5 and rng.random() < 0.3 else 1))
            self.hand.wait(max(0, (begin - now_ns()) / MS + arrival))
            k = step / steps
            k = k * k * (3 - 2 * k)
            self.hand.put([(15 + 30 * k, 40)], stamp=clock.map(made * 10, now_ns()))
        self.hand.put([])
        self.hand.wait(50)

    def typing(self):
        self.window.start_typing()
        for name, text in TEXTS.items():
            got = typed(self.uninterrupted(self.perform, self.keyboard.plan(text)))
            detail = "exact" if got == text else f"wanted {text!r}, got {got!r}"
            self.report(name, got == text, detail)
        copy = tap("KeyC", "MetaLeft" if self.platform.name == "macos" else "ControlLeft")
        events = self.uninterrupted(self.perform, copy)
        keys = [data["key"] for kind, data in events if kind == "shortcut"]
        self.expect("shortcut", keys, ["c"])
        self.holding()
        self.perform(self.keyboard.plan("typing"))
        self.window.take(0)
        self.hand.glide([(15, 40)], [(35, 40)], 300, ease=True)
        moved = travel(self.window.take())
        self.report("pointer right after typing", moved > 100, f"{moved:.0f} px for 20 mm")

    def holding(self):
        """Through the program's own Keyboard, which repeats keys if the system doesn't."""

        async def hold():
            keyboard = Keyboard(lambda: self.keyboard)
            keyboard.open()
            keyboard.key("KeyO", True)
            await asyncio.sleep(1)
            keyboard.key("KeyO", False)
            await asyncio.sleep(0.1)
            keyboard._worker.cancel()  # close() would close the shared device too

        got = typed(self.uninterrupted(lambda: asyncio.run(hold())))
        passed = set(got) == {"o"} and 8 <= len(got) <= 40
        self.report("holding a key for a second", passed, f"{len(got)} letters")

    def uninterrupted(self, act, *arguments):
        """What arrived while doing something that needs the keyboard focus. Again if
        another window took it: that says nothing about PalmPad."""
        for _ in range(4):
            self.window.come_to_front()
            self.window.take(0)
            act(*arguments)
            events = self.window.take(1)
            if not any(kind == "active" and not data["on"] for kind, data in events):
                break
            print("Interrupted by another window", flush=True)
        return events

    def perform(self, steps):
        for step in steps:
            if step.keys:
                self.keyboard.press(list(step.keys))
            if step.text:
                self.keyboard.write(step.text)
            time.sleep(step.pause)

    def swiping(self):
        """What a swipe does depends on the system, so this only shows whether
        something took the focus away."""
        for name, dx, dy in (("up", 0, -30), ("down", 0, 30), ("left", -30, 0), ("right", 30, 0)):
            start = [(40 + 12 * i - dx / 2, 60 - dy / 2) for i in range(3)]
            self.hand.glide(start, [(x + dx, y + dy) for x, y in start], 300, ease=True)
            self.hand.wait(1300)
            focus = [
                "gained" if d["on"] else "lost" for k, d in self.window.take() if k == "active"
            ]
            self.report(f"three-finger swipe {name}", None, f"focus: {focus or 'unchanged'}")

    def expect(self, name, got, wanted, detail=""):
        shown = " ".join("-".join(item) if isinstance(item, tuple) else item for item in got)
        self.report(name, got == wanted, ", ".join(filter(None, [shown or "nothing", detail])))

    def centre(self):
        """Park the pointer left of the middle. At a screen edge it may be over a dock."""
        for _ in range(3):
            self.hand.glide([(60, 20)], [(60, 110)], 150)
        self.hand.glide([(60, 80)], [(60, 45)], 300, ease=True)
        for _ in range(4):
            self.hand.glide([(100, 40)], [(20, 40)], 120)
        self.hand.glide([(20, 40)], [(35, 40)], 200, ease=True)
        self.hand.wait(300)
        self.window.take(0.1)


def travel(events):
    moves = [(data["x"], data["y"]) for kind, data in events if kind == "move"]
    return math.dist(moves[0], moves[-1]) if moves else 0


def clicks(events):
    return [(kind, data["button"]) for kind, data in events if kind in ("press", "release")]


def typed(events):
    return "".join(data["characters"] for kind, data in events if kind == "text")
