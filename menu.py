"""The avatar's right-click menu. orb.py opens it. Every item runs as if typed, through
hiraya.py, so the menu does nothing of its own that /hiraya cannot do. Only Model, Skills,
Check usage, Clear and Exit Claude Code type into Claude Code themselves, as you would."""
import ctypes
import os
import re
import subprocess
import sys
import threading
import tkinter
from ctypes import wintypes

import model_now
import running
import settings_file
import terminal
import windows

sys.path.insert(0, os.path.join(settings_file.ROOT, "hooks"))
import common  # noqa: E402

# Built-in commands in the Commands menu: (label, what it runs, setting that must not be blank).
# With -- it is an option of hiraya.py; with / it is typed into Claude Code
BUILT_IN = (("Restart", "--restart", None),
            ("Compact session", "--compact", "claude_compact_phrase"),
            ("Check usage", "/usage", None),
            ("Repeat last reply", "--repeat", None),
            ("Open logs", "--logs", None))

# A tiny Python program, written as text: it starts another program and then ends at once.
#
# Why it is needed: Exit and Restart close the avatar and everything the avatar started (taskkill /T
# goes from parent to child). This menu belongs to the avatar, so without a go-between the restart
# would be the avatar's own child, and would be closed halfway through its work.
#
#   without:  avatar -> restart                  closed together with the avatar
#   with:     avatar -> go-between -> restart    the go-between has ended, so the chain is broken
#                                                and the restart goes on
GO_BETWEEN = ("import subprocess, sys; subprocess.Popen(sys.argv[1:], "
              "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, "
              f"creationflags={windows.NO_WINDOW | windows.NEW_GROUP})")


def apart(command, claude):
    """Start a program that goes on by itself, also when the avatar closes: hiraya.py with an option,
    or Notepad. No console window. The program is told the process id of Claude Code (claude), so it
    knows which Claude Code it belongs to."""
    # a copy of our own environment with one name added; nothing is saved in Windows
    env = {**os.environ, "HIRAYA_CLAUDE_PID": str(claude)} if claude else None
    windows.start_apart([sys.executable, "-c", GO_BETWEEN, *command], cwd=settings_file.ROOT, env=env,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)


# What may be typed after "/": letters, digits and : . _ [ ] - only. So no spaces, and nothing else
# from settings.json can be typed into Claude Code
SLASH = re.compile(r"[A-Za-z0-9][A-Za-z0-9:._\[\]-]*")      # a model or skill name


def names(settings, key):
    """The usable names in this list of the settings."""
    chosen = settings.get(key)
    found = [str(name).strip().lstrip("/") for name in chosen] if isinstance(chosen, list) else []
    return [name for name in found if SLASH.fullmatch(name)]


def type_command(claude, text):
    """Type text and Enter into Claude Code; say so in a message when that is not possible.
    terminal.command() does the typing. It types nothing when a question is waiting, or when a
    message of yours is still unsent in the prompt."""
    def work():
        problem = terminal.command(claude, text)
        if problem:
            running.write_log(f"menu {text}: {problem}\n")
            windows.alert(f"{text} was not sent:\n{problem}.", settings_file.load()["name"])

    threading.Thread(target=work, daemon=True).start()       # reading the screen takes a moment


def open_settings(claude):
    """settings.json in Notepad; made first, empty, when there is none."""
    # writes settings.json only when it does not exist yet; yours is never overwritten here
    if not os.path.exists(settings_file.PATH):
        with open(settings_file.PATH, "w", encoding="utf-8") as f:
            f.write("{\n}\n")

    apart(["notepad.exe", settings_file.PATH], claude)


