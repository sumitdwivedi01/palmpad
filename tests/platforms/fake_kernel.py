"""Stands in for uinput: replays events the way the kernel would and complains
about anything a real device could not produce."""

from palmpad.platforms.linux import evdev as e
from palmpad.platforms.linux.keycodes import KEYCODES
from palmpad.platforms.linux.touchpad import SLOTS, TOOL_BY_COUNT

NAMES = {code: name for name, code in KEYCODES.items()}
TOOLS = {code: count for count, code in TOOL_BY_COUNT.items()}


class FakePadDevice:
    def __init__(self, max_x=2600, max_y=5200):
        self.max_x, self.max_y = max_x, max_y
        self.slot = 0
        self.fingers = {}  # slot -> [tracking id, x, y]
        self.keys = set()
        self.frames = []  # (time_ns, {slot: (x, y)}, keys)
        self.closed = False

    def emit(self, events, time_ns):
        assert events[-1] == e.END_OF_FRAME, "frame not terminated"
        if self.frames:
            assert time_ns >= self.frames[-1][0], "time went backwards"
        touched = set()
        for kind, code, value in events[:-1]:
            if kind == e.EV_KEY:
                assert (code in self.keys) != bool(value), f"key {code:#x} repeated"
                (self.keys.add if value else self.keys.discard)(code)
            elif code == e.ABS_MT_SLOT:
                assert 0 <= value < SLOTS
                self.slot = value
            elif code == e.ABS_MT_TRACKING_ID:
                assert self.slot not in touched, "slot lifted and reused in one frame"
                touched.add(self.slot)
                if value == -1:
                    del self.fingers[self.slot]
                else:
                    assert self.slot not in self.fingers, "slot already in use"
                    self.fingers[self.slot] = [value, None, None]
            elif code == e.ABS_MT_POSITION_X:
                assert 0 <= value <= self.max_x
                self.fingers[self.slot][1] = value
            elif code == e.ABS_MT_POSITION_Y:
                assert 0 <= value <= self.max_y
                self.fingers[self.slot][2] = value

        tools = [TOOLS[k] for k in self.keys if k in TOOLS]
        assert tools == ([len(self.fingers)] if self.fingers else []), "wrong finger count"
        assert (e.BTN_TOUCH in self.keys) == bool(self.fingers)
        assert all(None not in f for f in self.fingers.values()), "finger without a position"
        self.frames.append(
            (time_ns, {s: (f[1], f[2]) for s, f in self.fingers.items()}, frozenset(self.keys))
        )

    def close(self):
        self.closed = True


class FakeMouseDevice:
    def __init__(self):
        self.buttons = set()
        self.closed = False

    def emit(self, events, time_ns):
        assert events[-1] == e.END_OF_FRAME
        for kind, code, value in events[:-1]:
            assert kind == e.EV_KEY and code in (e.BTN_LEFT, e.BTN_RIGHT)
            assert (code in self.buttons) != bool(value), f"button {code:#x} repeated"
            (self.buttons.add if value else self.buttons.discard)(code)

    def close(self):
        self.closed = True


class FakeKeyboardDevice:
    """Turns key events back into the text a keyboard layout would give."""

    MODIFIERS = ("ShiftLeft", "AltRight")

    def __init__(self, layout):
        self.printed = {strokes: character for character, strokes in layout.items()}
        self.most_strokes = max(len(strokes) for strokes in self.printed)
        self.held = set()
        self.pressed = []
        self.waiting = ()
        self.text = ""

    def emit(self, events, time_ns):
        assert events[-1] == e.END_OF_FRAME
        for kind, code, value in events[:-1]:
            assert kind == e.EV_KEY
            name = NAMES[code]
            assert (name in self.held) != bool(value), f"{name} repeated"
            (self.held.add if value else self.held.discard)(name)
            if value:
                self.pressed.append(name)
                if "ControlLeft" not in self.held:
                    self._type(name)

    def _type(self, name):
        modifiers = tuple(m for m in self.MODIFIERS if m in self.held)
        self.waiting += ((name, modifiers),)
        if self.waiting in self.printed:
            self.text += self.printed[self.waiting]
        elif name not in self.MODIFIERS and len(self.waiting) < self.most_strokes:
            return  # a dead key: wait for the next one
        self.waiting = ()

    def close(self):
        pass
