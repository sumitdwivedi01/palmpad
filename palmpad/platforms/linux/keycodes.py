"""Key names to Linux key codes."""

from ...keys import SCAN_CODES

KEYCODES = SCAN_CODES | {
    "AltRight": 100, "MetaLeft": 125,
    "Home": 102, "ArrowUp": 103, "PageUp": 104, "ArrowLeft": 105, "ArrowRight": 106,
    "End": 107, "ArrowDown": 108, "PageDown": 109, "Insert": 110, "Delete": 111,
    "AudioVolumeMute": 113, "AudioVolumeDown": 114, "AudioVolumeUp": 115,
    "MediaTrackNext": 163, "MediaPlayPause": 164, "MediaTrackPrevious": 165,
    "BrightnessDown": 224, "BrightnessUp": 225,
}  # fmt: skip
