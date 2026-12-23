import argparse
import subprocess
import sys
import time

from palmpad import platforms

from .checks import Checks


def open_window():
    if sys.platform == "win32":
        from .window_win32 import Win32Window as Window
    elif sys.platform == "darwin":
        from .window_cocoa import CocoaWindow as Window
    else:
        from .window_gtk import GtkWindow as Window
    return Window()


def idle_seconds():
    """How long the laptop has not been used. Only GNOME tells."""
    call = "busctl --user call org.gnome.Mutter.IdleMonitor /org/gnome/Mutter/IdleMonitor/Core"
    call += " org.gnome.Mutter.IdleMonitor GetIdletime"
    out = subprocess.run(call.split(), capture_output=True, text=True).stdout.split()
    return int(out[1]) / 1000 if len(out) == 2 else 0


parser = argparse.ArgumentParser(prog="python -m tests.live")
parser.add_argument("--swipes", action="store_true", help="also try three-finger swipes")
parser.add_argument("--wait-idle", type=float, metavar="SECONDS", help="GNOME: start once unused")
parser.add_argument("--give-up", type=float, metavar="SECONDS", default=540)
args = parser.parse_args()

deadline = time.monotonic() + args.give_up
while args.wait_idle and idle_seconds() < args.wait_idle:
    if time.monotonic() > deadline:
        sys.exit("The laptop was in use the whole time; nothing was tested.")
    time.sleep(1)

platform = platforms.current()
platform.prepare()
window = open_window()
checks = Checks(platform, window, args.swipes)
window.run(checks)
failed = [name for passed, name, _ in checks.results if passed is False]
print(f"\n{len(failed)} failed: {', '.join(failed)}" if failed else "\nEverything worked.")
sys.exit(bool(failed))
