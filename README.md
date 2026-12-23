# PalmPad

Use your phone as your laptop's touchpad, over Wi-Fi or a hotspot, with a palm
rest at the bottom so your hand can lie on the phone.

The laptop sees a real multitouch touchpad, not a remote-controlled mouse. Tap,
scroll, pinch and three- or four-finger swipes do whatever your built-in
touchpad does, using the settings you already have.

**Status:** working prototype for Linux. Nothing to install on the phone. One-,
two- and three-finger gestures were checked on Ubuntu 26.04 (GNOME 50, Wayland)
with simulated fingers. Four-finger gestures, other desktops and real phones are
untested.

## Start

```bash
./start.sh
```

Scan the QR code with the phone's camera. Both devices must be on the same
network; the phone's own hotspot works.

The first time, the browser warns that the connection is not private, because the
laptop made its own certificate. Choose **Advanced**, then **Proceed**, and tap
**Start**.

| Option | What it does |
|---|---|
| `--ip ADDRESS` | Use a different address in the QR code |
| `--port NUMBER` | Default is 47800 |
| `--new-key` | Forget every phone paired so far |
| `--http` | No encryption and no browser warning. Only for your own hotspot, because others on the network could read the pairing key |

### Needs

- Linux with libinput (GNOME, KDE and most others), on Wayland or X11
- Python 3.11 or newer with `venv`, and `openssl`

### Permission

PalmPad needs write access to `/dev/uinput`. If it says it has none, add this rule
once and then log out and in:

```bash
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/70-palmpad.rules
```

If a firewall is on, allow TCP port 47800.

## Phone settings worth changing

The phone's own gestures run before any web page sees the touch:

- **Three-finger screenshot** (common on Xiaomi, OnePlus, Oppo, Realme and Vivo):
  turn it off, or it will take over three-finger swipes.
- **Swipe up for home:** if your palm triggers it, use Android's *app pinning* or
  switch to three-button navigation.
- **iPhone:** Safari follows five touches at most, and the palm uses some of them.
  Use *Share, Add to Home Screen* for full screen.

## How it works

```
phone browser                    laptop
touches -> palm filter -> WebSocket -> clock mapper -> touchpad -> /dev/uinput -> libinput
           contacts.js    protocol.py  clock.py        touchpad.py  uinput.py
```

- **Palm rest.** A touch that starts in the rest is ignored until it lifts, even if
  it slides up. Large contacts above the rest are treated as palms too.
- **Steady movement over unsteady Wi-Fi.** libinput works out finger speed from event
  times and discards movement that looks like a hardware glitch. Wi-Fi delivers
  events in bursts, so PalmPad stamps each one with the time it happened on the phone.
  In `live_check`, a 30 mm glide delivered in bursts moved the pointer 190 px without
  this and 382 px with it, the same as on a perfect connection.
- **Real size.** Tap and swipe thresholds are in millimetres, so the phone reports its
  physical size.
- **No stray clicks.** If the phone's system interrupts a touch, or the connection
  drops, fingers are released slowly enough that they never count as a tap.

Only `uinput.py` is specific to Linux.

### Security

Whoever has the link in the QR code can control the laptop. The connection is
encrypted, the key stays on the two devices (`~/.config/palmpad`), one phone can be
connected at a time, and other websites are refused.

## Development

```bash
~/.local/share/palmpad/venv/bin/pip install -r requirements-dev.txt
~/.local/share/palmpad/venv/bin/python -m pytest
node --test tests/contacts.test.mjs
```

- `python -m tests.dev_server` runs the page against a recording touchpad, so nothing
  on the laptop moves.
- `python3 -m tests.live_check` performs every gesture on the real desktop and reports
  what happened. Leave the laptop alone while it runs.

## Next

- Start at login and reconnect by itself
- Native Android app: no browser warning, no clash with system gestures
- Windows: its public input-injection function accepts touch and pen but not touchpad,
  so it needs either a signed driver or keyboard shortcuts standing in for swipes
