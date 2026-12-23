"""Linux. Needs GTK 4, so run it with the system's Python."""

import threading
import time

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from .window import Window  # noqa: E402

BUTTONS = {1: "left", 2: "middle", 3: "right"}
# What GTK's own scrolled views make of the numbers in scroll events (measured on
# GNOME; other desktops give bigger numbers for the same movement).
TOUCHPAD_PIXELS, WHEEL_PIXELS = 4.3, 53


class GtkWindow(Window):
    def run(self, script):
        self._app = Gtk.Application(application_id="io.palmpad.LiveCheck")
        self._app.connect("activate", lambda _: self._open(script))
        self._app.run([])

    def _open(self, script):
        self._window = Gtk.ApplicationWindow(application=self._app, title="PalmPad check")
        self._window.set_child(
            Gtk.Label(label="PalmPad is testing.\nPlease leave the laptop alone for 30 seconds.")
        )
        self._window.connect("notify::is-active", lambda w, _: self.log("active", on=w.is_active()))
        self._listen(self._window)
        self._window.fullscreen()
        self._window.present()

        def work():
            try:
                script()
            finally:
                GLib.idle_add(self._app.quit)

        threading.Thread(target=work, daemon=True).start()

    def start_typing(self):
        def show():
            field = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD)
            field.get_buffer().connect(
                "insert-text", lambda _b, _i, text, _l: self.log("text", characters=text)
            )
            self._window.set_child(field)
            field.grab_focus()

        GLib.idle_add(show)
        time.sleep(1.2)  # until input methods know about the field

    def _listen(self, window):
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda _, x, y: self.log("move", x=x, y=y))
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect("scroll", self._scrolled)
        click = Gtk.GestureClick(button=0)
        click.connect(
            "pressed", lambda g, *_: self.log("press", button=BUTTONS.get(g.get_current_button()))
        )
        click.connect(
            "released",
            lambda g, *_: self.log("release", button=BUTTONS.get(g.get_current_button())),
        )
        click.connect(
            "unpaired-release",
            lambda _g, _x, _y, button, *_: self.log("release", button=BUTTONS.get(button)),
        )
        zoom = Gtk.GestureZoom()
        self._scale = 1.0
        zoom.connect("begin", lambda *_: setattr(self, "_scale", 1.0))
        zoom.connect("scale-changed", self._zoomed)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        for controller in (motion, scroll, click, zoom, keys):
            controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            window.add_controller(controller)

    def _scrolled(self, controller, dx, dy):
        smooth = controller.get_unit() == Gdk.ScrollUnit.SURFACE
        unit = TOUCHPAD_PIXELS if smooth else WHEEL_PIXELS
        self.log("scroll", dx=-dx * unit, dy=-dy * unit)
        return True

    def _zoomed(self, _, scale):
        self.log("zoom", change=scale / self._scale)
        self._scale = scale

    def _key(self, _controller, keyval, _code, state):
        if state & Gdk.ModifierType.CONTROL_MASK and not state & Gdk.ModifierType.SHIFT_MASK:
            self.log("shortcut", key=Gdk.keyval_name(keyval).lower())
        return False
