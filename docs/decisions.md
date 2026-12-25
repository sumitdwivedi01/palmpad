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

## 16. One finger can count as three (withdrawn, see 19)

Many Android phones take a screenshot when three fingers move down, and split the screen
when they move up. The phone's system does that before any app is asked, so neither a web
page nor an ordinary app can turn it off.

[A copy of Xiaomi's and Oppo's detection](https://review.statixos.com/changes/android_frameworks_base~10202/revisions/3/patch?download=&raw=)
from 2019 shows when it reacts: exactly three touches, all within half a second and 150 dp
of each other from top to bottom. A fourth touch, such as a resting palm, switches it off
until every finger has lifted. That explains why it happens only sometimes. Newer phones
may differ, so we don't rely on it.

Instead the "3 fingers" button in the top bar makes one finger count as three. It works
like Ctrl on the keyboard: tap it for one swipe, or hold it for several. The phone page
sends three contacts that move like the finger, so laptops need no update and use their own
gesture settings. They start in the middle of the virtual touchpad, where there is room in
every direction. This doesn't break the rule that the laptop decides what fingers mean: the
page still only says where fingers are.

When the phone takes a gesture with several fingers away, the page says how to do it with
one. It can only notice that on phones that also cancel the touches.

Rejected: a strip for one-finger swipes, because the bottom is where the palm lies, the top
leaves no room to swipe up, and the sides belong to Android's back gesture. Not tried: some
phones can block these gestures for chosen apps (Motorola's screenshot settings, the game
modes of Xiaomi, OnePlus and Realme), perhaps also for the installed page.

Impossible: making the phone see four touches when three fingers are down, which Sumit
would have liked best. The phone counts real touches before the page hears of them, and
events made by a page never leave it. Tried and removed: reporting four real fingers as
three. Three fingers are three and four are four.

## 17. Swipes are shorter than on a touchpad

Three fingers side by side take up most of a phone's width, so Sumit's fingers left the
screen before a sideways swipe was long enough. He asked for 3 cm to do what 5 cm did, on
the phone only, not on the laptop's own touchpad.

So with three or more fingers down, and with the "3 fingers" button, every movement counts
5/3 times (`SWIPE_GAIN` in `contacts.js`). One and two fingers are not affected. The page
does it, like the pointer speed, because it makes up for the small screen and then needs no
new laptop program. It starts after 1.3 mm, so that tapping with three fingers still works,
and what a finger has gained stays until it lifts, because giving it back would be a
movement.

Measured with libinput 1.31.1, the sum of what a desktop is told about a swipe (GNOME
changes the workspace at about 215, or earlier if the fingers are quick):

| Swipe with three fingers | Before | Now |
|---|---|---|
| 30 mm in 0.15 to 0.4 s | 294 | 491 |
| 50 mm in 0.4 s | 491 | 818 |
| 30 mm in 0.08 s, screen read 60 times a second | 198 | 331 |

In the last row the simple version got only 162: libinput takes a finger that speeds up by
more than 7 mm within 12 ms for a fault and ignores that movement. That is why the gain is
lower while the fingers speed up very quickly.

## 18. The hand tells what is palm, not only the size (25 December 2026)

Sumit found that with the palm down neither three fingers nor one were recognised, and that
the hint "Your phone took that gesture" came anyway. A touch used to be a palm if it began in
the rest or was large. But palms reach over the edge of the rest with a spot as small as a
finger, and some phones don't tell sizes. That spot counted as a finger: one finger scrolled,
two swiped, a tap did nothing.

Replayed in Chromium with real multi-touch, with palms in the rest, over its edge, up to
18 mm above it, spreading, rolling, landing late, and without sizes. Right were:

| | One finger | Two | Three | Tap | Pinch and others |
|---|---|---|---|---|---|
| Before | 4 of 18 | 4 of 18 | 3 of 11 | 1 of 7 | 5 of 5 |
| The same cases now | 18 | 18 | 11 | 7 | 5 |

Up to 25 mm above the rest (`REACH_MM`) a small touch is now the palm if

- it lay there for 200 ms when a finger landed at least 20 mm above it,
- it lands at least 20 mm below a finger that is already moving, or
- it lands together with the rest of the palm.

If it then goes more than 6 mm while the palm stays, it was a finger after all. A thumb that
lands together with the index finger is not affected, so pinching works while the palm rests.
When an earlier touch turns out to be the palm, the laptop hears of that before the new
finger. In one frame it would not be a tap.

**Three or more side by side are fingers**, within 200 ms and 25 mm of the next, even if flat
(13 mm) or if one lands up to 10 mm inside the rest. At least two must be above it, because a
palm can touch in several places too.

**Fingers survive a change of the screen's size.** The page lets go of everything then,
because positions jump, for example when the phone shows its bars. It used to ignore those
fingers until they lifted. Now they come back with their next movement, marked so that
lifting them can't be a tap.

## 19. No "3 fingers" button, no hint, and interrupted swipes are finished (25 December 2026)

Sumit found the button useless and the hint annoying. Three fingers should simply work.

After the phone takes the touches away, the page gets no more until every finger has lifted.
If three or more fingers had moved 2 mm, their direction is known, so the page moves them on
to 30 mm in at most 140 ms and lifts them. This bends the rule that the page only reports
fingers. It is here and not on the laptop because only the phone's system causes it, and
because then it needs no new laptop program. A new finger, leaving the page or losing the
connection stops it at once, and it can't click, because the fingers have moved too far for a
tap.

What remains: a phone that takes the fingers the moment they land. Then there is no direction
to go on, and only its settings help.

## 20. Scanning inside the app, with a button for everybody (25 December 2026)

Who had installed PalmPad still needed another app to scan a new code, and that could open a
browser tab instead of the installed app. Now "Scan code" is in the menu and wherever the
page asks for a code.

**The button is always there, and what it does is decided when it is tapped.** Sumit wanted
it that way. On a laptop it says to use a phone or tablet.

- *Phone or laptop?* By `(pointer: coarse)`: is a finger the main way to point? Not by the
  browser's name, because
  [Chrome on large tablets](https://developer.chrome.com/blog/desktop-mode) says it runs on
  Linux. Chrome's source (`pointer_device_android.cc`) puts the finger first on Android even
  with a mouse attached, and the mouse first on every other system.
- *Can it read codes?* Only browsers with `BarcodeDetector` can, which means Chrome and
  similar ones on Android. iPhones and Firefox get "use the camera app". A library for them
  would be the page's first, and nobody has tried PalmPad on an iPhone yet.

**Every second picture is looked at as a negative.** The terminal draws the code in its own
colours, so on a light background light and dark are swapped. Of 24 simulated photos of a
light terminal, two readers that don't try negatives read none, and 16 when they were given
the negative too. For a dark terminal it was 16 of 24 either way.

**Only PalmPad's codes do anything.** A code has to lead to the very page that scans it. The
page never opens an address from a code, so a fake one can't lead anywhere. Codes from
`palmpad --local` only fit the page that laptop serves; for those it points to the camera
app.

No picture is stored or sent. The camera goes off when a code is found, when the window is
closed and when the app is left.

## 21. The menu says which laptop is connected, and can disconnect (25 December 2026)

After scanning, the menu still offered "Scan code", and a small "6 ms" was the only sign of a
connection. To Sumit it looked as if nothing was connected. Now the menu begins with
"Connected to", the laptop's name and "Disconnect", and the button for scanning is called
"Connect to another laptop" there.

**Disconnected on purpose means disconnected.** The page remembers it, because Android reloads
pages in the background whenever it likes, and a phone in a pocket must not take over the
laptop again. Only "Connect again", scanning, or opening the link from a code ends it. A
reloaded or restored tab still has the old link in its address, so that doesn't count.

Disconnecting closes the connection. The laptop does what it always did when a phone leaves:
it lets go of everything at once and removes its virtual devices after 10 seconds. No new
message was needed, so older laptop programs work too. The pairing stays; `palmpad --new-key`
is still the way to lock a phone out.

## 22. No Android app for the three-finger problem (25 December 2026)

A real finger lying on the palm rest keeps the phone's own three-finger gesture quiet, so
Sumit asked whether an app could fake one, the way auto clickers do. It can't: Android cancels
a fake gesture as soon as a real touch arrives, and the other way round (`dispatchGesture`,
`MotionEventInjector.java`). Only a rooted phone could add a finger to the real touchscreen.

An app could do something else. From Android 14 on, an accessibility service can receive all
touches before the rest of the system (`setMotionEventSources`). Not tried on a phone. It
needs a permission with a frightening warning, makes the rest of the phone deaf while it is
on, and doesn't exist on iPhones. Sumit decided to stay with the web page: nothing to install
is worth more. The phone's settings can turn its gesture off.

## 23. Short gaps stay quiet, long ones get help (25 December 2026)

Whenever a phone woke up, a full screen said "Looking for your laptop" and offered to scan the
code, although the connection was back 0.4 s later. People would have scanned for nothing.

Now a gap has two parts. For 5 seconds (`HELP_AFTER_MS`) the screen only gets darker, with
"Reconnecting to" and the laptop's name, and even that waits 0.35 s, so waking up shows
nothing at all. Then "Can't find" the laptop, with what to do on it, and "Scan code" and
"Stop looking" as equals. The phone keeps trying, but lets its screen go dark.

Measured in Chromium, suspending the whole browser to imitate sleep:

| | Works again after | Messages before | Messages now |
|---|---|---|---|
| Phone slept 6 to 14 s | 0.4 s | "Looking for your laptop", "Scan code" | None |
| PalmPad started again on the laptop | 0.6 to 0.8 s | The same | "Reconnecting to", then help |

"Stop looking" is remembered like "Disconnect" (21). When another phone took over, nothing
tries again by itself, or two phones would keep pushing each other out.

A list of several laptops with their state was considered. Asking works: a paired laptop
answers in a few milliseconds without being taken over. Sumit left it out, because most people
use one laptop and the menu should stay simple.
