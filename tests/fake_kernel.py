"""Stands in for uinput: replays events the way the kernel would and complains
about anything a real touchpad could not produce."""

from palmpad import touchpad as t
from palmpad.keyboard import CHARACTERS, KEYS

NAMES = {code: name for name, code in KEYS.items()}
PRINTED = {stroke: character for character, stroke in CHARACTERS.items()}
TOOLS = {code: count for count, code in t.TOOL_BY_COUNT.items()}


class FakeKernel:
    def __init__(self, max_x=2600, max_y=5200):
        self.max_x, self.max_y = max_x, max_y
        self.slot = 0
        self.fingers = {}  # slot -> [tracking id, x, y]
        self.keys = set()
        self.frames = []  # (time_ns, {slot: (x, y)}, keys)
        self.closed = False

    def emit(self, events, time_ns):
        assert events[-1] == (t.EV_SYN, t.SYN_REPORT, 0), "frame not terminated"
        if self.frames:
            assert time_ns >= self.frames[-1][0], "time went backwards"
        touched = set()
        for kind, code, value in events[:-1]:
            if kind == t.EV_KEY:
                assert (code in self.keys) != bool(value), f"key {code:#x} repeated"
                (self.keys.add if value else self.keys.discard)(code)
            elif code == t.ABS_MT_SLOT:
                assert 0 <= value < t.SLOTS
                self.slot = value
            elif code == t.ABS_MT_TRACKING_ID:
                assert self.slot not in touched, "slot lifted and reused in one frame"
                touched.add(self.slot)
                if value == -1:
                    del self.fingers[self.slot]
                else:
                    assert self.slot not in self.fingers, "slot already in use"
                    self.fingers[self.slot] = [value, None, None]
            elif code == t.ABS_MT_POSITION_X:
                assert 0 <= value <= self.max_x
                self.fingers[self.slot][1] = value
            elif code == t.ABS_MT_POSITION_Y:
                assert 0 <= value <= self.max_y
                self.fingers[self.slot][2] = value

        tools = [TOOLS[k] for k in self.keys if k in TOOLS]
        assert tools == ([len(self.fingers)] if self.fingers else []), "wrong finger count"
        assert (t.BTN_TOUCH in self.keys) == bool(self.fingers)
        assert all(None not in f for f in self.fingers.values()), "finger without a position"
        self.frames.append(
            (time_ns, {s: (f[1], f[2]) for s, f in self.fingers.items()}, frozenset(self.keys))
        )

    def close(self):
        self.closed = True


class FakeKeyboard:
    """Turns key events back into the text a US keyboard layout would give."""

    def __init__(self):
        self.held = set()
        self.log = []  # (key name, pressed)
        self.text = ""
        self.closed = False

    def emit(self, events, time_ns):
        assert events[-1] == (t.EV_SYN, t.SYN_REPORT, 0)
        for kind, code, value in events[:-1]:
            assert kind == t.EV_KEY and code in NAMES
            assert (code in self.held) != bool(value), f"{NAMES[code]} repeated"
            (self.held.add if value else self.held.discard)(code)
            self.log.append((NAMES[code], bool(value)))
            plain = not self.held & {KEYS["ControlLeft"], KEYS["AltLeft"], KEYS["MetaLeft"]}
            if value and plain:
                if code == KEYS["Backspace"]:
                    self.text = self.text[:-1]
                self.text += PRINTED.get((code, KEYS["ShiftLeft"] in self.held), "")

    def close(self):
        assert not self.held, "keys left pressed"
        self.closed = True
