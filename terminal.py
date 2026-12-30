"""Type into Claude Code's console, whichever window has focus. Windows only.

READ THIS BEFORE YOU CHANGE ANYTHING HERE. What is typed here is a message to Claude Code, and Claude
Code can change and delete files. Speech recognition also mishears. These are the safeguards:

1. One line only: one_line() takes out line breaks, because a line break would act as Enter.
2. No Enter, unless the setting "autosend" is on, or you chose a command yourself (such as Compact).
   Without it the text waits in the prompt, and you read it and press Enter.
3. No answers by accident: before typing, and again just before Enter, the screen of Claude Code is
   read. With a question on it (a permission question, a menu) Enter would pick a choice, so then
   nothing is typed, or Enter is not pressed. A screen that cannot be read counts as a question.
   The same goes for a screen that covers the prompt, such as /usage: see has_panel().
4. A command is not joined to a message that you have not sent yet: see has_draft().

What this file cannot do: judge what a message says, or stop Claude Code from doing it. That is up to
the permission questions of Claude Code, so keep those on. There is also a very short moment between
the last look at the screen and Enter in which a question could still appear.

Only the console of the Claude Code that started her is typed into and read, no other window. Nothing
that is read is saved or sent.

It runs as a short program of its own (send(), command() and question_waiting() start it), so Hiraya
never has to leave her own console: a process can be attached to only one."""
import ctypes
import os
import re
import subprocess
import sys
import time
from ctypes import wintypes


class KeyEvent(ctypes.Structure):
    """One key going down or up, as Windows describes it.

    Hiraya does not send a message to Claude Code directly; there is no such door. It simulates the
    keys, letter by letter, like an invisible keyboard that is plugged into that one terminal only.
    Claude Code cannot tell these keys from your own fingers. That is why the checks in this file
    matter: a simulated Enter answers a question on the screen just as a real one does.

    This is only for typing. The hotkey that you hold to speak is read by key_down() in windows.py."""
    _fields_ = [("down", wintypes.BOOL), ("repeat", wintypes.WORD), ("vk", wintypes.WORD),
                ("scan", wintypes.WORD), ("char", wintypes.WCHAR), ("state", wintypes.DWORD)]


class InputRecord(ctypes.Structure):
    """One entry in the list of things a console has received; here always a key."""
    _fields_ = [("type", wintypes.WORD), ("key", KeyEvent)]


def one_line(text):
    """The text without line breaks and control characters. A line break would act as Enter and send
    half a message; Esc or Ctrl+C would do something else again. Each becomes a space."""
    text = "".join(c if c.isprintable() and ord(c) < 0x10000 else " " for c in text)
    return " ".join(text.split())


def type_into(pid, text):
    """Put text into the prompt of Claude Code, as if it was typed. Returns an error text, or ''.
    pid: the process id of Claude Code. It looks at nothing first and presses no Enter, unless text
    is the Enter itself: only type_and_enter() does that, after its checks.

    Why this works while the terminal is minimized or behind other windows: it does not press keys on
    your keyboard, which would go to the window in front. Every console has a list of the keys it has
    received, and the program in it reads from that list. This adds to the list of Claude Code's
    console directly, so it makes no difference where its window is, and what you are typing
    elsewhere is not disturbed. Reading the screen (read_console) goes around the window too."""
    # Tell Python which types these Windows functions take
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.WriteConsoleInputW.argtypes = [wintypes.HANDLE, ctypes.POINTER(InputRecord), wintypes.DWORD,
                                     ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]

    # Step 1: let go of our own console (a process can be attached to one only) and join Claude
    # Code's; from here on "the console" is that one
    k.FreeConsole()
    if not k.AttachConsole(pid):
        return f"AttachConsole failed (error {ctypes.get_last_error()})"

    # Step 2: open the keyboard side of that console, to type into it
    handle = k.CreateFileW("CONIN$", 0xC0000000, 3, None, 3, 0, None)   # read/write, existing
    if handle == wintypes.HANDLE(-1).value:
        return f"opening the console input failed (error {ctypes.get_last_error()})"

    # Step 3: make the list of keys: two entries for every character, the key goes down, then up
    records = (InputRecord * (2 * len(text)))()
    for i, char in enumerate(text):
        for j, down in enumerate((True, False)):
            # Enter needs its key code as well as its character
            key = KeyEvent(down, 1, 0x0D if char == "\r" else 0, 0, char, 0)
            records[2 * i + j] = InputRecord(1, key)                    # KEY_EVENT

    # Step 4: hand all the keys over at once, so that nothing gets in between
    written = wintypes.DWORD()
    ok = k.WriteConsoleInputW(handle, records, len(records), ctypes.byref(written))
    error = ctypes.get_last_error()

    # Step 5: close it, and let go of the console; Claude Code goes on
    k.CloseHandle(handle)
    k.FreeConsole()

    # Did Windows take every key?
    if not ok or written.value != len(records):
        return f"writing failed (error {error}, {written.value} of {len(records)} events)"
    return ""


