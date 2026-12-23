"""A laptop that only writes down what it is told, for tests and the dev server."""

from palmpad.keys import KEY_NAMES, Step
from palmpad.platforms import Platform


class FakeTouchpad:
    def __init__(self, width, height):
        self.size = (width, height)
        self.frames = []  # (time_ns, {contact id: (x, y)}, buttons)
        self.closed = False

    @property
    def fingers(self):
        return self.frames[-1][1] if self.frames else {}

    @property
    def buttons(self):
        return self.frames[-1][2] if self.frames else 0

    def apply(self, frame, time_ns):
        assert not self.closed
        assert not self.frames or time_ns >= self.frames[-1][0], "time went backwards"
        fingers = {c.id: (c.x, c.y) for c in frame.contacts if not c.cancelled}
        self.frames.append((time_ns, fingers, frame.buttons))

    def let_go(self, time_ns):
        self.frames.append((time_ns, {}, 0))

    def next_wake_ns(self):
        return None

    def wake(self, time_ns):
        raise AssertionError("never asked for")

    def close(self):
        self.closed = True


class FakeKeyboard:
    repeats_itself = True

    def __init__(self):
        self.held = set()
        self.log = []  # (key name, pressed)
        self.text = ""
        self.closed = False

    def plan(self, text):
        return [Step(text=character) for character in text]

    def press(self, changes):
        for name, down in changes:
            assert name in KEY_NAMES
            assert (name in self.held) != down, f"{name} repeated"
            (self.held.add if down else self.held.discard)(name)
            self.log.append((name, down))
            if (name, down) == ("Backspace", True):
                self.text = self.text[:-1]

    def repeat(self, name):
        assert name in self.held and not self.repeats_itself
        self.log.append((name, "repeat"))

    def write(self, text):
        self.text += text

    def close(self):
        assert not self.held, "keys left pressed"
        self.closed = True


class FakePlatform(Platform):
    name = "linux"

    def __init__(self):
        self.pads, self.keyboards = [], []

    def prepare(self):
        pass

    def open_touchpad(self, width, height):
        self.pads.append(FakeTouchpad(width, height))
        return self.pads[-1]

    def open_keyboard(self):
        self.keyboards.append(FakeKeyboard())
        return self.keyboards[-1]
