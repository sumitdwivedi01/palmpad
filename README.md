# PalmPad

Use your phone as your laptop's touchpad and keyboard, over Wi-Fi or a hotspot, with a
palm rest so your hand can lie on the phone. Works with Windows, macOS and Linux. Nothing
to install on the phone. The story behind it is on
[palmpad.vercel.app](https://palmpad.vercel.app/).

- **Touchpad.** Tap, scroll, pinch and swipe with three or four fingers. Linux and Windows
  11 see a real touchpad, so gestures do what you have already set up. On a Mac and older
  Windows, PalmPad recognises the gestures itself.
- **Keyboard.** Laptop keys with a touchpad above them. Tap Ctrl, Alt or Shift and then a
  key, or hold them.
- **Phone typing.** Your phone's own keyboard, with autocorrect, voice and any language.

**Status:** new on Windows and macOS. Tapping, dragging, scrolling, pinching and typing are
tested automatically on real machines with all three systems, but so far only the Linux
touchpad has been used by hand from a phone. [What was tested how](docs/status.md)

## Install

PalmPad finds out by itself which system you have.

**Windows 10 and 11**, in PowerShell:

```powershell
irm https://palmpad.vercel.app/install.ps1 | iex
```

**macOS and Linux**, in a terminal:

```bash
curl -fsSL https://palmpad.vercel.app/install.sh | sh
```

The same command updates PalmPad later. The installers
([Windows](website/install.ps1), [macOS and Linux](website/install.sh)) are short, if you
want to read them first; they also say how to remove it.

## Use

```bash
palmpad
```

Scan the QR code with the phone's camera, or with **Scan code** if PalmPad is already open
on the phone. Both devices must be on the same network; the
phone's own hotspot works. Use **Install app** in the phone's menu to keep the page: it
then opens without internet and reconnects by itself.

What your system asks the first time:

- **Windows:** whether PalmPad may use the network. Allow private *and* public networks,
  because Windows counts a phone's hotspot as public.
- **macOS:** to allow Terminal under *Privacy & Security, Accessibility*. No program may
  move the pointer without that. It then applies to everything you start from Terminal, so
  switch it off again if you stop using PalmPad.
- **Linux:** the installer may ask for your password, to allow virtual input devices.

| Option | What it does |
|---|---|
| `--local` | Open the page from this laptop instead of the website. Works without internet, but the browser warns the first time: choose *Advanced*, then *Proceed* |
| `--http` | Like `--local` without encryption or warning. Only for your own hotspot, because others on the network could read the pairing key |
| `--ip ADDRESS` | Use a different address in the QR code |
| `--port NUMBER` | Default is 47800 |
| `--new-key` | Forget every phone paired so far |

## If something doesn't work

- **The phone can't find the laptop.** Check that `palmpad` is running, that both are on the same network, and
  that a firewall lets UDP port 47800 in (TCP with `--local`). Some guest networks keep
  devices apart; the phone's hotspot always works. Then try `palmpad --local`.
- **Three-finger swipes take a screenshot or split the phone's screen** (Xiaomi, OnePlus,
  Oppo, Realme, Vivo and others). Turn that gesture off in the phone's settings; searching
  them for "three" or "screenshot" usually finds it. PalmPad finishes a swipe the phone
  interrupts, but it can't stop the phone from reacting too.
- **The palm triggers "swipe up for home".** Use Android's *app pinning* or three-button
  navigation.
- **Windows ignores PalmPad in one program.** That program probably runs as administrator.
- **Linux: "No permission to use /dev/uinput".** See below.
- **The phone says "Disconnected".** Somebody tapped **Disconnect** in the menu. It stays that
  way until you tap **Connect again** or scan the code.
- **iPhone:** untested. Safari follows five touches at most, and the palm uses some.
  *Share, Add to Home Screen* gives a full screen.

### Permission

On Linux, PalmPad needs write access to `/dev/uinput`. The installer sets this up. It lets
every program you run create input devices, not only PalmPad. To do it by hand, add this
rule once and restart:

```bash
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/70-palmpad.rules
```

## Security

Whoever has the link in the QR code can control the laptop, so keep it to yourself. The
connection is encrypted and direct; what you type and touch never goes through the
website. The key stays on the two devices, one phone can be connected at a time, and
without the key the laptop doesn't even answer.

## Work on it

Start with [AGENTS.md](AGENTS.md): what matters, the rules, the commands and where
everything is explained. `./start.sh` runs PalmPad from this folder on Linux and macOS,
`uv run palmpad` on every system.

## Contact

Sumit Dwivedi: [email](mailto:sumitdwivedi056@gmail.com),
[portfolio](https://sumitdwivedi.vercel.app/), [GitHub](https://github.com/sumitdwivedi01)