class Coord(ctypes.Structure):
    _fields_ = [("x", wintypes.SHORT), ("y", wintypes.SHORT)]


class BufferInfo(ctypes.Structure):
    _fields_ = [("size", Coord), ("cursor", Coord), ("attributes", wintypes.WORD),
                ("window", wintypes.SMALL_RECT), ("maximum", Coord)]


def read_screen(pid):
    """The visible lines of that process's console, or None if they cannot be read."""
    return read_console(pid)[0]


def read_console(pid):
    """(the visible lines, or None; the cursor's (column, line) among them)
    Only the part of Claude Code's window that you see now, not what has scrolled away.

    It is used only to look before typing, for two things:
    - is a question waiting, such as a permission question? See has_question()
    - is there a message in the prompt that you have not sent yet? See has_draft()
    The text is not kept after that. Claude's replies are not read from here: they come from Claude
    Code's Stop hook (hooks\\speak_reply.py)."""
    # Tell Python which types these Windows functions take
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.GetConsoleScreenBufferInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(BufferInfo)]
    k.ReadConsoleOutputCharacterW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD,
                                              Coord, ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]

    # Step 1: let go of our own console, and join Claude Code's
    k.FreeConsole()
    if not k.AttachConsole(pid):
        return None, (0, 0)

    # Step 2: open the screen side of that console, to read what it shows
    handle = k.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)
    info, lines = BufferInfo(), None
    if handle != wintypes.HANDLE(-1).value:

        # Step 3: ask which lines are visible, and read them from the first to the last
        if k.GetConsoleScreenBufferInfo(handle, ctypes.byref(info)):
            lines = []
            for y in range(info.window.Top, info.window.Bottom + 1):
                row = ctypes.create_unicode_buffer(info.size.x + 1)
                got = wintypes.DWORD()
                if not k.ReadConsoleOutputCharacterW(handle, row, info.size.x, Coord(0, y),
                                                     ctypes.byref(got)):
                    lines = None                 # half a screen could hide a question: use none
                    break
                lines.append(row.value.rstrip())

        # Step 4: close it, and let go of the console; Claude Code goes on
        k.CloseHandle(handle)
    k.FreeConsole()
    return lines, (info.cursor.x, info.cursor.y - info.window.Top)


def has_question(lines):
    """True when the bottom of the screen is a question with choices, where Enter would pick one: for
    example "Do you want to allow this?". Then nothing may be typed.
    Only what is below the last horizontal line counts, so a question quoted in the chat does not.
    It goes by what Claude Code shows today. If a new version words its questions differently, this
    may have to change with it."""
    rules = [i for i, line in enumerate(lines) if line.lstrip().startswith("\u2500" * 20)]
    tail = lines[rules[-1] + 1:] if rules else lines
    text = "\n".join(tail).lower()
    # the help line under a question
    if "esc to cancel" in text or "enter to select" in text:
        return True
    # or a numbered list with an arrow at one of the choices
    chosen = re.search(r"^[\s\u2502]*[\u276f>\u203a]\s*\d\.\s", text, re.M)
    return bool(chosen and re.search(r"^[\s\u2502]*\d\.\s", text, re.M))


def has_panel(lines):
    """True when a screen such as /usage is open. It covers the prompt, so what is typed would not
    become a message. Its help line is at the bottom: (left and right arrow) "to switch", then "Esc to close".

    You could also say or write "esc to close" yourself, so those words alone are not enough:
    1. only the last three lines with text, below the last horizontal line, count: not the chat, and
       not the prompt;
    2. there must be an arrow too, which speech never gives, or a line with nothing but those words."""
    rules = [i for i, line in enumerate(lines) if line.lstrip().startswith("\u2500" * 20)]
    tail = [line.strip().lower() for line in lines[rules[-1] + 1 if rules else 0:] if line.strip()][-3:]
    text = "\n".join(tail)
    arrow = any(sign in text for sign in "\u2190\u2192\u2191\u2193")          # left, right, up, down
    return "esc to close" in text and (arrow or "esc to close" in tail)


def has_draft(lines, cursor):
    """True when there is unsent text in the prompt, the box between the last two horizontal
    lines. A grey suggestion does not count: the cursor is still in front of it."""
    rules = [i for i, line in enumerate(lines) if line.lstrip().startswith("\u2500" * 20)]
    if len(rules) < 2:                           # no prompt box to be seen
        return False
    box = lines[rules[-2] + 1:rules[-1]]
    text = " ".join(line.strip(" \u2502\u00a0") for line in box).strip()
    text = re.sub("^[\u276f>\u203a!]", "", text).strip()
    # where the cursor stands in an empty prompt; further on means that something was typed
    start = len(box[0]) - len(box[0].lstrip(" \u2502\u00a0")) + 2 if box else 2
    return bool(text) and (cursor[1] != rules[-2] + 1 or cursor[0] > start)


