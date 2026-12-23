"""Key names to macOS key codes (HIToolbox/Events.h) and media key numbers."""

KEYCODES = {
    "KeyA": 0, "KeyS": 1, "KeyD": 2, "KeyF": 3, "KeyH": 4, "KeyG": 5, "KeyZ": 6,
    "KeyX": 7, "KeyC": 8, "KeyV": 9, "IntlBackslash": 10, "KeyB": 11, "KeyQ": 12,
    "KeyW": 13, "KeyE": 14, "KeyR": 15, "KeyY": 16, "KeyT": 17, "Digit1": 18,
    "Digit2": 19, "Digit3": 20, "Digit4": 21, "Digit6": 22, "Digit5": 23, "Equal": 24,
    "Digit9": 25, "Digit7": 26, "Minus": 27, "Digit8": 28, "Digit0": 29,
    "BracketRight": 30, "KeyO": 31, "KeyU": 32, "BracketLeft": 33, "KeyI": 34,
    "KeyP": 35, "Enter": 36, "KeyL": 37, "KeyJ": 38, "Quote": 39, "KeyK": 40,
    "Semicolon": 41, "Backslash": 42, "Comma": 43, "Slash": 44, "KeyN": 45, "KeyM": 46,
    "Period": 47, "Tab": 48, "Space": 49, "Backquote": 50, "Backspace": 51,
    "Escape": 53, "MetaLeft": 55, "ShiftLeft": 56, "AltLeft": 58, "ControlLeft": 59,
    "AltRight": 61, "F5": 96, "F6": 97, "F7": 98, "F3": 99, "F8": 100, "F9": 101,
    "F11": 103, "F10": 109, "F12": 111, "Insert": 114, "Home": 115, "PageUp": 116,
    "Delete": 117, "F4": 118, "End": 119, "F2": 120, "PageDown": 121, "F1": 122,
    "ArrowLeft": 123, "ArrowRight": 124, "ArrowDown": 125, "ArrowUp": 126,
}  # fmt: skip

# Every key event says which modifiers are down.
MODIFIERS = {
    "ShiftLeft": 0x020000, "ControlLeft": 0x040000, "AltLeft": 0x080000,
    "AltRight": 0x080000, "MetaLeft": 0x100000,
}  # fmt: skip

_FN, _KEYPAD = 0x800000, 0x200000
# Real Mac keyboards also set these. Shortcuts such as Ctrl+Up need them.
EXTRA_FLAGS = {name: _FN | _KEYPAD for name in KEYCODES if name.startswith("Arrow")}
EXTRA_FLAGS |= {f"F{n}": _FN for n in range(1, 13)}
EXTRA_FLAGS |= dict.fromkeys(("Insert", "Delete", "Home", "End", "PageUp", "PageDown"), _FN)

# These keys are not part of the keyboard on a Mac (IOKit/hidsystem/ev_keymap.h).
MEDIA_KEYS = {
    "AudioVolumeUp": 0, "AudioVolumeDown": 1, "BrightnessUp": 2, "BrightnessDown": 3,
    "AudioVolumeMute": 7, "MediaPlayPause": 16, "MediaTrackNext": 17, "MediaTrackPrevious": 18,
}  # fmt: skip
