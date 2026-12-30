"""Shared helpers for Hiraya's Claude Code hooks."""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import running  # noqa: E402  (needs ROOT on the path first)
import settings_file  # noqa: E402
import user_commands  # noqa: E402
import windows  # noqa: E402

DEBUG_LOG = os.path.join(HERE, "hook_debug.log")   # errors in the hooks; ignored by git
DEBUG = False                                      # True: also a line for every hook call
PID_FILE = os.path.join(HERE, ".speaking.pid")
REST_FILE = os.path.join(HERE, ".rest.txt")        # the unread part of the last voice reply
BLOCKED_FILE = os.path.join(HERE, ".blocked")      # exists while a permission question may wait
IDLE_FILE = os.path.join(HERE, ".idle")            # hiraya.py --idle: stop listening
ASLEEP_FILE = os.path.join(HERE, ".asleep")        # exists while she is idle (for the menu)
WAKE_FILE = os.path.join(HERE, ".wake")            # hiraya.py --wake: listen again
REPLYING_FILE = os.path.join(HERE, ".replying")    # exists while a reply to be spoken is coming
CLOSING_FILE = os.path.join(HERE, ".closing")      # say idling_line at the end of that reply

LAST_FILE = os.path.join(HERE, ".last.txt")        # the last reply she read, for "repeat"
POINT_FILE = os.path.join(HERE, ".point")          # --mouse: the orb goes to the pointer
BACK_FILE = os.path.join(HERE, ".back")            # exists while the avatar stays behind windows
PLAY_FILE = os.path.join(HERE, ".play")            # exists while a moving command runs: its path
REPEAT_FILE = os.path.join(HERE, ".repeat")        # --repeat during a reply: read the last one instead
ORB_READY_FILE = os.path.join(HERE, ".orb.ready")  # the orb is up and takes requests
ORB_PID_FILE = os.path.join(HERE, ".orb.pid")      # its process id, so hiraya.py can close it

INTENT_FILE = os.path.join(HERE, ".intent.json")    # when Claude was last given the command list
TRANSCRIPT_FILE = os.path.join(HERE, ".transcript")  # where this session's transcript is (model_now.py)

COMPACT_FILE = os.path.join(HERE, ".compact")      # hiraya.py --compact: type /compact
COMPACTING_FILE = os.path.join(HERE, ".compacting")  # a compact was asked for or is running
RESTARTED_FILE = os.path.join(HERE, ".restarted")  # restarted, and restart_line not said yet

# Sentences that are commands (settings.json replaces each list); listen.py and the hook use them.
PHRASES = {
    # read the last reply again
    "repeat_words": ["please repeat", "repeat", "repeat that"],
    # close her
    "exit_words": ["goodbye {name}"],     # settings_file.load fills the name in
    # list her commands
    "help_words": ["show commands", "list your commands", "what are your commands"],
    # show where the mouse pointer is
    "mouse_words": ["show my mouse", "show my pointer", "point to my pointer", "where is my mouse"],
    # the avatar behind the other windows, or in front of them again
    "background_words": ["go to the background", "go to background", "hide yourself", "can you hide yourself", "can you please hide yourself"],
    "foreground_words": ["go to the foreground", "go to foreground", "show yourself", "can you show yourself", "can you please show yourself"],
    # end a moving command (only listened for while one is running)
    "stop_words": ["stop", "please stop"],
    # stop listening until the wake phrase
    "idle_words": ["go idle", "you can go idle", "that's all from me", "that's all for me"],
    # close her and start her again, to pick up changed settings and code
    "restart_words": ["restart yourself", "can you restart yourself", "please restart yourself"],
}

# Given to Claude when she starts (hiraya.py) and again with the command list (prompt_hook.py).
# The persona itself is the "persona" setting; this is given when it is blank.
NO_PERSONA = "No persona: answer as plain Claude Code, in your usual voice."

# What she says on her own. Each can be changed in settings.json under the same name.
LINES = {"wake_line": "Listening.",
         "help_line": "Here are my commands.",
         "background_line": "Going to the background.",
         "foreground_line": "Here I am.",
         "mouse_line": "Here is your pointer.",
         "no_avatar_line": "I have no avatar to show you with.",
         "idling_line": "Please call me again if you need anything.",
         "restart_line": "I've restarted and I'm ready.",
         "end_line": "That's all.",
         "permission_line": "Permission needed. Please look at the screen.",
         "panel_line": "Another screen is open in the terminal. Please close it first.",
         "exit_line": "Goodbye, hope to see you again.",
         "nothing_line": "There is nothing more to read.",
         "stopped_line": "Okay, I stopped.",
         "compact_wait_line": "Please wait a while before using compact again.",
         "avatar_line": "That command does not work with this avatar.",
         "failed_line": "That command did not work. Please look at the log.",
         "more_line": "There is more on the screen.",
         "illustration_line": "An illustration is on the screen."}


