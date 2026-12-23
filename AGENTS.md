# Working on PalmPad

Read this first, whether you are a person or an AI session. It is enough to start; the
documents below have the details.

**What it is.** PalmPad turns a phone into a laptop's touchpad and keyboard. A small
Python program on the laptop shows a QR code. The phone opens a web page and connects
straight to the laptop over Wi-Fi or the phone's hotspot. Nothing is installed on the
phone. The bottom of the phone's screen is a palm rest that ignores touches.

**What matters most**, in this order: it feels like a real touchpad, it connects without
fuss, it works on every laptop, and the code stays easy to change.

| Read | For |
|---|---|
| [docs/status.md](docs/status.md) | What works, what was tested how, what is next |
| [docs/product.md](docs/product.md) | Goal, users, features, limits, what we decided not to do |
| [docs/architecture.md](docs/architecture.md) | How the parts fit together, and how to add things |
| [docs/decisions.md](docs/decisions.md) | Why it is built this way, with the evidence |
| [docs/testing.md](docs/testing.md) | How to run every kind of test |

## Rules that keep it working

1. **The phone reports fingers; the laptop decides what they mean.** The phone page only
   sorts out palms. Do not move gesture recognition into it.
2. **Nothing outside `palmpad/platforms/<system>/` may depend on a system**, and nothing
   anywhere may depend on a particular desktop such as GNOME.
3. **Old and new versions must understand each other.** The phone page updates the moment
   `main` is pushed. The laptop program updates when its user runs the installer again. So
   only add optional fields to the protocol, and leave `VERSION` alone unless there is no
   other way.
4. **A lost connection or a palm must never click, drag or hold a key.** Every new path
   needs a test for letting go.
5. **Touches and typing never pass through a server**, and the pairing key never leaves
   the two devices. Do not print it in logs, tests or chats.
6. One thing per file, no repetition, no dependency without a strong reason. The phone
   page has no build step and no libraries.
7. Comments say why, not what. Write them, and everything users read, in plain words.

## Commands

```bash
./start.sh                                     # run it from this folder (Linux, macOS)
uv run pytest -q                               # unit tests, any system
node --test tests/web/*.test.mjs               # unit tests of the phone page
uvx ruff check . && uvx ruff format .
uv run python -m tests.dev_server              # phone page against a pretend laptop
python3 -m tests.live                          # real gestures on this computer
```

`tests.live` moves the real pointer for about 40 seconds. Never run it while someone is
using the computer.

## Publishing

A push to `main` publishes everything: Vercel puts the website and the phone page on
[palmpad.vercel.app](https://palmpad.vercel.app/), and the installers fetch the laptop
program from `main`. So test first, on a branch: GitHub Actions runs every check on real
Linux, Windows and macOS machines for each push. Raise `__version__` in
`palmpad/__init__.py` when the laptop program changes.

## Keep the documents true

Documentation is part of a change, not something for later. Before you finish:

| If you changed | Update |
|---|---|
| What works, what was tested, what comes next | `docs/status.md`, always |
| What users see or can do | `docs/product.md`, `README.md`, `website/index.html` |
| Files, data flow or the protocol | `docs/architecture.md`, `palmpad/protocol.py` |
| A choice somebody might question later | `docs/decisions.md`: what, why, what you measured |
| How to test | `docs/testing.md` |
