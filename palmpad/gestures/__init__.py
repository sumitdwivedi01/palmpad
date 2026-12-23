"""Understands gestures itself, for systems that only accept mouse-like input.

Linux and recent Windows 11 take raw fingers and work out the gestures themselves,
which is always preferable. macOS and older Windows do not, so GestureTouchpad turns
fingers into pointer movement, clicks, scrolling, zooming and swipes, and the
system's Pointer carries them out.
"""

from .pointer import Button, Direction, Phase, Pointer
from .touchpad import GestureTouchpad

__all__ = ["Button", "Direction", "GestureTouchpad", "Phase", "Pointer"]