def name():
    """What she is called (settings.json "name")."""
    return settings_file.load()["name"]


def persona():
    text = settings_file.load()["persona"]
    return f"Persona: {text}" if text else NO_PERSONA


def line(key):
    return str(settings_file.load().get(key, LINES[key]))


# (name she reads out, what is typed, setting with the spoken phrases, what it does)
COMMANDS = (("start", "/hiraya", None, "turns me on when I am off"),
            ("wake", "/hiraya --wake", "wake_phrases", "from idle back to listening (or hold the hotkey)"),
            ("help", "/hiraya --help", "help_words", "shows this list"),
            ("show my mouse", "/hiraya --mouse", "mouse_words", "I appear beside your pointer"),
            ("background", "/hiraya --background", "background_words", "other windows can cover me"),
            ("foreground", "/hiraya --foreground", "foreground_words", "I stay on top of other windows"),
            ("continue", "", "continue_words", "reads the rest of my last reply"),
            ("repeat", "/hiraya --repeat", "repeat_words", "reads my last reply again"),
            ("go idle", "/hiraya --idle", "idle_words", "stops listening until the wake phrase"),
            ("restart", "/hiraya --restart", "restart_words", "starts me again, to pick up changed settings"),
            ("logs", "/hiraya --logs", None, "opens the log folder"),
            ("settings", "/hiraya --settings", None, "opens the settings window"),
            ("pose editor", "/hiraya --pose-editor", None, "opens the avatar pose editor, for poses and animations"),
            ("compact", "/hiraya --compact", "claude_compact_phrase",
             "compacts the Claude Code session"),
            ("close the session", "", "claude_exit_phrase", "closes Claude Code"),
            ("goodbye", "/hiraya --exit", "exit_words", "turns me off"))


def spoken_settings():
    return {**PHRASES, "continue_words": ["continue", "proceed"], **settings_file.load()}


def phrases_of(key, settings):
    phrases = settings.get(key) if key else []
    if isinstance(phrases, str):
        return [phrases] if phrases else []
    return list(phrases or [])


def own_commands():
    """Your commands from the commands folder. One that replaces a built-in also answers to
    that command's spoken phrases."""
    settings = spoken_settings()
    built_in = {short: key for short, _, key, _ in COMMANDS}
    avatar = str(settings.get("avatar", "orb")).strip().lower()
    picture = os.path.exists(os.path.join(ROOT, "avatars", os.path.basename(avatar), "idle.png"))
    kind = "none" if avatar == "none" else "picture" if picture and avatar != "orb" else "orb"
    if kind == "picture" and avatar == "avatar":
        kind = "moving"                     # tall, with movable parts: not moved like a picture
    commands = []
    for c in user_commands.read(settings.get("override_commands") is True)[0]:
        c["fits"] = not c["avatars"] or avatar in c["avatars"] or kind in c["avatars"]
        if c["replaces"]:
            if not c["fits"]:
                continue                    # the built-in stays
            c["phrases"] = c["phrases"] + phrases_of(built_in.get(c["replaces"]), settings)
        commands.append(c)
    # those for this avatar first: they win a phrase that another avatar's command shares
    return sorted(commands, key=lambda c: not c["fits"])


def own_command(word):
    """Your command typed as --word, or None."""
    return next((c for c in own_commands() if c["word"] == word), None)


def run_own(command):
    """Run one of your commands. Returns what she says (what it printed)."""
    if not command["fits"]:
        return line("avatar_line")
    ok, printed = user_commands.run(command["path"])
    if ok:
        return printed
    print(f"--{command['word']} failed: {printed}")
    log(f"--{command['word']} failed: {printed}")
    return line("failed_line")


def available():
    """The commands that can be used now, each with its spoken phrases; yours come last."""
    settings, own = spoken_settings(), own_commands()
    replaced = {c["replaces"] for c in own}
    for short, typed, key, does in COMMANDS:
        phrases = phrases_of(key, settings)
        if short not in replaced and (phrases or typed):   # a blank phrase turns a spoken-only one off
            yield short, typed, phrases, does
    for c in own:
        if not c["fits"]:
            continue
        does = c["description"] or "your command"
        if c["replaces"]:
            does += f"; replaces the built-in {c['replaces']}"
        yield c["name"], f"/hiraya --{c['word']}", c["phrases"], does


