"""The window that shows what she hears and says. It only reads her log: closing it does not
turn her off, and /hiraya brings it back. It closes by itself when she stops."""
import os
import sys
import time

import running
import settings_file
import windows


def main():
    if not running.claim(running.VIEWER):
        return                                   # one window is enough
    sys.stdout.reconfigure(errors="replace")
    name = settings_file.load()["name"]
    windows.set_title(name)
    print(f"Closing this window does not turn {name} off. /hiraya brings it back.\n")
    path, position = running.log_file(), 0
    try:                                         # begin at her latest start, not at midnight
        with open(path, "rb") as f:
            position = max(f.read().rfind(running.STARTED.encode()), 0)
    except OSError:
        pass
    while True:
        alive = running.is_running()             # read once more after she stops
        if path != running.log_file():           # a new day
            path, position = running.log_file(), 0
        try:
            if os.path.getsize(path) < position:
                position = 0                     # the file was deleted and made again
            with open(path, "rb") as f:
                f.seek(position)
                new = f.read()
                position = f.tell()
        except OSError:
            new = b""
        if new:
            print(new.decode("utf-8", "replace").replace("\r\n", "\n"), end="", flush=True)
        if not alive:
            break
        time.sleep(0.3)
    time.sleep(3)                                # time to read the last lines


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
