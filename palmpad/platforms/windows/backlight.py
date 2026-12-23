"""Screen brightness of a laptop's own display.

https://learn.microsoft.com/windows/win32/power/backlight-control-interface
"""

from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger("palmpad")

_QUERY, _SET = 0x00230498, 0x0023049C
_BOTH_POWER_SOURCES = 3
_OPEN_EXISTING = 3
_SHARED = 3


class _Brightness(ctypes.Structure):
    _fields_ = [
        ("policy", ctypes.c_ubyte),
        ("plugged_in", ctypes.c_ubyte),
        ("battery", ctypes.c_ubyte),
    ]


def change(percent: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.DeviceIoControl.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]  # fmt: skip
    display = kernel32.CreateFileW(r"\\.\LCD", 0, _SHARED, None, _OPEN_EXISTING, 0, None)
    if display in (None, wintypes.HANDLE(-1).value):
        log.info("This display does not let programs change its brightness")
        return
    now, size, returned = _Brightness(), ctypes.sizeof(_Brightness), wintypes.DWORD()
    try:
        if not kernel32.DeviceIoControl(
            display, _QUERY, None, 0, ctypes.byref(now), size, ctypes.byref(returned), None
        ):
            return
        level = max(now.plugged_in, now.battery) if now.policy != 1 else now.battery
        level = min(100, max(0, level + percent))
        new = _Brightness(_BOTH_POWER_SOURCES, level, level)
        kernel32.DeviceIoControl(
            display, _SET, ctypes.byref(new), size, None, 0, ctypes.byref(returned), None
        )
    finally:
        kernel32.CloseHandle(display)
