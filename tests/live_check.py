"""Checks the virtual touchpad against the real desktop.

    python3 -m tests.live_check [--wait-idle SECONDS]

Creates a real virtual touchpad, covers the screen with a window, performs each
gesture and reports what the desktop made of it. It moves the pointer, so leave
the laptop alone while it runs (about 25 seconds). Uses the system's Python
because it needs GTK 4.
"""

import argparse
import json
import math
import random
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from palmpad.clock import ClockMapper  # noqa: E402
from palmpad.protocol import UNITS_PER_MM, Contact, Frame  # noqa: E402
from palmpad.touchpad import Touchpad  # noqa: E402
from palmpad.keyboard import KEYS, pause_after, strokes  # noqa: E402
from palmpad.touchpad import EV_KEY, EV_SYN  # noqa: E402
from palmpad.uinput import KeyboardDevice, TouchpadDevice  # noqa: E402

WIDTH_MM, HEIGHT_MM = 65, 130
STEP = 0.008


def idle_seconds():
    out = subprocess.run(
        ["busctl", "--user", "call", "org.gnome.Mutter.IdleMonitor",
         "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor", "GetIdletime"],
        capture_output=True, text=True,
    ).stdout.split()
    return int(out[1]) / 1000 if len(out) == 2 else 0


class Hand:
    """Moves fingers on the virtual touchpad, in millimetres."""

    def __init__(self):
        self.sink = TouchpadDevice(WIDTH_MM * UNITS_PER_MM, HEIGHT_MM * UNITS_PER_MM)
        self.pad = Touchpad(self.sink, WIDTH_MM * UNITS_PER_MM, HEIGHT_MM * UNITS_PER_MM)

    def put(self, points, cancelled=False, stamp=None):
        contacts = tuple(
            Contact(i, round(x * UNITS_PER_MM), round(y * UNITS_PER_MM), cancelled)
            for i, (x, y) in enumerate(points)
        )
        self.pad.apply(Frame(0, 0, contacts), stamp or time.monotonic_ns())

    def tap(self, fingers=1):
        self.put([(15 + 15 * i, 40) for i in range(fingers)])
        time.sleep(0.05)
        self.put([])

    def glide(self, start, end, seconds, lift=True):
        steps = round(seconds / STEP)
        for step in range(steps + 1):
            k = step / steps
            k = k * k * (3 - 2 * k)  # ease in and out like a hand
            self.put([(a + (c - a) * k, b + (d - b) * k) for (a, b), (c, d) in zip(start, end)])
            time.sleep(STEP)
        if lift:
            self.put([])

    def jittery_glide(self, rebuild_time):
        """The same 30 mm glide, delivered in Wi-Fi-like bursts."""
        rng, clock = random.Random(7), ClockMapper()
        steps, begin, arrival = 60, time.monotonic(), 0.0
        for step in range(steps + 1):
            made = step * STEP
            delay = 0.03 if step > 5 and rng.random() < 0.3 else 0.001
            arrival = max(arrival, made + delay)
            time.sleep(max(0, begin + arrival - time.monotonic()))
            now = time.monotonic_ns()
            stamp = clock.map(round(made * 10_000), now)
            k = step / steps
            k = k * k * (3 - 2 * k)
            self.put([(15 + 30 * k, 40)], stamp=stamp if rebuild_time else now)
        self.put([])


