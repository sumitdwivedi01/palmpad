#!/bin/sh
# Installs PalmPad on Linux and macOS, or updates it:
#
#   curl -fsSL https://palmpad.vercel.app/install.sh | sh
#
# Everything goes into your home folder. Only Linux may need your password, once, for
# the permission to create a virtual touchpad. To remove PalmPad again:
#
#   ~/.local/share/palmpad/uv tool uninstall palmpad
set -eu

# PALMPAD_SOURCE is for testing the installer with another version.
source="${PALMPAD_SOURCE:-https://github.com/sumitdwivedi01/palmpad/archive/refs/heads/main.zip}"
rule='KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"'

say() { printf '%s\n' "$@"; }

fail() {
  say "$*" >&2
  exit 1
}

as_root() {
  if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi
}

# uv brings its own Python, so the system's version does not matter.
install_program() {
  if [ ! -x "$home/uv" ]; then
    curl -fsSL https://astral.sh/uv/install.sh | UV_UNMANAGED_INSTALL="$home" sh >/dev/null 2>&1 ||
      fail "Could not download uv, which PalmPad is installed with. Is there internet?"
  fi
  # Old computers get older versions of these two instead of having to compile them.
  "$home/uv" tool install --quiet --python 3.13 --reinstall-package palmpad \
    --no-build-package av --no-build-package cryptography "palmpad @ $source"
  "$home/uv" tool update-shell --quiet 2>/dev/null || true
}

# Without this rule only root may create input devices.
allow_input_devices() {
  [ -w /dev/uinput ] && return
  say "" "PalmPad needs permission to create a virtual touchpad and keyboard." \
    "This adds /etc/udev/rules.d/70-palmpad.rules and may ask for your password."
  say "$rule" | as_root tee /etc/udev/rules.d/70-palmpad.rules >/dev/null
  say uinput | as_root tee /etc/modules-load.d/palmpad.conf >/dev/null
  as_root modprobe uinput || true
  as_root udevadm control --reload
  as_root udevadm trigger --sysname-match=uinput
  as_root udevadm settle || true
  [ -w /dev/uinput ] || say "Restart the computer once before you start PalmPad."
}

main() {
  home="${XDG_DATA_HOME:-$HOME/.local/share}/palmpad"
  command -v curl >/dev/null || fail "Please install curl first."
  system=$(uname -s)
  case "$system" in
    Linux | Darwin) ;;
    *) fail "This installer is for Linux and macOS. For Windows see https://palmpad.vercel.app" ;;
  esac

  say "Installing PalmPad. This takes about a minute."
  install_program
  if [ "$system" = Linux ]; then allow_input_devices; fi

  say "" "Done. Start it with:" "" "  palmpad" ""
  command -v palmpad >/dev/null ||
    say "Open a new terminal for that, or type $("$home/uv" tool dir --bin)/palmpad in this one." ""
}

main