def help_list():
    """The list for the screen (Markdown)."""
    rows = []
    for short, typed, phrases, does in available():
        ways = [f"`{typed}`"] if typed else []
        if phrases:
            ways.append("say " + " or ".join(f'"{p}"' for p in phrases))
        rows.append(f"- **{short}**: {does} ({', '.join(ways)})")
    return "\n".join(rows)


def help_speech():
    """What she reads out: only the names, the explanations are on the screen."""
    return f"{line('help_line').rstrip(' .:;,')}... " + "... ".join(short for short, *_ in available()) + "."


def point_at_mouse():
    """Ask the orb to go to the mouse pointer. Returns what she says about it."""
    if str(settings_file.load().get("avatar", "orb")).lower() == "none":
        return line("no_avatar_line")
    touch(POINT_FILE)
    return line("mouse_line")


def set_layer(back):
    """Send the avatar behind the other windows, or bring it in front. Returns what she says."""
    if str(settings_file.load().get("avatar", "orb")).lower() == "none":
        return line("no_avatar_line")
    if back:
        touch(BACK_FILE)
    else:
        take(BACK_FILE)
    return line("background_line" if back else "foreground_line")


def playing():
    return os.path.exists(PLAY_FILE)


QUIET = "quiet"                                     # in PLAY_FILE: without the animation's line


def animate(path=None):
    """For your commands: the avatar loads this file and calls its step(me, dt), see play.py,
    until it returns False, or you click the avatar or say stop. Asked again while it runs, it
    stops. Returns "" when it starts, else what to say."""
    if str(settings_file.load().get("avatar", "orb")).lower() == "none":
        return line("no_avatar_line")
    path = os.path.abspath(path or sys.argv[0])
    try:
        with open(PLAY_FILE, encoding="utf-8") as f:
            running_now = f.read().partition("\n")[0].strip()
    except OSError:
        running_now = ""
    if running_now == path and take(PLAY_FILE):
        return line("stopped_line")
    with open(PLAY_FILE + ".tmp", "w", encoding="utf-8") as f:
        f.write(path + ("\n" + QUIET if os.environ.get("HIRAYA_QUIET") else ""))
    os.replace(PLAY_FILE + ".tmp", PLAY_FILE)          # never seen half written
    return ""


def compacting():
    """True from when a compact is asked for until Claude Code says it is done. Without that
    word (no hook, or you cancelled it), for "compact_wait_seconds"."""
    try:
        limit = float(settings_file.load().get("compact_wait_seconds", 300))
    except (TypeError, ValueError):
        limit = 300.0
    try:
        return time.time() - os.path.getmtime(COMPACTING_FILE) < limit
    except OSError:
        return False


def marker():
    return str(settings_file.load()["marker"]).lower()


def has_marker(text):
    """A long message may arrive wrapped in Claude Code's pasted_content tag: the marker
    right inside that tag counts too."""
    text = re.sub(r"^<pasted_content\b[^>]*>\s*", "", str(text).strip())
    return text.lower().startswith(marker())


def is_spoken(text):
    """True when the answer should be read aloud: a voice message, or /hiraya with a question."""
    text = str(text).strip()
    if has_marker(text):
        return True
    command = re.search(r"<command-name>/?hiraya</command-name>", text)
    if command:
        found = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
        args = found[1].strip() if found else ""
    else:
        found = re.match(r"/hiraya\s+(.*)", text, re.S)
        args = found[1].strip() if found else ""
    return bool(args) and not args.startswith("--")


def read_input():
    """Claude Code gives the hook a JSON object on stdin, in UTF-8 (which Python before 3.15 does
    not expect by itself on Windows)."""
    try:
        return json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except ValueError:
        return {}


def debug(event, data, note=""):
    """Log only field names and a short snippet, never a whole message. Errors are always logged."""
    error = "error" in event
    if not (DEBUG or error):
        return
    if not (running.saving() or error):
        note = ""                                   # field names only
    try:
        with open(DEBUG_LOG, "a", encoding="utf-8") as f:
            f.write(f"{event} keys={sorted(data)} {note[:200]!r}\n")
    except OSError:
        pass                                        # hiraya.py warns about this when she starts


