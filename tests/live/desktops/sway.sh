#!/bin/bash
# The live check on Sway, a Linux desktop that shares no code with GNOME, with a
# German keyboard. For test machines only: Sway takes over all input devices.
set -eu
export XDG_RUNTIME_DIR=$(mktemp -d) LIBSEAT_BACKEND=seatd SEATD_VTBOUND=0
export WLR_BACKENDS=headless,libinput WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
seatd & sleep 1
cat > "$XDG_RUNTIME_DIR/config" <<CONFIG
output HEADLESS-1 resolution 1920x1080
input type:keyboard xkb_layout de
exec sh -c '"$PYTHON" -m tests.live; echo \$? > $XDG_RUNTIME_DIR/result; swaymsg exit'
CONFIG
timeout 150 sway --config "$XDG_RUNTIME_DIR/config" 2>"$XDG_RUNTIME_DIR/log" || true
[ -f "$XDG_RUNTIME_DIR/result" ] || tail -50 "$XDG_RUNTIME_DIR/log"
exit "$(cat "$XDG_RUNTIME_DIR/result" || echo 1)"
