"""The parts that only work on Windows: processes, starting programs, keys, clipboard, sound
and the built-in voice. Standard library only, and it imports nothing of the project. The
avatar's window is in windows_orb.py; typing into Claude Code's console is in terminal.py."""
import ctypes
import os
import subprocess
import time
import winsound
from ctypes import wintypes

NO_WINDOW = 0x08000000      # no console window for a program she starts
NEW_GROUP = 0x00000200
BREAKAWAY = 0x01000000      # outlive the command that started her
SYNCHRONIZE = 0x00100000
QUERY_LIMITED = 0x1000      # may ask when a process started

KEYS = {f"F{n}": 0x6F + n for n in range(1, 13)}            # names for the "hotkey" setting
KEYS.update({"PAUSE": 0x13, "SCROLLLOCK": 0x91})
VK_CONTROL, VK_V = 0x11, 0x56

# Windows' own programs, with their full path. By name alone, Windows would look in the current folder
# before its system folder, and the hooks run in whatever folder Claude Code is open in
SYSTEM32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
TASKKILL = os.path.join(SYSTEM32, "taskkill.exe")
POWERSHELL = os.path.join(SYSTEM32, "WindowsPowerShell", "v1.0", "powershell.exe")

# PowerShell loads Windows' speech engine. The text and voice name are passed
# through environment variables, so quotes in a sentence cannot break the command.
SPEECH_SCRIPT = """
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($env:HIRAYA_LIST) { $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }; exit }
if ($env:HIRAYA_VOICE) { $s.SelectVoice($env:HIRAYA_VOICE) }
$s.Rate = [int]$env:HIRAYA_RATE
$s.Speak($env:HIRAYA_TEXT)
"""

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE

user32 = ctypes.WinDLL("user32")

_mine = []


TK_MISSING = ("A part of Python called tkinter is missing. It is needed to show the avatar and the "
              "editor.\n\nRun the Python installer again, choose Modify, tick \"tcl/tk and IDLE\" "
              "and finish. Then try again.")


def alert(text, title="Hiraya"):
    """A Windows message with an OK button. It needs nothing but Windows itself."""
    user32.MessageBoxW(None, ctypes.c_wchar_p(text), ctypes.c_wchar_p(title), 0x30 | 0x40000)


# Shown with every question that ends in recycle().
NO_BIN = ("A USB stick or network folder may have no Recycle Bin. If this project is on one, the files "
          "are deleted for good.")


class FileOperation(ctypes.Structure):
    _fields_ = [("window", wintypes.HWND), ("what", wintypes.UINT), ("files", ctypes.c_void_p),
                ("to", ctypes.c_void_p), ("flags", ctypes.c_ushort), ("stopped", wintypes.BOOL),
                ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]


def recycle(paths):
    """Move these files to the Recycle Bin. Raises OSError when that did not work. Windows asks
    nothing here, so ask first, and show NO_BIN: a drive without a bin deletes them for good."""
    names = ctypes.create_unicode_buffer("\0".join(os.path.abspath(p) for p in paths) + "\0")
    job = FileOperation(what=3, files=ctypes.addressof(names),      # 3: delete
                        flags=0x40 | 0x10 | 0x4 | 0x400)            # to the bin, without questions
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(job))
    if code or job.stopped:
        raise OSError(f"Windows could not move them to the Recycle Bin ({code}).")


# --- one copy at a time ---

def claim(name):
    """True if this process is now the only holder of name. Kept until the process ends."""
    # make the mutex, or open it when another program has made it; it is not closed here: Windows
    # does that when this program ends, and then the name is free again
    _mine.append(kernel32.CreateMutexW(None, False, name))
    return ctypes.get_last_error() != 183                 # ERROR_ALREADY_EXISTS


def claimed(name):
    """True while some process holds name."""
    # open the mutex, only to see whether it exists
    handle = kernel32.OpenMutexW(SYNCHRONIZE, False, name)
    if handle:
        # close it again, or it would seem to be in use because of us
        kernel32.CloseHandle(handle)
    return bool(handle)


