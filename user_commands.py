"""Your own commands: Python files in the commands folder. Standard library only.

A file commands\\dance.py is typed as /hiraya --dance. Comment lines at its top describe it:

    # name: dance
    # description: what the help list says about it
    # phrases: dance, do a dance
    # avatars: picture

"avatars" (leave it out for any) names what the command works with: picture (any avatar with
an image), orb, or folder names in avatars.

The header is read as text; the file is only run when its command is used. What it prints is
what she says. A file named after a built-in command replaces it only when settings.json
"override_commands" is true. A script can do anything on your PC: only add ones you trust."""
import os
import re
import subprocess
import sys

import windows

ROOT = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(ROOT, "commands")
WORD = re.compile(r"[a-z0-9][a-z0-9_-]*")
SECONDS = 30                                # longer than this and the script is stopped

# typed word of a built-in command -> its name in the help list
BUILT_IN = {
    "start": "start",
    "no-greeting": "start",
    "wake": "wake",
    "help": "help",
    "list": "help",
    "mouse": "show my mouse",
    "pointer": "show my mouse",
    "background": "background",
    "foreground": "foreground",
    "continue": "continue",
    "repeat": "repeat",
    "idle": "go idle",
    "restart": "restart",
    "logs": "logs",
    "editor": "pose editor",
    "pose-editor": "pose editor",
    "settings": "settings",
    "compact": "compact",
    "exit": "goodbye",
    "goodbye": "goodbye",
}


def header(path):
    """{"name": ..., "description": ..., "phrases": ...} from the comment lines at the top."""
    found = {}
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            if not line.startswith("#"):
                break
            key, colon, value = line[1:].partition(":")
            if colon:
                found[key.strip().lower()] = value.strip()
    return found


def read(override):
    """(commands that can be used, names of files left out and why)."""
    commands, skipped = [], []
    try:
        files = sorted(os.listdir(FOLDER))
    except OSError:
        return commands, skipped
    for file in files:
        word, extension = os.path.splitext(file)
        path = os.path.join(FOLDER, file)
        if extension != ".py" or not os.path.isfile(path):
            continue
        if not WORD.fullmatch(word):
            skipped.append(f"{file}: use only small letters, digits, - and _ in the name")
            continue
        replaces = BUILT_IN.get(word, "")
        if replaces and not override:
            skipped.append(f"{file}: a built-in command has this name (see override_commands)")
            continue
        try:
            said = header(path)
        except OSError as e:
            skipped.append(f"{file}: {e}")
            continue
        commands.append({"word": word, "path": path, "replaces": replaces,
                         "name": said.get("name") or replaces or word,
                         "description": said.get("description", ""),
                         "phrases": [p.strip() for p in said.get("phrases", "").split(",")
                                     if p.strip()],
                         "avatars": [a.strip().lower() for a in said.get("avatars", "").split(",")
                                     if a.strip()]})
    return commands, skipped


def run(path):
    """Run a command file. (True, what it printed) or (False, what went wrong)."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": os.pathsep.join((ROOT, os.path.join(ROOT, "hooks")))}
    python = getattr(sys, "_base_executable", None) or sys.executable
    try:
        done = subprocess.run([python, path], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, encoding="utf-8", errors="replace",
                              timeout=SECONDS, creationflags=windows.NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if done.returncode:
        return False, done.stderr.strip()[-2000:]
    return True, done.stdout.strip()
