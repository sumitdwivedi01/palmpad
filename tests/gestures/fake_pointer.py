from palmpad.gestures import Phase


class FakePointer:
    def __init__(self):
        self.x = self.y = 0.0
        self.scrolled = [0.0, 0.0]
        self.glided = [0.0, 0.0]
        self.scale = 1.0
        self.log = []  # everything except movement, in order
        self.down = set()
        self._running = None  # the scroll or zoom that has begun and not ended

    def move(self, dx, dy):
        self.x += dx
        self.y += dy

    def button(self, button, down, clicks=1):
        assert (button in self.down) != down, "button repeated"
        (self.down.add if down else self.down.discard)(button)
        self.log.append(f"{'press' if down else 'release'} {button.name.lower()} {clicks}")

    def scroll(self, dx, dy, phase):
        self._phase("scroll", phase)
        total = self.glided if phase is Phase.GLIDE else self.scrolled
        total[0] += dx
        total[1] += dy

    def zoom(self, change, phase):
        self._phase("zoom", phase)
        self.scale *= 1 + change

    def swipe(self, fingers, direction):
        self.log.append(f"swipe {fingers} {direction.name.lower()}")

    def close(self):
        self.log.append("close")

    def _phase(self, kind, phase):
        glide = "glide " if phase in (Phase.GLIDE_BEGIN, Phase.GLIDE, Phase.GLIDE_END) else ""
        if phase in (Phase.CHANGE, Phase.GLIDE):
            assert self._running == glide + kind, "movement outside a gesture"
            return
        begins = phase in (Phase.BEGIN, Phase.GLIDE_BEGIN)
        assert self._running == (None if begins else glide + kind)
        self._running = glide + kind if begins else None
        self.log.append(f"{kind} {phase.name.lower()}")