def build(root, claude):
    """The menu as things are now: settings and your commands are read each time.
    claude is the process id of Claude Code, or None when Hiraya was started without it."""
    # item(): one line in the menu, and what it does when you click it. mark: for a line that can
    # have a mark in front, the variable that tells which line has it, and the value of this one
    def item(menu, label, action, **mark):
        def chosen():
            try:
                action()
            except Exception as e:          # a menu item must not close her
                running.write_log(f"menu {label!r}: {e!r}\n")
        add = menu.add_radiobutton if mark else menu.add_command
        add(label=label, command=chosen, **mark)

    # run(): a line that starts hiraya.py with an option, as if you had typed it after /hiraya
    def run(menu, label, option):
        item(menu, label, lambda: apart(
            [sys.executable, os.path.join(settings_file.ROOT, "hiraya.py"), option], claude))

    settings = settings_file.load()
    menu = tkinter.Menu(root, tearoff=0)

    # Step 1: Settings, and the pose editor
    ways = tkinter.Menu(menu, tearoff=0)
    item(ways, "Text editor", lambda: open_settings(claude))
    run(ways, "Settings editor", "--settings")
    menu.add_cascade(label="Settings", menu=ways)
    if str(settings.get("avatar", "")).strip().lower() == "avatar":      # the one with movable parts
        run(menu, "Avatar pose editor", "--pose-editor")

    # Step 2: Commands. First the built-in ones
    commands = tkinter.Menu(menu, tearoff=0)
    for label, option, needed in BUILT_IN:
        if needed and not settings.get(needed):
            continue
        if not option.startswith("/"):
            run(commands, label, option)
        elif claude:                             # without Claude Code there is nowhere to type
            item(commands, label, lambda text=option: type_command(claude, text))

    # Clear Claude Code types /clear, which starts an empty conversation. Exit Claude Code types /exit,
    # which ends your session. Both need a second click, so neither happens by mistake
    if claude:                                   # without Claude Code there is nowhere to type
        clear = tkinter.Menu(commands, tearoff=0)
        item(clear, "Confirm Clear", lambda: type_command(claude, "/clear"))
        commands.add_cascade(label="Clear Claude Code", menu=clear)

        leave = tkinter.Menu(commands, tearoff=0)
        item(leave, "Confirm Exit", lambda: type_command(claude, "/exit"))
        commands.add_cascade(label="Exit Claude Code", menu=leave)

    # yours that fit this avatar; one that replaces a built-in runs from that built-in's item
    yours = [c for c in common.own_commands() if c["fits"] and not c["replaces"]]
    chosen = settings.get("menu_commands")

    if isinstance(chosen, list):                 # only these, in this order
        order = [str(word).strip().lstrip("-").lower() for word in chosen]
        yours = sorted((c for c in yours if c["word"] in order), key=lambda c: order.index(c["word"]))

    if yours:
        commands.add_separator()
    for c in yours:
        run(commands, c["name"].capitalize(), f"--{c['word']}")
    menu.add_cascade(label="Commands", menu=commands)

    # Step 3: Model and Skills, from the lists in settings.json. These type into Claude Code
    models, skills = names(settings, "menu_models"), names(settings, "menu_skills")
    skills = [name for name in skills if name.lower() not in ("clear", "exit", "quit")]  # in Commands

    if models and claude:                        # without Claude Code there is nowhere to type
        now = model_now.current()                # such as "Opus 5.6", or "" when not known
        chooser = tkinter.Menu(menu, tearoff=0)
        # the model in use has a mark. Kept on the menu, or Python would throw the variable away
        chooser.marked = tkinter.StringVar(
            chooser, next((name for name in models if model_now.is_current(name, now)), ""))
        for name in models:
            item(chooser, name[0].upper() + name[1:], lambda name=name: type_command(claude, f"/model {name}"),
                 variable=chooser.marked, value=name)
        menu.add_cascade(label=f"Model ({now})" if now else "Model", menu=chooser)

    if skills and claude:
        chooser = tkinter.Menu(menu, tearoff=0)
        for name in skills:
            item(chooser, name[0].upper() + name[1:], lambda name=name: type_command(claude, f"/{name}"))
        menu.add_cascade(label="Skills", menu=chooser)

    # Step 4: idle or awake, background or foreground, and exit. Only the one that fits now is shown;
    # the flag files in hooks tell which
    menu.add_separator()
    if settings.get("wake_word", True) is not False:      # hotkey only: nothing to idle or wake
        if os.path.exists(common.ASLEEP_FILE):
            run(menu, "Wake up Assistant", "--wake")
        else:
            run(menu, "Go idle", "--idle")
        menu.add_separator()

    if os.path.exists(common.BACK_FILE):
        run(menu, "Foreground Assistant", "--foreground")
    else:
        run(menu, "Background Assistant", "--background")

    # closes Hiraya only; Claude Code goes on
    menu.add_separator()
    run(menu, "Exit Assistant", "--exit")
    return menu


def show(root, window, x, y, claude):
    """Open the menu at x, y. The avatar's window never takes the keyboard, but a menu only
    closes on a click elsewhere when its program is in front: so it is, while the menu is open."""
    # Tell Python which types these Windows functions take
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND
    user.SetForegroundWindow.argtypes = [wintypes.HWND]

    menu = None
    # the window you are in now, to give it back afterwards
    before = user.GetForegroundWindow()
    try:
        # throw away the menu from the last time, with its submenus, so they don't pile up in memory.
        # Not right after it closes: the item you clicked may still have to run
        for old in root.winfo_children():
            if isinstance(old, tkinter.Menu):
                old.destroy()

        menu = build(root, claude)
        user.SetForegroundWindow(window)
        menu.tk_popup(x, y)                     # returns when the menu has closed
    except Exception as e:
        running.write_log(f"menu not shown: {e!r}\n")
    finally:
        if menu:
            menu.grab_release()
        if before and user.GetForegroundWindow() == window:
            user.SetForegroundWindow(before)    # back to where you were typing
