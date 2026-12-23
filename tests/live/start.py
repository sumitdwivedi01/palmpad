"""Does an installed PalmPad start, show its link and stop with Ctrl+C?

    python tests/live/start.py path/to/palmpad

Needs nothing but Python, because it checks what the installer left behind.
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

LINK = "palmpad.vercel.app/app/#"
WINDOWS = sys.platform == "win32"


def main():
    if WINDOWS and "--inside" not in sys.argv:
        # Ctrl+C reaches every program in a console, so this needs one of its own.
        output = Path(tempfile.mkdtemp()) / "output.txt"
        command = [sys.executable, __file__, *sys.argv[1:], "--inside"]
        with output.open("w") as file:
            code = subprocess.run(
                command, stdout=file, stderr=file, creationflags=subprocess.CREATE_NEW_CONSOLE
            ).returncode
        print(output.read_text())
        return code
    return check(shutil.which(sys.argv[1]))


def check(path):
    program = subprocess.Popen(
        [path],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=os.environ | {"PYTHONUNBUFFERED": "1"},
    )
    too_slow = threading.Timer(40, program.kill)
    too_slow.start()
    shown = []
    for line in program.stdout:
        shown.append(line)
        if LINK in line:
            press_ctrl_c(program)
    code = program.wait()
    too_slow.cancel()
    if code == 0 and any(LINK in line for line in shown):
        print("It started, showed its link and stopped with Ctrl+C.")
        return 0
    # The link and its QR code would let anyone who reads the log control the computer.
    harmless = [line for line in shown if LINK not in line and not set(line) & set("█▀▄")]
    print(f"Something went wrong (exit code {code}):", *harmless[-25:], sep="\n")
    return 1


def press_ctrl_c(program):
    if WINDOWS:
        signal.signal(signal.SIGINT, lambda *_: None)
        os.kill(0, signal.CTRL_C_EVENT)
    else:
        program.send_signal(signal.SIGINT)


if __name__ == "__main__":
    sys.exit(main())
