# Product

## Goal

Use your laptop from wherever you are sitting, with the phone that is already in your
hand, as comfortably as with the laptop's own touchpad.

It started with a frustration: some small task on the laptop needs the mouse or keyboard,
and you have to leave your comfortable spot for it. Other apps solve this, but none let
the hand rest on the phone, and most need an app on the phone, an account or fiddly
pairing. The story in Sumit's own words is on [the website](https://palmpad.vercel.app/#story).

## Who it is for

Someone with a laptop across the room or connected to a TV: watching, reading, presenting,
doing small tasks. Not for games or precise drawing.

## What makes it different

1. **Palm rest.** The bottom of the screen ignores touches, so the hand can lie on the
   phone. The size is adjustable, from off to half of the screen. A palm that reaches a
   little over the edge doesn't count as a finger.
2. **A real touchpad.** The laptop gets fingers, not mouse movements, wherever the system
   allows it. Gestures and settings are the ones the user already knows.
3. **Nothing to install on the phone.** Scan a code, and it opens in the browser. It can
   be saved to the home screen.
4. **Private and direct.** Encrypted from phone to laptop, no account, no server between.

## Features

| Area | What it does |
|---|---|
| Touchpad | Move, tap, double tap, two-finger tap for right click, tap-and-slide or hold-and-slide to drag, scroll with glide, pinch to zoom, three- and four-finger swipes, with the palm resting. Swipes need 3 cm where a touchpad needs 5 |
| Keyboard | Laptop keys with a touchpad above them. Ctrl, Alt, Shift (and Cmd on a Mac) stay down after a tap until the next key. Symbols, F keys, volume, brightness and media keys |
| Phone typing | The phone's own keyboard with autocorrect, voice and any language, including emoji |
| Settings | Palm rest size, pointer speed, vibration, hold to drag |
| Connecting | QR code once, with the phone's camera app or with "Scan code" inside PalmPad, then it reconnects by itself, until somebody taps Disconnect. The menu names the laptop. If the laptop stays away for 5 seconds, the phone says what to do. Works on the phone's hotspot, with no internet once the page is saved |
| Systems | Windows 10 and 11, macOS, Linux with any desktop. Detected automatically, nothing to choose |

What three- and four-finger gestures do:

| System | Gestures |
|---|---|
| Linux, Windows 11 | Whatever the laptop's own touchpad is set to do |
| macOS | Up: Mission Control. Down: the app's windows. Sideways: the next space |
| Windows 10 and early Windows 11 | Up: Task View. Down: desktop. Sideways: next window with three fingers, next desktop with four |

## Known limits

- **The laptop needs a program.** No browser may move another computer's pointer.
- **On-screen laptop keys have US labels** and stand for key positions. With a French
  keyboard, the key labelled A types q. Phone typing is right with every layout.
- **Windows:** programs running as administrator ignore PalmPad, and so do the login
  screen and permission prompts. Windows allows this only to signed, installed programs.
- **macOS:** the user has to allow the terminal under Accessibility. macOS doesn't accept
  fingers from programs, so PalmPad recognises the gestures itself. Pinching uses an event
  Apple has not documented.
- **Linux:** the installer needs the password once, for one permission rule. On desktops
  without an input method that also don't accept text from programs (KDE Plasma without
  IBus or Fcitx, some X11 programs), characters missing from the keyboard layout, such as
  emoji, don't arrive.
- **Several keyboard layouts on Wayland:** desktops don't tell which one is active, so
  PalmPad assumes the first. X11, Windows and macOS are not affected.
- **iPhone:** untested. Safari follows five touches at most, including the palm.
- **Phones with their own three-finger gestures** (Xiaomi, OnePlus, Oppo, Realme, Vivo
  and others) take a screenshot or split the screen. No web page can turn that off, only
  the phone's settings. If the phone interrupts a swipe that has begun, PalmPad finishes it.
  If the phone takes the fingers before they have moved 2 mm, nothing happens.

## Decided against

- An app in the app stores: scanning a code is quicker, and a saved page works the same.
- A server that passes messages on: slower, and a promise about privacy we'd have to keep.
- Bluetooth: browsers can't act as a Bluetooth touchpad.
- Asking the user which system they have: the program knows.

## Links

Website [palmpad.vercel.app](https://palmpad.vercel.app/) ·
code [github.com/sumitdwivedi01/palmpad](https://github.com/sumitdwivedi01/palmpad) ·
contact <sumitdwivedi056@gmail.com>