def plain(text):
    """Markdown to something worth reading aloud."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s*(?:[-*+]|#+)\s+", "", text, flags=re.M)
    return " ".join(re.sub(r"[*_`#>]", "", text).split())


def spoken_paragraphs():
    """How many paragraphs of a reply she reads before "there is more". 0 means all."""
    try:
        count = int(settings_file.load().get("spoken_paragraphs", 1))
    except (TypeError, ValueError):
        return 1
    return count if count >= 0 else 1


def paragraphs(reply):
    """The reply's paragraphs, without code, tables and diagrams."""
    reply = re.sub(r"```.*?```", "", reply, flags=re.S)
    reply = re.sub(r"^\s*\|.*\|\s*$", "", reply, flags=re.M)
    return [p for p in re.split(r"\n\s*\n", reply.strip()) if p.strip()]


def split_reply(reply):
    """(paragraphs she reads now, paragraphs left for "continue")."""
    parts, count = paragraphs(reply), spoken_paragraphs() or None
    return parts[:count], parts[count:] if count else []


def speech(parts):
    """Paragraphs as text to read aloud. Before and after each list item there is an ellipsis,
    which the Piper voice turns into a pause (setting ellipsis_pause)."""
    said, item_before = "", False
    for raw in (line for p in parts for line in p.splitlines()):
        line = plain(raw)
        if not line:
            continue
        # end each line like a sentence, so lines are not run together
        line = line if line[-1] in ".!?:;," else line + "."
        item = re.match(r"\s*(?:[-*+]|\d+[.)])\s", raw) is not None
        if said and (item or item_before):
            said = (said[:-1] if said[-1] in ".:;," else said) + "... "
        elif said:
            said += " "
        said, item_before = said + line, item
    return said


def rest_of(reply):
    """The paragraphs she did not read the first time, as they were written."""
    return "\n\n".join(split_reply(reply)[1])


def continued(rest):
    """(what to say when asked to continue, what is still left after that). With the setting
    continue_reads_rest off, she reads spoken_paragraphs more each time instead of everything."""
    if not rest.strip():
        return line("nothing_line"), ""
    now, left = paragraphs(rest), []
    if settings_file.load().get("continue_reads_rest", True) is False:
        now, left = split_reply(rest)
    return f"{speech(now)} {line('more_line' if left else 'end_line')}", "\n\n".join(left)


def touch(path):
    with open(path, "w"):
        pass


def take(path):
    """Remove a flag file; True if it was there."""
    try:
        os.remove(path)
    except OSError:
        return False
    return True


def last_reply():
    """What she read of the last reply, or the nothing_line."""
    try:
        with open(LAST_FILE, encoding="utf-8") as f:
            return f.read().strip() or line("nothing_line")
    except OSError:
        return line("nothing_line")


def block():
    with open(BLOCKED_FILE, "w"):
        pass


def unblock():
    try:
        os.remove(BLOCKED_FILE)
    except OSError:
        pass


def is_blocked():
    return os.path.exists(BLOCKED_FILE)


def stop_speaking():
    """Stop what she is saying, if anything. After a crash the saved id may belong to another
    program by now: that one started after the id was saved, and is left alone."""
    try:
        with open(PID_FILE) as f:
            pid = f.read().strip()
        saved = os.path.getmtime(PID_FILE)
        os.remove(PID_FILE)
    except OSError:
        return
    if pid.isdigit():
        started = windows.started(int(pid))
        if started is not None and started <= saved + 1:
            windows.kill_tree(pid)


def speaking_pid():
    """The process that is speaking, or about to, or None."""
    try:
        with open(PID_FILE) as f:
            pid = int(f.read())
    except (OSError, ValueError):
        return None
    return pid if windows.alive(pid) else None


def log(text):
    """Add a line to her log (what the log window shows), while she is running."""
    if not running.is_running():
        return
    running.write_log(text + "\n")


def say(text, at=None):
    """Speak in the background (returns at once), replacing anything she is saying. at: when to
    start, as time.time() counts. Gives the id of the process that speaks."""
    stop_speaking()
    log(f"{name()}: {running.private(text)}")
    # The base interpreter, not a venv's launcher: voice.py must see the same pid we save.
    python = getattr(sys, "_base_executable", None) or sys.executable
    p = windows.start_hidden([python, os.path.join(ROOT, "voice.py"), "--say", text[:20000],
                              *([f"{at:.3f}"] if at else [])])
    with open(PID_FILE, "w") as f:
        f.write(str(p.pid))
    return p.pid
