# Testing

| What | Command | Touches your computer? |
|---|---|---|
| Laptop program | `uv run pytest -q` | No. Works on every system |
| Phone page logic | `node --test tests/web/*.test.mjs` | No |
| Phone page by hand | `uv run python -m tests.dev_server` | No, a pretend laptop records what it is told |
| Real gestures and typing | `python3 -m tests.live` | **Yes**, for about 40 seconds |
| An installed copy | `python tests/live/start.py path/to/palmpad` | Starts and stops the program |

All of it runs for every push on GitHub Actions
([results](https://github.com/sumitdwivedi01/palmpad/actions)), on Ubuntu, Windows and
macOS.

## Unit tests

`fakes.py` is a laptop that only writes down what it is told. `platforms/fake_kernel.py`
and the `FakeDevice` in `test_windows_touchpad.py` refuse what the Linux kernel and
Windows refuse. `hand.py` moves fingers in millimetres, on a clock of its own or the real
one; the gesture tests and the live check share it. Random input is part of the tests for
every touchpad, because dropped frames and vanished phones come in every order.

`test_direct.py` connects to the real port the way a browser does.

## Live check

`tests/live` opens a window over the whole screen, performs gestures and typing through
the same classes the program uses, and compares what the window received. The checks are
in `checks.py`; `window_*.py` are the native windows.

- Linux needs GTK 4 for Python (`python3-gi`, `gir1.2-gtk-4.0`) and the system's own
  Python: `python3 -m tests.live`.
- Windows: `uv run python -m tests.live`.
- macOS: `uv run --with pyobjc-framework-Cocoa python -m tests.live`. Allow the terminal
  under Accessibility first. For Intel Macs see the longer command in `tests.yml`.
- `--swipes` adds three-finger swipes, which leave the test window.
- `--wait-idle 8` (GNOME) waits until nobody has used the laptop for 8 seconds.

GitHub's Macs with Apple chips are sometimes so busy that jobs give up after 15 minutes
("not acquired by Runner"). That is not a failure of PalmPad; the Intel Mac runs the same
check and usually starts at once. Every push cancels the runs before it, so push rarely
while you wait.

`desktops/sway.sh` and `xorg.sh` start a whole desktop first. They take over every input
device, so they are only for test machines.

## The phone page against a pretend laptop

`python -m tests.dev_server macos` makes the phone believe it controls a Mac. Open
`http://localhost:47802/app/#dev`. `/recorded` shows what arrived. `/pairing` gives the
part after `#` for a direct connection.

## What only a person can test

No machine has a hand. After changes to touch handling, use a real phone for a few
minutes and look for:

- the palm resting, sliding up a little and rolling while a finger moves
- stray clicks when lifting several fingers
- the feel of slow, precise movement and of long scrolls
- the phone's own gestures getting in the way
- walking away from the Wi-Fi and coming back

[status.md](status.md) says what has been checked by hand so far.