def question_waiting(pid):
    """What is in the way on Claude Code's screen: "question", "panel" (see has_panel) or "" for
    nothing. None if the screen cannot be read. listen.py asks this first: with something in the way,
    what you said is dropped, and Hiraya says so."""
    try:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), str(pid), "--question"],
                              capture_output=True, timeout=15, creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {10: "question", 11: "", 13: "panel"}.get(done.returncode)


def type_and_enter(pid, text):
    """Type text, then press Enter. This is the one place where Enter is pressed, so where something
    is really sent. Both only happen when the screen can be read and shows no question.
    Returns (code, problem): 0 sent, 1 nothing typed, 2 typed but Enter not pressed."""
    # first look: is the prompt free? If not, stop before a single letter is typed
    if not screen_is_clear(pid):
        return 1, "a question or another screen may be open; nothing typed"
    problem = type_into(pid, text)
    if problem:
        return 1, problem
    time.sleep(0.3)                  # typed together with the text, Enter counts as a line break
    # second look: a question may have come up meanwhile, and Enter would answer it. The text then
    # stays in the prompt, for you to send or delete
    if not screen_is_clear(pid):
        return 2, "Enter not pressed: a question or another screen may be open"
    # "\r" is the Enter key
    for attempt in range(3):         # attaching to the console can fail once while it redraws
        problem = type_into(pid, "\r")
        if not problem:
            return 0, ""
        time.sleep(0.3)
    return 2, problem


def command(pid, text):
    """Type a command that you chose in the right-click menu, such as /model opus, with Enter. Not when
    a message of yours is still unsent in the prompt: the two would be sent as one.
    Returns what went wrong, or ""."""
    try:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), str(pid), "--enter", "--alone"],
                              env={**os.environ, "HIRAYA_TEXT": one_line(text), "PYTHONIOENCODING": "utf-8"},
                              capture_output=True, encoding="utf-8", errors="replace", timeout=15,
                              creationflags=0x08000000)          # no console window
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    return "" if not done.returncode else done.stdout.strip() or done.stderr.strip()[-300:] or "it did not work"


def screen_is_clear(pid):
    """True only if the screen can be read and shows no question or panel. When in doubt it is False: better
    a message that is not sent than a question that is answered by accident."""
    lines = read_screen(pid)
    return bool(lines and any(lines)) and not has_question(lines) and not has_panel(lines)


enter_missed = False                             # set by send(): text typed, Enter not pressed


def send(pid, text, enter=False):
    """Type text (as one line) into Claude Code. True if the text got there. enter: also send it; for
    what you say, that is the setting "autosend" (listen.py). The text travels in an environment
    variable and not in the command line, so nothing in it can be taken for an option or a command."""
    try:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), str(pid)]
                              + (["--enter"] if enter else []),
                              env={**os.environ, "HIRAYA_TEXT": one_line(text)},
                              capture_output=True, text=True, timeout=15,
                              creationflags=0x08000000)          # no console window
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"could not type into Claude Code: {e}")
        return False
    global enter_missed
    enter_missed = done.returncode == 2          # typed, but Enter was not pressed
    if done.returncode:
        print(f"could not type into Claude Code: {done.stdout.strip() or done.stderr.strip()}")
    return done.returncode in (0, 2)


# The short program that the functions above start: terminal.py PID [--enter] [--alone] | --question
#   PID         the process id of Claude Code
#   --enter     press Enter too, with the checks of type_and_enter()
#   --alone     not when an unsent message is in the prompt
#   --question  type nothing, only tell whether a question or a panel is in the way
if __name__ == "__main__":
    if "--question" in sys.argv:                 # exit code: 10 question, 13 panel, 11 neither, 12 cannot tell
        lines = read_screen(int(sys.argv[1]))
        if not lines or not any(lines):
            sys.exit(12)
        sys.exit(10 if has_question(lines) else 13 if has_panel(lines) else 11)
    pid, text = int(sys.argv[1]), os.environ.get("HIRAYA_TEXT", "")

    # One helper types at a time. The right-click menu and what you say each start their own, and
    # without this your words could land between a command and its Enter. A mutex is a lock that
    # Windows shares between programs: the second helper waits here, at most 8 seconds. Windows
    # frees it when the helper that holds it ends.
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = wintypes.HANDLE
    k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    typing = k.CreateMutexW(None, False, "HirayaTyping")
    if k.WaitForSingleObject(typing, 8000) == 0x102:        # WAIT_TIMEOUT
        if sys.stdout:
            print("something else is still being typed; nothing typed")
        sys.exit(1)

    lines, cursor = read_console(pid) if "--alone" in sys.argv else (None, None)
    if lines and has_draft(lines, cursor):
        code, problem = 1, "there is an unsent message in Claude Code; send or clear it first"
    elif "--enter" in sys.argv:
        code, problem = type_and_enter(pid, text)
    else:
        problem = type_into(pid, text)
        code = 1 if problem else 0
    if problem and sys.stdout:
        print(problem)
    sys.exit(code)
