"""Key names to Windows scan codes. 0xE0.. marks the keys added after 1987."""

from ...keys import SCAN_CODES

EXTENDED = 0xE000

KEYCODES = SCAN_CODES | {
    "AltRight": 0xE038, "MetaLeft": 0xE05B,
    "Home": 0xE047, "ArrowUp": 0xE048, "PageUp": 0xE049, "ArrowLeft": 0xE04B,
    "ArrowRight": 0xE04D, "End": 0xE04F, "ArrowDown": 0xE050, "PageDown": 0xE051,
    "Insert": 0xE052, "Delete": 0xE053,
    "AudioVolumeMute": 0xE020, "AudioVolumeDown": 0xE02E, "AudioVolumeUp": 0xE030,
    "MediaTrackNext": 0xE019, "MediaPlayPause": 0xE022, "MediaTrackPrevious": 0xE010,
}  # fmt: skip

# Windows has no keys for these; see backlight.py.
BRIGHTNESS = {"BrightnessDown": -10, "BrightnessUp": 10}
