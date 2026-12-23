# Decisions

Why PalmPad is built the way it is. Newest last. Add an entry when you decide something
that someone could reasonably question, and say what you measured.

## 1. A web page on the phone, a program on the laptop

A page opens from a QR code and needs no store, account or update. The laptop needs a
program, because no browser may move another computer's pointer.

## 2. The laptop gets fingers, not mouse movements

Sending "move by 5 pixels" would be simpler, but then we would have to imitate every
gesture and setting. With fingers, the system does what the user has already set up. So
the phone sends raw positions in millimetres. Where a system refuses fingers, the laptop
program recognises gestures, not the phone, so there is one phone page for all systems.

## 3. The phone's clock decides when something happened

Wi-Fi delivers frames in bursts. libinput measures speed from event times and discards
jumps. A 30 mm glide delivered in bursts moved the pointer 190 px without correction and
382 px with it, the same as on a perfect connection.

## 4. Cancelled touches are held for 200 ms (Linux)

When a finger turns out to be a palm, or the phone takes the touch away, lifting it at
once would count as a tap. libinput's limit is 180 ms, so the contact stays, unmoving,
until it is older. Marking it as a palm instead doesn't work: libinput ignores that for
external touchpads.

## 5. The page comes from a website, the connection is direct

Served from the laptop, the page needs either no encryption or a certificate no browser
trusts, which means a frightening warning. From a website with a real certificate there is
none, and it can be installed. WebRTC then connects to the laptop, checked by the
fingerprint in the QR code, with no server in between. `--local` remains for places
without internet.

## 6. Vercel, and a public repository

Vercel was already in use for the portfolio, allows security headers, and publishes on
every push. The repository is public since 24 December 2026, because the installers
download from it and people can check what runs on their laptop.

## 7. The laptop decides what differs, the version stays 2

The page updates at once, the program only when its user does it. Raising the version
would lock out everyone who hasn't updated. New information is optional: a program that
doesn't send `os` is an old one, and those only ran on Linux.

## 8. No dependence on GNOME (24 December 2026)

Tapping used to need GNOME's setting. libinput turns tap-to-click on by itself for
touchpads **without buttons**, on every desktop, so the virtual touchpad has none now.
Buttons the phone holds down come from a separate device. It is on the "virtual" bus, so
"disable the touchpad while a mouse is connected" doesn't notice it.

The layout is read from Wayland or X11 instead of assuming US. On X11 we use `xkbcomp`,
because `libxkbcommon-x11` is missing on small desktops, while the X server itself needs
`xkbcomp`.

Checked on GNOME (real laptop), Sway with a German layout and Xorg with Openbox and a
French one.

## 9. Typing characters that have no key (Linux)

Ctrl+Shift+U and a number works in GTK programs and with IBus or Fcitx. Digits are typed
without Shift even on French keyboards: both know the key means a digit, and take letting
go of Shift for the end of the number. It needs 40 ms to settle, or characters swap
places. Sway and its relatives have no such input, but accept a keyboard from a program,
so we give them one with exactly the characters needed. GTK also ignores dead keys there,
even from real keyboards, so those characters go the same way.

## 10. Windows 11: a synthetic touchpad

`CreateSyntheticPointerDevice2` with `PT_TOUCHPAD` is documented by Microsoft
([guide](https://learn.microsoft.com/windows/win32/input-precisiontouchpad/precision-touchpad-guide))
and needs no driver. Found by experiment on Windows 11 build 26200:

- Every finger must be in every frame, lifted ones once with "lifted".
- Time must strictly increase, also within a millisecond.
- After one rejected frame all later ones fail. We then make a new device.
- A contact without the "confidence" flag is a palm: no click.
- Fingers that rest are repeated every 50 ms, as real touchpads do.

Windows Server 2025 has the function but refuses with error 50, and older versions don't
have it. Both use our own gestures.

## 11. macOS: events instead of fingers

macOS offers no virtual touchpad without a driver, which needs Apple's permission and a
paid account. Events made with CoreGraphics need only the Accessibility
permission. Scrolling uses the documented phase fields, so programs glide and bounce as
usual. Pinching uses undocumented event type 29, which several free tools rely on. If it
stops working, only pinching is lost.

## 12. Our own pointer acceleration equals libinput's

So PalmPad feels alike on all systems. Scrolling moves 16 px per mm. For 25 mm that is
about 390 px; GTK gives 370 px on GNOME, Windows 11's own touchpad 930 px.

## 13. Held keys

Linux desktops repeat a key that stays down. Windows and macOS leave that to the keyboard,
so a key pressed by a program does nothing more. `keyboard.py` then repeats it itself,
after 0.5 s and every 33 ms.

## 14. Installing with uv

[uv](https://docs.astral.sh/uv/) brings its own Python, needs no administrator, and works
the same on all systems. The same command updates. Python is fixed at 3.13: with 3.12 on
Windows a test connection hung on closing. `av` and `cryptography` must come ready-made
(`--no-build-package`), so Intel Macs get the last version that has one instead of failing
to compile.

The program is installed from `main`, not from releases, so there is one thing to publish.
If breaking changes ever become likely, switch to tagged releases.

## 15. Real machines for tests

Imitations of the kernel and of Windows catch logic errors, but only real systems show
what a tap does. GitHub's machines are free for public repositories and have real Windows
11 and macOS desktops, so every push performs gestures there. See [testing.md](testing.md).
