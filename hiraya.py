"""Start or stop Hiraya in the background. The /hiraya skill runs this.

    py hiraya.py                 start her; she greets you and listens
    py hiraya.py --no-greeting   start her without the greeting (you asked a question)
    py hiraya.py --exit          turn her off
    py hiraya.py --restart       close and start her again, without goodbye or greeting; she says restart_line
    py hiraya.py --idle          stop listening until the next wake phrase
    py hiraya.py --wake          from idle back to listening
    py hiraya.py --repeat        say the last reply again
    py hiraya.py --compact       compact the Claude Code session once the reply is over
    py hiraya.py --compact TOPIC the same, focusing on TOPIC
    py hiraya.py --logs          open the log folder in Explorer
    py hiraya.py --help          list her commands (also --list)
    py hiraya.py --background    other windows can cover the avatar
    py hiraya.py --foreground    the avatar stays on top again
    py hiraya.py --mouse         the avatar appears beside the mouse pointer (also --pointer)
    py hiraya.py --pose-editor   open the avatar pose editor of the avatar with movable parts (or --editor)
    py hiraya.py --settings      open the settings window
    py hiraya.py --WORD          your own command, commands\\WORD.py (see user_commands.py)

settings.json "startup_command" names one of your commands to run when she starts, or gives one for
each avatar: {"chibi": "bounce", "avatar": "wave"}.

A window shows what she hears and says (settings.json "show_window": false hides it).
She closes by herself when the Claude Code session that started her ends."""
import argparse
import os
import subprocess
import sys
import time

if sys.platform != "win32":     # checked first: the modules below only load on Windows
    names = {"darwin": "macOS", "linux": "Linux"}
    sys.exit(f"Hiraya runs on Windows only; this is {names.get(sys.platform, sys.platform)}.")

import running
import settings_file
import voice
import windows

ROOT = running.ROOT
sys.path.insert(0, os.path.join(ROOT, "hooks"))
import common  # noqa: E402


def log_tail():
    try:
        with open(running.log_file(), encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-15:]).strip()
    except OSError:
        return ""


def show_window():
    """Open the log window without taking the keyboard (does nothing if it is already open)."""
    if settings_file.load().get("show_window", True) is False:
        return
    windows.start_in_window([sys.executable, os.path.join(ROOT, "log_window.py")], cwd=ROOT)


def tell(text):
    """Print this, and show it in a Windows message as well."""
    print(text)
    windows.start_apart([sys.executable, "-c", "import sys, windows; windows.alert(sys.argv[1])", text],
                        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)          # apart: this one need not wait


def no_tkinter():
    """True, after saying so in a Windows message, when Python's window toolkit is missing."""
    try:
        import tkinter  # noqa: F401
        return False
    except ImportError:
        tell(windows.TK_MISSING)
        return True


def no_writing():
    """True, after saying so in a Windows message, when she may not write in her folders."""
    for folder in (common.HERE, running.log_dir()):
        # make an empty file and delete it again, in the hooks folder and in the log folder
        test = os.path.join(folder, f".write_test_{os.getpid()}")
        try:
            os.makedirs(folder, exist_ok=True)
            common.touch(test)
            os.remove(test)
        except OSError as e:
            tell(f"{common.name()} cannot start, because writing in this folder is not allowed:\n\n"
                 f"{folder}\n\n{e.strerror or e}\n\nSmall files are kept there while "
                 f"{common.name()} runs. Move the project to a folder of your own, or allow writing there.")
            return True
    return False


