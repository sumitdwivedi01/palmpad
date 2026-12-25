# Status

Last updated: 25 December 2026, version 0.4.0. Keep this page true; it is where every
session starts.

## Now

PalmPad works on Linux, Windows and macOS, and picks the right way by itself. The website
and the phone page are live, the repository is public, and one command installs or updates
the laptop program.

## What was tested how

| | By a person with a phone | Automatically, real gestures on a real system |
|---|---|---|
| Touchpad, palm rest, Linux with GNOME | Yes, by Sumit, on Ubuntu 26.04 (an earlier version) | Yes, on the same laptop |
| Keyboard, phone typing, website connection | **Not yet** | Yes |
| Sway (Wayland), Openbox (X11) | Not yet | Yes, with German and French keyboards |
| KDE Plasma, XFCE, Cinnamon | Not yet | No. They use the same libinput as those above |
| Windows 11 (build 26200, ARM) with its own touchpad gestures | Sumit used it on Windows: works well, except with the palm down. Version not noted | Yes, including three-finger swipes |
| Windows with PalmPad's own gestures | Not yet | Yes, on Windows Server 2025; not on Windows 10 itself |
| macOS 15 and 26, Apple chips | Sumit used it on a Mac: the same. Version not noted | Yes |
| macOS 15, Intel | Not yet | Yes. Swipes were also seen opening Mission Control and the app's windows, and the volume keys work |
| Installers | Not yet | Yes, on all three systems, Intel Macs included |
| Shorter swipes with three and four fingers | **Not yet** | The page's own output, given to libinput 1.31.1: 30 mm do what 50 mm did |
| One to four fingers and taps with a resting palm, and swipes the phone interrupts | Sumit tried the live page on 25 December 2026 with the palm down: works. Nothing said about interrupted swipes or four fingers | In Chromium with real multi-touch, against a pretend laptop: 84 different hands |
| Scanning the code inside PalmPad | Yes, by Sumit, on the live page, 25 December 2026. Tablets and light terminals not yet | In Chromium with a filmed terminal as camera and another reader: dark, light and tilted codes, changing laptops, wrong and fake codes, no permission, closing, laptops |
| Disconnecting, staying disconnected, connecting again | **Not yet** | In Chromium against a pretend laptop, with reloads, new links and a finger still down |
| Reconnecting after sleep, restarts and long gaps, "Stop looking" | **Not yet** | In Chromium against a pretend laptop, 18 checks, with the browser suspended to imitate sleep |
| Four-finger gestures, brightness and media keys | Not yet | Only their recognition |
| iPhone | Not yet | No |

## Try next, with a real phone

1. Lock and unlock the phone while connected: does any message appear? Stop PalmPad on the
   laptop and start it again.
2. Disconnect, lock the phone for a while and open PalmPad again: still disconnected? Then
   connect again. Scan a code on a light terminal, and with a tablet.
3. Swipe with three and four fingers: is 3 cm right? If not, change `SWIPE_GAIN` in
   `contacts.js`. Also try with the phone's own three-finger screenshot turned on and off.
4. Linux: update, then use the keyboard and phone typing for a while.
5. Windows 11 laptop: install, answer the network question with both boxes ticked, try
   scrolling, pinching and three-finger swipes.
6. Mac: install, allow Terminal under Accessibility, try the same.

Write down what feels wrong, with the system and phone model, under "Known problems".

## Known problems

- Sumit's phone sometimes takes a screenshot or splits the screen on three-finger swipes
  (24 December 2026). The laptop now does its part anyway if the fingers had begun to move,
  but the phone still does its own. Only the phone's settings turn that off. The phone's
  model isn't written down yet.

Limits that are by design are in [product.md](product.md#known-limits).

## Ideas, most useful first

- **Labels for other keyboards.** Send the laptop's layout to the phone, so the on-screen
  keys show what they type. Linux already reads it (`layout.py`); Windows has
  `ToUnicodeEx`, macOS `UCKeyTranslate`. An optional field in `ready` is enough.
- **Start with the computer** and stay in the background, with an icon and a way to show
  the code again. This would also replace the terminal window, and on macOS the permission
  would belong to PalmPad instead of Terminal.
- **Signed installers** for Windows and macOS. Windows then allows controlling
  administrator windows. Needs paid certificates.
- **Emoji and other scripts on KDE without an input method.** No good way found yet.
- **iPhone:** find out how well it works with the palm rest. Then a library for reading
  codes would be worth it, because an installed iPhone app doesn't share the browser's memory.
- **Several laptops.** Scanning a second one replaces the first. Possible, but left out for now,
  see [decision 23](decisions.md#23-short-gaps-stay-quiet-long-ones-get-help-25-december-2026).
- **Licence.** The code is public but has none, so others may read it, not reuse it. Sumit
  has to choose.

## History

| Date | What happened |
|---|---|
| 23 December 2026 | First version: touchpad with palm rest for Linux. Sumit used it from a real phone: 6 to 7 ms, at most 100 ms |
| 23 December 2026 | Menu, keyboard, phone typing, connection without a certificate warning, installable page |
| 24 December 2026 | Website on Vercel. Repository public |
| 24 December 2026 | 0.4.0: split into a core and one folder per system. Windows and macOS. No dependence on GNOME or a US layout. Installers. Tests on real machines. These documents |
| 24 December 2026 | "3 fingers" button, because phones take three-finger swipes for screenshots |
| 24 December 2026 | Four fingers counted as three for an hour. Sumit didn't want it, so it was removed |
| 24 December 2026 | Three- and four-finger swipes need 3 cm instead of 5 |
| 25 December 2026 | Sumit used it with Windows and a Mac and says it works well there. But with the palm down, fingers weren't recognised: a palm reaching over the rest now no longer counts as a finger. "3 fingers" button and hint removed |
| 25 December 2026 | "Scan code" inside PalmPad, with a message on laptops |
| 25 December 2026 | The menu names the connected laptop and has "Disconnect" |
| 25 December 2026 | Reconnecting is quiet at first and helps later; "Stop looking" |