def bring_forward(ending):
    """Put the window whose title ends with this in front. True if there is one."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(window, _):
        title = ctypes.create_unicode_buffer(300)
        user32.GetWindowTextW(wintypes.HWND(window), title, 300)
        if title.value.endswith(ending) and user32.IsWindowVisible(wintypes.HWND(window)):
            found.append(window)
        return not found                                 # stop at the first

    user32.EnumWindows(each, 0)
    if found:
        window = wintypes.HWND(found[0])
        if user32.IsIconic(window):
            user32.ShowWindow(window, 9)                 # back from the taskbar
        user32.SetForegroundWindow(window)
    return bool(found)


# --- processes ---

def alive(pid):
    """True while that process is still running."""
    # open the process with this id, only to see whether it has ended. It is the one that speaks
    # (voice.py), or Claude Code when she restarts herself (claude_pid below)
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not handle:
        return False
    running = kernel32.WaitForSingleObject(handle, 0) == 0x102     # WAIT_TIMEOUT
    # give the handle back; the process itself goes on
    kernel32.CloseHandle(handle)
    return running


def started(pid):
    """When that process started, as time.time() counts, or None if it cannot be asked."""
    # open the process with this id, only to ask when it started. It should be the one that speaks
    # (voice.py): common.stop_speaking() asks, to be sure before it closes it
    handle = kernel32.OpenProcess(QUERY_LIMITED, False, pid)
    if not handle:
        return None
    times = [wintypes.FILETIME() for _ in range(4)]       # started, ended, kernel, user
    ok = kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times))
    # give the handle back; the process itself goes on
    kernel32.CloseHandle(handle)
    if not ok:
        return None
    ticks = times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
    return ticks / 1e7 - 11644473600                      # 100 ns since 1601, to seconds since 1970


def wait_for_exit(pid):
    """Block until that process ends. False if it cannot be watched."""
    # open the process with this id, only to wait until it ends. It is Claude Code: when it closes,
    # she closes too (listen.py)
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not handle:
        return False
    kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)      # INFINITE
    # give the handle back; the process has ended by now
    kernel32.CloseHandle(handle)
    return True


def kill_tree(pid):
    """End that process and everything it started. True if it worked. pid is always one of her own
    parts, and each caller first makes sure that the saved id is still that part:
    - the voice (voice.py), from hooks\\.speaking.pid: common.stop_speaking() checks when it started
    - the avatar (orb.py), from hooks\\.orb.pid: hiraya.close_orb() checks that it is open
    - the listener (listen.py), from hooks\\.hiraya.pid: hiraya.stop() checks that it is running"""
    return subprocess.run([TASKKILL, "/PID", str(pid), "/T", "/F"], capture_output=True,
                          creationflags=NO_WINDOW).returncode == 0


class Entry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
                ("threads", wintypes.DWORD), ("parent", wintypes.DWORD),
                ("priority", ctypes.c_long), ("flags", wintypes.DWORD),
                ("name", ctypes.c_wchar * 260)]


def claude_pid():
    """The nearest claude.exe (or else node.exe) above this process, or None.
    A restart by voice runs apart from her old program, so the chain above it is cut: the old
    program hands the id on in HIRAYA_CLAUDE_PID, used while that process is still running."""
    handed = os.environ.get("HIRAYA_CLAUDE_PID", "")
    if handed.isdigit() and alive(int(handed)):
        return int(handed)
    k = kernel32
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE,
                                                             ctypes.POINTER(Entry)]
    # take a list of all running processes, as Task Manager shows them
    snapshot = k.CreateToolhelp32Snapshot(0x2, 0)          # processes
    table, entry = {}, Entry()
    entry.size = ctypes.sizeof(Entry)
    found = k.Process32FirstW(snapshot, ctypes.byref(entry))
    while found:
        table[entry.pid] = (entry.parent, entry.name.lower())
        found = k.Process32NextW(snapshot, ctypes.byref(entry))
    # throw the list away; the processes are not touched
    k.CloseHandle(snapshot)

    chain, pid = [], os.getpid()
    while pid in table and pid not in [p for p, _ in chain]:
        parent, name = table[pid]
        chain.append((pid, name))
        pid = parent
    for wanted in ("claude.exe", "node.exe"):
        for pid, name in chain:
            if name == wanted:
                return pid
    return None


# --- starting programs ---

def venv_python(root, window=True):
    """The project venv's Python; window=False gives the one without a console."""
    return os.path.join(root, ".venv", "Scripts", "python.exe" if window else "pythonw.exe")


def start_hidden(command, **options):
    """Start a program with no window."""
    return subprocess.Popen(command, creationflags=NO_WINDOW, **options)


def start_apart(command, **options):
    """Start a program with no window that stays when the one that started it ends."""
    try:
        return subprocess.Popen(command, creationflags=NO_WINDOW | NEW_GROUP | BREAKAWAY, **options)
    except PermissionError:          # breaking away is not allowed here
        return subprocess.Popen(command, creationflags=NO_WINDOW | NEW_GROUP, **options)


def start_in_window(command, **options):
    """Start a program in its own console window, without taking the keyboard."""
    info = subprocess.STARTUPINFO()
    info.dwFlags, info.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 4   # show, do not activate
    options["startupinfo"] = info
    try:
        return subprocess.Popen(command, creationflags=subprocess.CREATE_NEW_CONSOLE | BREAKAWAY,
                                **options)
    except PermissionError:
        return subprocess.Popen(command, creationflags=subprocess.CREATE_NEW_CONSOLE, **options)


def open_folder(path):
    """Show a folder in Explorer."""
    os.startfile(path)


def set_title(text):
    """The title of this program's console window."""
    kernel32.SetConsoleTitleW(text)


# --- keys and clipboard ---

def key_down(vk):
    """True while the key is held, whichever window has focus."""
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def press(*vks):
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)


def paste(text):
    """Put text on the clipboard and press Ctrl+V in the focused window (no Enter)."""
    subprocess.run([POWERSHELL, "-NoProfile", "-Command", "Set-Clipboard -Value $env:HIRAYA_TEXT"],
                   env={**os.environ, "HIRAYA_TEXT": text}, check=True, creationflags=NO_WINDOW)
    time.sleep(0.05)
    press(VK_CONTROL, VK_V)


# --- sound ---

def beep(freq, milliseconds=60):
    winsound.Beep(freq, milliseconds)


def play(wav):
    """Play WAV bytes, and return when they are over."""
    winsound.PlaySound(wav, winsound.SND_MEMORY)


def sapi(**env):
    """Run Windows' speech engine: HIRAYA_TEXT, HIRAYA_VOICE, HIRAYA_RATE, or HIRAYA_LIST."""
    return subprocess.run([POWERSHELL, "-NoProfile", "-Command", SPEECH_SCRIPT],
                          env={**os.environ, **env}, capture_output=True, text=True,
                          creationflags=NO_WINDOW)    # no blank window when she has none