def show_editor(program, name):
    """Open one of the windows: a program of its own, which stays when she closes."""
    if no_tkinter():
        return 1
    windows.start_apart([sys.executable, os.path.join(ROOT, program)], cwd=ROOT,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
    print(f"The {name} is opening.")
    return 0


def show_orb():
    """Open the orb (orb.py does nothing if it is already open or "avatar" is "none")."""
    if str(settings_file.load().get("avatar", "")).lower() != "none" and no_tkinter():
        return
    command = [sys.executable, os.path.join(ROOT, "orb.py"), str(windows.claude_pid() or "")]
    options = dict(cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    windows.start_apart(command, **options)


def close_orb():
    """Close the orb, so the next start reads its settings again."""
    if not windows.claimed(running.AVATAR):
        return                  # not open: the saved id may belong to another program by now

    # the avatar wrote its process id here when it opened
    try:
        with open(common.ORB_PID_FILE) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return

    # close that process and what it started
    windows.kill_tree(pid)


def run_startup(orb_was_open):
    """Run your command named in "startup_command", once the avatar is up. Nothing is said:
    she is greeting you. One that does not fit the avatar is skipped quietly."""
    # Step 1: which command, if any
    settings = settings_file.load()
    word = settings.get("startup_command") or ""
    if isinstance(word, dict):                      # one for each avatar
        now = str(settings.get("avatar", "orb")).strip().lower()
        word = next((v for k, v in word.items() if k.strip().lower() == now), "") or ""
    word = str(word).strip().lstrip("-").lower()
    if not word:
        return

    # Step 2: is there such a command, and does it fit this avatar?
    command = common.own_command(word)
    if not command:
        common.log(f"startup_command: there is no command of yours named {word!r}")
        return
    if not command["fits"]:
        return

    # Step 3: wait until the avatar is up, at most 15 seconds
    if str(settings.get("avatar", "orb")).lower() != "none" and not orb_was_open:
        end = time.time() + 15          # the orb clears old requests while it opens
        while time.time() < end and not os.path.exists(common.ORB_READY_FILE):
            time.sleep(0.1)

    # Step 4: run it
    os.environ["HIRAYA_QUIET"] = "1"                # an animation's own line would cut her greeting
    try:
        common.run_own(command)
    finally:
        del os.environ["HIRAYA_QUIET"]


# the name in the code: the name for pip
LIBRARIES = {"numpy": "numpy",
             "sounddevice": "sounddevice",
             "faster_whisper": "faster-whisper"}


def missing_libraries(python):
    """The libraries listen.py needs that the venv does not have; None if its Python won't run."""
    # a small program for the Python in .venv: print which of these names it cannot find
    check = ("import importlib.util, sys; "
             "print(*[n for n in sys.argv[1:] if importlib.util.find_spec(n) is None])")
    try:
        done = subprocess.run([python, "-c", check, *LIBRARIES], capture_output=True, text=True,
                              timeout=30, creationflags=windows.NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode:
        return None
    return [LIBRARIES[name] for name in done.stdout.split()]


def show_requirements(problem):
    """Say what is missing and how to get it. Nothing is installed from here."""
    print(f"{common.name()} cannot start: {problem}\n"
          "\n"
          "What you need:\n"
          "  - Windows, with Claude Code running in a terminal\n"
          "  - Python 3.13 for the project's libraries\n"
          "  - the libraries in requirements.txt (faster-whisper is the speech recognition)\n"
          "  - a microphone\n"
          "  - internet once, to download the libraries and the speech model\n"
          "\n"
          "To set it up, run these yourself in the project folder:\n"
          f"  {ROOT}\n"
          "    py -3.13 -m venv .venv\n"
          "    .venv\\Scripts\\pip install -r requirements.txt\n"
          "\n"
          "Optional: piper-tts gives a nicer voice. See README.md.")


def warn_if_not_terminal():
    """She types into a terminal. Claude Code says how it was started in this variable ("cli" in
    a terminal). It is not documented, so an unfamiliar value only warns."""
    how = os.environ.get("CLAUDE_CODE_ENTRYPOINT", "")
    if how and how != "cli":
        print(f"Warning: this Claude Code session does not look like a terminal ({how}). "
              f"{common.name()} types into a terminal, so what you say may not arrive.\n"
              "Support for the app is not built yet. If you would like it, you are welcome to "
              "improve the code and extend it there.")


def start(greet, restarted=False):
    warn_if_not_terminal()

    # Step 1: already running? Then only show what may have been closed
    if running.is_running():
        show_window()
        show_orb()
        print(f"{common.name()} is already running.")
        print(common.persona())
        return 0

    # Step 2: can it run here? Is writing allowed, is settings.json fine, are the libraries there?
    if no_writing():
        return 1
    problem = settings_file.problem()
    if problem:                                     # she still starts
        tell(f"{problem}\n\nUntil it is corrected, the default settings are used. After you have "
             "corrected it, restart with /hiraya --restart.")

    python = windows.venv_python(ROOT, window=False)
    if not os.path.exists(python):
        show_requirements("there is no .venv folder yet.")
        return 1

    missing = missing_libraries(windows.venv_python(ROOT))
    if missing is None:
        show_requirements("the Python in .venv does not run; delete .venv and set it up again.")
        return 1
    if missing:
        show_requirements(f"missing from .venv: {', '.join(missing)}.")
        return 1

    # Step 3: the command that starts the listener (listen.py), with the process id of Claude Code, so it
    # knows where to type and closes together with it
    command = [python, os.path.join(ROOT, "listen.py"), "--background"]
    watch = windows.claude_pid()
    if watch:
        command += ["--claude-pid", str(watch)]
    if restarted:
        command.append("--restarted")
    elif not greet:
        command.append("--no-greeting")

    # Step 4: tidy up, then start it as a program of its own. What it prints goes to the log
    running.forget_pid()
    running.delete_old_logs()
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    running.write_log(f"{running.STARTED}{time.strftime('%H:%M:%S')} ---\n")
    with open(running.log_file(), "a", encoding="utf-8") as log:      # for errors at start
        options = dict(cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        child = windows.start_apart(command, **options)

    # Step 5: wait until it has written down its process id, at most 60 seconds
    end = time.time() + 60
    while time.time() < end and child.poll() is None and running.read_pid() is None:
        time.sleep(0.2)
    if running.read_pid() is None or child.poll() is not None:
        print(f"{common.name()} did not start. Last lines of {running.log_file()}:\n{log_tail()}")
        return 1

    # Step 6: the log window, the avatar and your startup command
    show_window()
    orb_was_open = windows.claimed(running.AVATAR)
    if not orb_was_open:
        common.take(common.ORB_READY_FILE)
    show_orb()
    if not restarted:
        run_startup(orb_was_open)

    # Step 7: say so. Claude reads what is printed here, also the persona
    print(f"{common.name()} is starting (loading the speech model takes a few seconds).")
    if not watch:
        print(f"Claude Code's process was not found, so {common.name()} will not close with it.")
    print(common.persona())
    return 0


def stop(goodbye=True):
    """Close Hiraya. Up to three programs are ended here, all of them Hiraya's own: the voice, the
    listener and the avatar. Claude Code and your terminal are never closed, and neither are the pose
    editor and the settings window. The log window is left to close by itself."""
    # Step 1: read the process id of the listener (listen.py) from hooks\.hiraya.pid. The listener
    # wrote it there when it started. Nothing is closed yet
    pid = running.read_pid()

    # Step 2: end the voice (voice.py), if it is speaking. stop_speaking() first compares when that
    # process started with when its id was saved, so another program with the same id is left alone
    common.stop_speaking()

    # Step 3: is the listener really running? This asks Windows for its mutex and does not trust the
    # file: after a crash the file is still there, and its id may belong to another program by now.
    # Not running: remove the old file, and close nothing
    if not running.is_running():
        running.forget_pid()
        print(f"{common.name()} is not running.")
        return 0

    # it is running, but there is no id in the file: do not guess which process it could be
    if pid is None:
        print(f"{common.name()} is running, but the process id is unknown. Close Claude Code to turn it off.")
        return 1

    # Step 4: end the listener. kill_tree() runs "taskkill /PID <pid> /T /F": this process and what it
    # started (/T), without asking it first (/F). It has no window that could be asked. This closes the
    # microphone. If it did not work, say so and leave the rest open
    if not windows.kill_tree(pid):
        print(f"Could not close {common.name()}.")
        return 1

    # Step 5: remove hooks\.hiraya.pid, as that id means nothing any more
    running.forget_pid()

    # Step 6: end the avatar (orb.py) in the same way: only when its mutex says it is open
    close_orb()

    # Step 7: say goodbye. Not when restarting
    if goodbye:
        voice.speak(common.line("exit_line"))     # so you hear that she closed
        print(f"{common.name()} is off.")
    return 0


def restart():
    """Close and start again, so changed settings and code are picked up."""
    # Step 1: close Hiraya, without the goodbye. If that did not work, do not start a second one
    if stop(goodbye=False):
        return 1

    # Step 2: wait until Windows has let go of the listener's mutex, at most 10 seconds. Before that,
    # start() would think that Hiraya is still running
    end = time.time() + 10
    while running.is_running() and time.time() < end:
        time.sleep(0.1)
    if running.is_running():
        print(f"{common.name()} did not close, so the restart was not done.")
        return 1

    # Step 3: leave a note (hooks\.restarted) that restart_line must be said. The hook says it before the
    # reply that is coming; if none comes, the new listener says it
    common.touch(common.RESTARTED_FILE)

    # Step 4: start again, with the settings and the code as they are now. No greeting, no startup command
    failed = start(greet=False, restarted=True)

    # Step 5: it did not start, so there is nothing to say: take the note away
    if failed:
        common.take(common.RESTARTED_FILE)
    return failed


def idle():
    """Leave the request for listen.py, which owns the listening state."""
    if not running.is_running():
        print(f"{common.name()} is not running.")
        return 0

    after = os.path.exists(common.REPLYING_FILE)   # a reply is coming: do not talk over it
    if after:
        common.touch(common.CLOSING_FILE)

    with open(common.IDLE_FILE, "w", encoding="utf-8") as f:
        f.write("after_reply" if after else "")
    print(f"{common.name()} is going idle.")
    return 0


def wake():
    """Leave the request for listen.py, as idle() does."""
    if not running.is_running():
        print(f"{common.name()} is not running.")
    else:
        common.touch(common.WAKE_FILE)
        print(f"{common.name()} is waking up.")
    return 0


def repeat():
    """Say the last reply again. During a spoken reply, the reply hook does it instead."""
    if not running.is_running():
        print(f"{common.name()} is not running.")
    elif os.path.exists(common.REPLYING_FILE):
        common.touch(common.REPEAT_FILE)
        print(f"{common.name()} will repeat the last reply.")
    else:
        common.say(common.last_reply())
        print(f"{common.name()} is repeating the last reply.")
    return 0


def compact(topic=""):
    """Ask for the Claude Code session to be compacted: Claude writes a summary that takes the place of
    the conversation so far.

    This uses tokens of your own Claude plan: Claude has to read the whole session to sum it up, so a
    long session costs more. After that, each message costs less, because the session is short again.
    Hiraya never compacts by itself: only when you say the phrase, use the menu, or run --compact (or ask
    Claude to run it).

    Nothing is typed here. This only leaves a request; the listener (listen.py) types the command."""
    # Step 1: is there a listener that can type it?
    if not running.is_running():
        print(f"{common.name()} is not running.")

    # Step 2: is it turned on? A blank claude_compact_phrase in settings.json turns all of this off
    elif not settings_file.load().get("claude_compact_phrase"):
        print("Voice compact is off (claude_compact_phrase is blank).")

    # Step 3: was it asked for already, or is it busy now? Then not a second time, as that would cost
    # tokens again. This lasts until Claude Code says it is done, or for compact_wait_seconds
    elif common.compacting():
        said = common.line("compact_wait_line")
        print(said)
        if not os.path.exists(common.REPLYING_FILE):
            common.say(said)

    # Step 4: leave the request
    else:
        # hooks\.compacting: remembers that it was asked for, for step 3
        common.touch(common.COMPACTING_FILE)

        # hooks\.compact: the request, with the topic to keep, or empty. As one line, because a line break
        # would act as Enter. Written to a second file first, so that the listener never reads half of it
        with open(common.COMPACT_FILE + ".tmp", "w", encoding="utf-8") as f:
            f.write(" ".join(topic.split()))
        os.replace(common.COMPACT_FILE + ".tmp", common.COMPACT_FILE)

        # What happens next, in take_compact_request() of listen.py: it looks twice a second, waits until
        # no reply is coming, and types /compact with the topic and claude_compact_keep, then Enter. Not
        # while a question is on the screen: then the request is dropped
        print(f"{common.name()} will compact the session after this reply.")
    return 0


def show_help():
    """Print the commands and read their names. During a spoken reply, the reply is read instead."""
    print(common.help_list())
    if running.is_running() and not os.path.exists(common.REPLYING_FILE):
        common.say(common.help_speech())
    return 0


def show_mouse():
    """The avatar goes to the mouse pointer. During a spoken reply, the reply is read instead."""
    if not running.is_running():
        print(f"{common.name()} is not running.")
        return 0
    said = common.point_at_mouse()
    print(said)
    if not os.path.exists(common.REPLYING_FILE):
        common.say(said)
    return 0


def layer(back):
    """The avatar behind the windows or in front. During a spoken reply, the reply is read."""
    if not running.is_running():
        print(f"{common.name()} is not running.")
        return 0
    said = common.set_layer(back)
    print(said)
    if not os.path.exists(common.REPLYING_FILE):
        common.say(said)
    return 0


def own(command):
    """One of your commands. During a spoken reply, the reply is read instead."""
    if not running.is_running():
        print(f"{common.name()} is not running.")
        return 0
    said = common.run_own(command)
    print(said or "Done.")
    if said and not os.path.exists(common.REPLYING_FILE):
        common.say(said)
    return 0


def open_logs():
    folder = running.log_dir()
    try:
        os.makedirs(folder, exist_ok=True)
        windows.open_folder(folder)
    except OSError as e:
        print(f"Could not open the log folder {folder}: {e}")
        return 1
    print(f"Opened {folder}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Start or stop Hiraya.", add_help=False)
    what = ap.add_mutually_exclusive_group()
    what.add_argument("-h", "--help", "--list", action="store_true", help="list the commands")
    what.add_argument("--exit", action="store_true", help="turn Hiraya off")
    what.add_argument("--restart", action="store_true", help="close and start again")
    what.add_argument("--no-greeting", action="store_true", help="start without the greeting")
    what.add_argument("--mouse", "--pointer", action="store_true", help="appear beside the pointer")
    what.add_argument("--background", action="store_true", help="let windows cover the avatar")
    what.add_argument("--foreground", action="store_true", help="keep the avatar on top")
    what.add_argument("--repeat", action="store_true", help="say the last reply again")
    what.add_argument("--logs", action="store_true", help="open the log folder")
    what.add_argument("--pose-editor", "--editor", action="store_true", help="open the avatar pose editor")
    what.add_argument("--settings", action="store_true", help="open the settings window")
    what.add_argument("--idle", action="store_true", help="stop listening until the wake phrase")
    what.add_argument("--wake", action="store_true", help="from idle back to listening")
    what.add_argument("--compact", nargs="?", const="", metavar="TOPIC",
                      help="compact the session after the reply, focusing on TOPIC if given")

    given = sys.argv[1:]
    if len(given) == 1 and given[0].startswith("--"):       # yours first: it may replace a built-in
        command = common.own_command(given[0][2:])
        if command:
            return own(command)

    args, unknown = ap.parse_known_args()
    if unknown:
        print("That command is not built yet.")
        return 1

    # one of these was given, or none: then start
    if args.help:
        return show_help()
    if args.mouse:
        return show_mouse()
    if args.background or args.foreground:
        return layer(args.background)
    if args.compact is not None:
        return compact(args.compact)
    if args.restart:
        return restart()
    if args.repeat:
        return repeat()
    if args.idle:
        return idle()
    if args.wake:
        return wake()
    if args.pose_editor:
        return show_editor("editor.py", "avatar pose editor")
    if args.settings:
        return show_editor("settings_editor.py", "settings window")
    if args.logs:
        return open_logs()
    return stop() if args.exit else start(greet=not args.no_greeting)


if __name__ == "__main__":
    sys.exit(main())
