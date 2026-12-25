# Architecture

## The whole path of a touch

```
PHONE  palmpad/web, served from the website               LAPTOP  palmpad/
                                                          
touches ─ pad.js ─ contacts.js ─┐                        ┌─ laptop.py ─ pad.py ──────┐
                  (palm filter) │    WebRTC data channel │  (pairing,   (order, clock)│
                                ├─ link.js ──────────────┤   one phone               ▼
keys ──── keys.js ──────────────┤    or WebSocket        │   at a time)   platforms/<system>/
text ──── typing.js ────────────┘    (--local)           └─ keyboard.py ───► Touchpad
                                                            (pace)          KeyboardDevice
```

1. `contacts.js` decides which touches are fingers. The rest are palms and stay on the
   phone. Near the rest it goes by what the hand does, see
   [decision 18](decisions.md#18-the-hand-tells-what-is-palm-not-only-the-size-25-december-2026).
   If the phone takes three fingers away in mid-swipe, it finishes the swipe.
2. Every frame lists all fingers with their positions in 1/40 mm and the phone's time. A
   lost frame does no harm, because the next one is complete. With three or more fingers
   the positions run ahead of the fingers, so swipes can be shorter. The phone's screen
   lies in the middle of a larger virtual touchpad, which leaves room for that.
3. `connections/` hands messages to `laptop.py`, which checks the key and lets one phone
   at a time through.
4. `pad.py` drops frames that arrive out of order, and uses `clock.py` to work out when
   the phone made each one. Wi-Fi delivers in bursts; without this the pointer lurches.
5. The system's `Touchpad` turns the frame into input.

## Files

| Path | Job |
|---|---|
| `cli.py`, `pairing.py`, `store.py`, `network.py` | Start, QR code, saved key and certificates, the laptop's addresses |
| `laptop.py` | Handshake, messages, what happens when a phone comes, goes or is replaced |
| `connections/direct.py` | WebRTC without a server: the normal way |
| `connections/local.py` | Serves the page from the laptop and uses a WebSocket: `--local`, `--http` |
| `protocol.py` | The messages. The docstring is the specification |
| `clock.py`, `pad.py` | Phone time to laptop time; frames to the touchpad |
| `keys.py`, `keyboard.py` | Key names, steps of typing; pacing them |
| `platforms/base.py` | What a system has to provide: `Platform`, `Touchpad`, `KeyboardDevice` |
| `platforms/linux`, `windows`, `macos` | One folder per system. `system.py` is the entrance |
| `gestures/` | Our own gesture recognition, for systems that don't take fingers |
| `web/` | The phone page. `app.js` screens and connection, `pad.js` touch surface, `contacts.js` palm filter, `keys.js` laptop keys, `typing.js` phone keyboard, `sticky.js` keys that stay down after a tap, `link.js` connection and what a code means, `scan.js` reading the code with the camera, `systems.js` what differs per system, `sw.js` offline copy |
| `website/` (top level) | About page, installers, `build.sh` that puts the site together |

## Connecting

Browsers refuse plain connections from a website to a laptop and warn about self-made
certificates. WebRTC avoids both. Normally it needs a server to introduce the two sides;
here the QR code does that. It contains the key, the fingerprint of the laptop's
certificate, its addresses and the port, all after the `#`, which browsers never send to
a website. `link.js` writes the laptop's side of the introduction itself, which works
because that side never changes: one UDP port (47800), one certificate, and a password
made from the key. Without the key a stranger gets no reply at all. The phone proves
itself a second time in its first message, inside the encrypted channel.

`touch` is a channel that neither orders nor repeats. `control` carries everything that
must arrive: keys, text, pings.

`direct.py` uses internals of aiortc, so `pyproject.toml` pins its version. When you raise
it, run `tests/test_direct.py` and connect a real browser.

## Input on each system

### Linux

Virtual devices in the kernel, through `/dev/uinput`. Every desktop, on Wayland or X11,
reads them like hardware, so nothing depends on GNOME, KDE or others.

- `touchpad.py` produces what a multitouch touchpad sends. `uinput.py` explains which
  properties make libinput treat it well. The important one: the touchpad has **no
  buttons**, because libinput then turns tap-to-click on by itself.
- Buttons the phone holds down go through a second device, a mouse with nothing but
  buttons.
- Typing presses keys, so it needs the user's layout. `layout.py` reads it from the
  desktop (`wayland.py` or `x11.py`) and reverses it, dead keys included.
- Characters without a key: `wayland.TextKeyboard` where the desktop allows it (Sway,
  Hyprland, niri, COSMIC), else Ctrl+Shift+U and the character's number, which IBus,
  Fcitx and GTK understand.

### Windows

- `touchpad.py`, `user32.py`: Windows 11 accepts a touchpad from programs
  (`CreateSyntheticPointerDevice2`). Windows then recognises the gestures.
- `pointer.py`: older versions don't, so `gestures/` does it, with mouse input, wheel and
  shortcuts. `system.py` tries the first and falls back to the second.
- Keys go in by position, text as characters, so the layout doesn't matter.

### macOS

- `quartz.py` has the system functions, called through ctypes, so there is no dependency.
- `pointer.py` creates the events a trackpad causes: scrolling with phases and glide,
  pinching, and Mission Control's shortcuts for swipes. `gestures/` recognises them.
- macOS asks the user for permission once. `system.py` waits for it and explains.

### Our own gestures

`gestures/touchpad.py` decides between pointing, scrolling, zooming and swiping,
`clicks.py` handles taps and drags, `motion.py` has the pointer acceleration (libinput's
curve) and glide. The result goes to a `Pointer`, which is all a system has to implement.

## How to add

- **A system:** a folder in `platforms/` with a `Platform` in `system.py`, chosen in
  `platforms/__init__.py`. If it takes fingers, implement `Touchpad`; if not, implement
  the smaller `Pointer` and wrap it in `GestureTouchpad`. Add its key table to
  `test_key_tables.py`, a window to `tests/live`, a row in `web/systems.js`, and a runner
  in `.github/workflows/tests.yml`.
- **A key:** its name in `keys.py`, its number in each system's `keycodes.py`
  (`test_key_tables.py` complains until all have it), its place in `web/keys.js`.
- **A gesture on macOS and older Windows:** recognise it in `gestures/touchpad.py`, add it
  to `Pointer`, and carry it out in both `pointer.py` files. Linux and Windows 11 have
  their own.
- **A setting on the phone:** `settings` in `web/app.js`, its control in `index.html`.
- **A message:** describe it in `protocol.py` and handle it in `laptop.py`. Think of the
  old program that doesn't know it.
- **A file of the phone page:** also list it in `sw.js`, or the saved app breaks offline.
