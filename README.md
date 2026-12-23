# PalmPad

Use your phone as your laptop's touchpad and keyboard, over Wi-Fi or a hotspot,
with a palm rest so your hand can lie on the phone.

- **Touchpad.** The laptop sees a real multitouch touchpad, not a remote-controlled
  mouse. Tap, scroll, pinch and three- or four-finger swipes do whatever your
  built-in touchpad does, using the settings you already have.
- **Keyboard.** Laptop keys with a touchpad above them. Tap Ctrl, Alt or Shift and
  then a key, or hold them. Symbols, function, volume and brightness keys are one
  tap away.
- **Phone typing.** Type with the phone's own keyboard, including autocorrect, voice
  and other languages.

**Status:** works on Ubuntu 26.04 (GNOME 50, Wayland). The touchpad with palm rest
has been used on a real phone. The keyboard, phone typing and `--website` have been
tested on that desktop, but not from a phone yet. Other desktops and four-finger
gestures are untested.

## Start

```bash
./start.sh
```

Scan the QR code with the phone's camera. Both devices must be on the same
network; the phone's own hotspot works.

There are two ways to open the page:

| | `./start.sh` | `./start.sh --website` |
|---|---|---|
| The page comes from | this laptop | the PalmPad website |
| Browser warning | the first time: choose **Advanced**, then **Proceed** | none |
| Install as an app | no | yes, and it opens without internet |
| Connection | encrypted WebSocket | encrypted WebRTC, straight to the laptop |

The website only delivers the page. What you type and touch goes directly from the
phone to the laptop in both cases.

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

If a firewall is on, allow port 47800: TCP, or UDP with `--website`.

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
phone                                 laptop
touches -> palm filter --+         +-> clock mapper -> touchpad --+
           contacts.js   |  link   |   clock.py        touchpad.py|
                         +---------+                              +-> /dev/uinput
keys, text --------------+         +-> keyboard ------------------+
keys.js, typing.js                     keyboard.py                  uinput.py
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

- **No certificate warning.** With `--website`, the QR code carries the fingerprint of
  the laptop's certificate. The browser checks that instead of asking a certificate
  authority, so no server is needed to set up the connection. See `direct.py`.
- **Late packets don't hold up new ones.** Direct connections send touches without
  waiting for lost ones. Every frame lists all fingers, so the next one corrects it.
- **Typing in any language.** Phone keyboards rewrite words after typing them, so the
  text field is compared before and after each change. Characters that aren't on a US
  keyboard are entered by their code, which needs IBus (standard on GNOME).

Only `uinput.py` is specific to Linux. Typing assumes the laptop uses a US layout.

### Security

Whoever has the link in the QR code can control the laptop. The connection is
encrypted, the key stays on the two devices (`~/.config/palmpad`), and one phone can
be connected at a time. Without the key, a direct connection gets no reply at all.

## Development

```bash
~/.local/share/palmpad/venv/bin/pip install -r requirements-dev.txt
~/.local/share/palmpad/venv/bin/python -m pytest
node --test tests/*.test.mjs
```

- `python -m tests.dev_server` runs the page against recording devices, so nothing on
  the laptop moves.
- `python3 -m tests.live_check` performs gestures and typing on the real desktop and
  reports what happened. Leave the laptop alone while it runs.

## Next

- Start at login and reconnect by itself
- Windows: its public input-injection function accepts touch and pen but not touchpad,
  so it needs either a signed driver or keyboard shortcuts standing in for swipes