class Check(Gtk.Application):
    def __init__(self, only=None):
        super().__init__(application_id="io.palmpad.LiveCheck")
        self.only = only
        self.events, self.results, self.lock = [], {}, threading.Lock()

    def log(self, kind, **data):
        with self.lock:
            self.events.append((time.monotonic(), kind, data))

    def take(self, wait=0.5):
        time.sleep(wait)
        with self.lock:
            events, self.events = self.events, []
        return events

    def do_activate(self):
        self.window = Gtk.ApplicationWindow(application=self, title="PalmPad check")
        self.window.set_child(
            Gtk.Label(label="PalmPad is testing its gestures.\nPlease leave the laptop alone for 25 seconds.")
        )
        self.window.fullscreen()
        self.window.connect("notify::is-active", lambda w, _: self.log("active", window="A", on=w.is_active()))

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda _, x, y: self.log("motion", x=x, y=y))
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect("scroll", lambda c, x, y: self.log("scroll", dx=x, dy=y, smooth=c.get_unit() == Gdk.ScrollUnit.SURFACE))
        scroll.connect("scroll-end", lambda _: self.log("scroll-end"))
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", lambda g, *_: self.log("press", button=g.get_current_button()))
        click.connect("released", lambda g, *_: self.log("release", button=g.get_current_button()))
        click.connect("unpaired-release", lambda *_: self.log("release", button=0))
        drag = Gtk.GestureDrag()
        drag.connect("drag-end", lambda _, x, y: self.log("drag", dx=x, dy=y))
        zoom = Gtk.GestureZoom()
        zoom.connect("scale-changed", lambda _, s: self.log("zoom", scale=s))
        for controller in (motion, scroll, click, drag, zoom):
            self.window.add_controller(controller)
        self.window.present()
        threading.Thread(target=self.run_checks, daemon=True).start()

    def run_checks(self):
        try:
            self.checks()
        except Exception as error:  # report, then always clean up
            self.results["stopped"] = repr(error)
        GLib.idle_add(self.quit)

    def checks(self):
        time.sleep(1.0)
        hand = Hand()
        try:
            time.sleep(1.5)
            self.centre(hand)
            hand.glide([(15, 30)], [(40, 40)], 0.5)
            moves = [d for _, k, d in self.take() if k == "motion"]
            if not moves or not self.window.is_active():
                state = f"{len(moves)} movements, focused: {self.window.is_active()}"
                raise RuntimeError(f"the test window is not in front ({state}), so nothing was clicked")
            self.results["move"] = f"{len(moves)} steps, {travel(moves):.0f} px"
            if self.only in (None, "gestures"):
                self.taps_and_scrolls(hand)
                self.jitter(hand)
            if self.only in (None, "typing"):
                self.typing(hand)
            if self.only in (None, "swipes"):
                self.swipes(hand)
        finally:
            hand.pad.release_all(time.monotonic_ns())
            time.sleep(0.25)
            hand.pad.expire(time.monotonic_ns())
            hand.sink.close()

    def taps_and_scrolls(self, hand):
        hand.tap(1)
        self.results["tap"] = buttons(self.take())
        hand.tap(2)
        self.results["two-finger tap"] = buttons(self.take())

        hand.put([(20, 40)])
        time.sleep(0.05)
        hand.put([(20, 40)], cancelled=True)
        time.sleep(0.25)
        hand.pad.expire(time.monotonic_ns())
        self.results["cancelled touch"] = buttons(self.take()) or "no click"

        hand.glide([(20, 40), (35, 40)], [(20, 65), (35, 65)], 0.35)
        scrolls = self.take(1.2)
        deltas = [d for _, k, d in scrolls if k == "scroll"]
        self.results["two-finger scroll"] = {
            "events": len(deltas),
            "smooth": all(d["smooth"] for d in deltas) and bool(deltas),
            "dy": round(sum(d["dy"] for d in deltas)),
            "dx": round(sum(d["dx"] for d in deltas)),
            "ended": any(k == "scroll-end" for _, k, _ in scrolls),
        }

        hand.glide([(28, 55), (37, 45)], [(12, 75), (53, 25)], 0.5)
        zooms = [d["scale"] for _, k, d in self.take() if k == "zoom"]
        self.results["pinch"] = f"{len(zooms)} steps, scale {zooms[-1]:.2f}" if zooms else None

        hand.tap(1)
        time.sleep(0.07)
        hand.glide([(20, 40)], [(40, 40)], 0.5)
        events = self.take(0.8)
        self.results["tap and drag"] = {
            "buttons": buttons(events),
            "drag px": [round(d["dx"]) for _, k, d in events if k == "drag"],
        }

    def jitter(self, hand):
        for name, rebuild in (("arrival times", False), ("rebuilt times", True)):
            self.centre(hand)
            hand.jittery_glide(rebuild)
            moves = [d for _, k, d in self.take() if k == "motion"]
            self.results[f"jittery 30 mm glide, {name}"] = f"{travel(moves):.0f} px"
        self.centre(hand)
        hand.glide([(15, 40)], [(45, 40)], 60 * STEP)
        moves = [d for _, k, d in self.take() if k == "motion"]
        self.results["clean 30 mm glide"] = f"{travel(moves):.0f} px"

    def typing(self, hand):
        field = self.on_screen(self.show_text_field)
        device = KeyboardDevice()

        def send(steps):
            for step in steps:
                if not self.window.is_active():
                    raise RuntimeError("the test window lost focus, so typing stopped")
                if step:
                    device.emit([*((EV_KEY, *change) for change in step), (EV_SYN, 0, 0)], time.monotonic_ns())
                time.sleep(pause_after(step))

        def content():
            time.sleep(0.5)
            return self.on_screen(lambda: field.get_buffer().get_property("text"))

        def shortcut(*names):
            codes = [KEYS[name] for name in names]
            send([[(code, 1)] for code in codes] + [[(code, 0)] for code in reversed(codes)])

        def clear():
            shortcut("ControlLeft", "KeyA")
            shortcut("Backspace")

        try:
            time.sleep(1.2)
            for name, text in {
                "typing, every symbol": "Hello, World! 0123456789 @#$%^&*()_+-=[]{};:'\"\\|,.<>/?`~",
                "typing, 200 characters at once": "the quick brown fox jumps " * 8,
                "typing, Hindi and emoji": "नमस्ते, आप कैसे हैं? 👍🏽 é ñ ₹500",
            }.items():
                send(strokes(text))
                got = content()
                self.results[name] = "exact" if got == text else {"wanted": text, "got": got}
                clear()
            self.results["Ctrl+A, Backspace"] = "cleared" if content() == "" else "not cleared"

            self.centre(hand)
            send(strokes("typing"))
            hand.glide([(15, 40)], [(35, 40)], 0.3)
            moves = [d for _, k, d in self.take() if k == "motion"]
            self.results["touchpad right after typing"] = f"{travel(moves):.0f} px"
        finally:
            device.close()

    def show_text_field(self):
        field = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.WORD)
        self.window.set_child(field)
        field.grab_focus()
        return field

    def on_screen(self, function):
        """Run something in the window's own thread and wait for its result."""
        done, box = threading.Event(), []

        def run():
            box.append(function())
            done.set()

        GLib.idle_add(run)
        done.wait(5)
        return box[0]

    def swipes(self, hand):
        # Desktops may ignore window-switching swipes over a full-screen window.
        GLib.idle_add(self.open_second_window)
        self.take(1.5)
        for name, (dx, dy) in {"left": (-30, 0), "right": (30, 0), "up": (0, -30), "down": (0, 30)}.items():
            self.results[f"three-finger swipe {name}"] = self.swipe(hand, 3, dx, dy)

    def open_second_window(self):
        self.window.unfullscreen()
        self.window.maximize()
        self.second = Gtk.ApplicationWindow(application=self, title="PalmPad check, window B")
        self.second.set_child(Gtk.Label(label="Second PalmPad test window"))
        self.second.connect("notify::is-active", lambda w, _: self.log("active", window="B", on=w.is_active()))
        self.second.maximize()
        self.second.present()

    def swipe(self, hand, fingers, dx, dy):
        x, y = 32 - dx / 2 - 12, 60 - dy / 2
        start = [(x + 12 * i, y) for i in range(fingers)]
        hand.glide(start, [(a + dx, b + dy) for a, b in start], 0.3)
        return [
            f"window {d['window']} {'gained' if d['on'] else 'lost'} focus"
            for _, k, d in self.take(1.3) if k == "active"
        ] or "no change"

    def centre(self, hand):
        """Park the pointer left of the middle. At a screen edge it may be over a dock."""
        for _ in range(2):
            hand.glide([(32, 20)], [(32, 110)], 0.15)
        hand.glide([(32, 80)], [(32, 45)], 0.3)
        for _ in range(3):
            hand.glide([(55, 40)], [(10, 40)], 0.12)
        hand.glide([(20, 40)], [(35, 40)], 0.2)
        self.take(0.4)


def travel(moves):
    return math.dist((moves[0]["x"], moves[0]["y"]), (moves[-1]["x"], moves[-1]["y"])) if moves else 0


def buttons(events):
    return [f"{k} {d['button']}" for _, k, d in events if k in ("press", "release")]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait-idle", type=float, default=0)
    parser.add_argument("--give-up", type=float, default=540)
    parser.add_argument("--only", choices=["gestures", "typing", "swipes"])
    args = parser.parse_args()
    deadline = time.monotonic() + args.give_up
    while idle_seconds() < args.wait_idle:
        if time.monotonic() > deadline:
            sys.exit("The laptop was in use the whole time; nothing was tested.")
        time.sleep(1)
    app = Check(args.only)
    app.run([])
    print(json.dumps(app.results, indent=1))
