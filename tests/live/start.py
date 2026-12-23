"""Does the installed program start and show a link? python start.py path/to/palmpad"""

import os
import shutil
import subprocess
import sys
import threading

program = subprocess.Popen(
    [shutil.which(sys.argv[1])],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    encoding="utf-8",
    errors="replace",
    env=os.environ | {"PYTHONUNBUFFERED": "1"},
)
threading.Timer(30, program.kill).start()
shown = []
for line in program.stdout:
    shown.append(line)
    if "palmpad.vercel.app/app/#" in line:
        print("It started and shows a link.")
        program.kill()
        os._exit(0)
print("".join(shown))
os._exit(1)
