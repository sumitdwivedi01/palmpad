#!/bin/bash
# The live check on X11 with a small window manager and a French keyboard. For test
# machines only: this X server takes over all input devices.
set -eu
folder=$(mktemp -d)
cat > "$folder/xorg.conf" <<CONFIG
Section "Device"
  Identifier "none"
  Driver "dummy"
  VideoRam 256000
EndSection
Section "Screen"
  Identifier "screen"
  Device "none"
  DefaultDepth 24
  SubSection "Display"
    Depth 24
    Modes "1920x1080"
    Virtual 1920 1080
  EndSubSection
EndSection
Section "InputClass"
  Identifier "keyboards"
  MatchIsKeyboard "on"
  Option "XkbLayout" "fr"
EndSection
CONFIG
export DISPLAY=:9 GDK_BACKEND=x11
Xorg $DISPLAY -config "$folder/xorg.conf" -logfile "$folder/log" -noreset vt9 >/dev/null 2>&1 &
sleep 3
setxkbmap fr
openbox & sleep 1
result=0
timeout 150 "$PYTHON" -m tests.live || result=$?
[ $result = 0 ] || grep -E '\(EE\)|PalmPad' "$folder/log" | tail -30
exit $result
