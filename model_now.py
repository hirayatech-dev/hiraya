"""Which Claude model is in use now, for the Model menu (menu.py).

Claude Code keeps a transcript of each session: a text file with one JSON object per line. Each reply
in it carries the name of the model that wrote it, and /model leaves a line there too. So a switch in
the middle of a session is seen at once. The transcript is only read here, never changed or copied.

hooks/prompt_hook.py writes down where the transcript is, with each spoken message."""
import json
import os
import re
import sys

import settings_file

sys.path.insert(0, os.path.join(settings_file.ROOT, "hooks"))
import common  # noqa: E402

END = 1_000_000                     # look in the last million bytes first; a transcript can be long


def short(text):
    """"claude-opus-5-6" or "Opus 5.6" as "Opus 5.6"; "" when it is not a model name."""
    found = re.search(r"([a-z]{3,})[ -](\d{1,2})(?:[.-](\d{1,2}))?(?!\d)", text.lower().replace("claude-", ""))
    if not found:
        return ""
    name, first, second = found.groups()
    return f"{name.capitalize()} {first}" + (f".{second}" if second else "")


def model_in(line):
    """The model that this line of the transcript tells of, or ""."""
    # a quick look first, as most lines are about something else
    if b'"model"' not in line and b"Set model to" not in line:
        return ""
    try:
        entry = json.loads(line)
        message = entry.get("message") or {}
        content = message.get("content")
    except (ValueError, AttributeError):         # half a line, or not an object
        return ""
    if entry.get("isSidechain"):                 # a helper of Claude, which may use another model
        return ""

    # a reply: it names its model
    if entry.get("type") == "assistant":
        return short(str(message.get("model", "")))

    # what /model answered. Only when the line starts with it, so a quote in the chat does not count
    if entry.get("type") == "user" and isinstance(content, str):
        found = re.match(r"<local-command-stdout>Set model to (.{1,60})", content)
        return short(found[1]) if found else ""
    return ""


def current():
    """The model in use now, such as "Opus 5.6", or "" when that is not known."""
    try:
        # Step 1: where is the transcript? The hook wrote it down
        with open(common.TRANSCRIPT_FILE, encoding="utf-8") as f:
            path = f.read().strip()

        # Step 2: read it from the end, as the newest line counts. All of it only if the end has none
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            for start in dict.fromkeys((max(0, size - END), 0)):
                f.seek(start)
                for line in reversed(f.read().split(b"\n")):
                    name = model_in(line)
                    if name:
                        return name
    except OSError:
        pass
    return ""


def is_current(choice, now):
    """True when this name from menu_models ("opus", "claude-opus-5-6") is the model in use."""
    if not now:
        return False
    return short(choice) == now or choice.lower().split("[")[0] == now.split()[0].lower()
