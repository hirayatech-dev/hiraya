"""Is Hiraya running? One copy at a time, and who she is. Standard library only; used by
listen.py (the program) and hiraya.py (starts and stops her)."""
import os
import re
import time

import settings_file
import windows

ROOT = os.path.dirname(os.path.abspath(__file__))
PID_FILE = os.path.join(ROOT, "hooks", ".hiraya.pid")
STARTED = "--- started "                                  # first words of the line written at each start
MUTEX = "Local\\HirayaListen"                             # exists only while she is running
VIEWER = "Local\\HirayaLog"                               # the same for her log window
AVATAR = "Local\\HirayaOrb"                               # the same for the avatar (orb.py)


def log_dir():
    """Where the logs go: settings.json "log_folder" (a relative one is inside the project),
    default "logs". One log per day."""
    folder = str(settings_file.load().get("log_folder", "")).strip() or "logs"
    return os.path.normpath(os.path.join(ROOT, os.path.expandvars(os.path.expanduser(folder))))


def saving():
    """May what she hears and says be written to disk? settings.json "save_log", default no."""
    return settings_file.load().get("save_log", False) is True


def private(words):
    """The words, or a placeholder when they must not be written down."""
    return words if saving() else "(words not saved)"


def delete_old_logs():
    """Delete daily logs older than "log_days" days (default 7, 0 keeps them all). Only files
    named exactly like her logs are touched."""
    try:
        days = int(settings_file.load().get("log_days", 7))
        if days <= 0:
            return
        folder, today = log_dir(), os.path.basename(log_file())
        name = today[:-len("-YYYY-MM-DD.log")]
        oldest = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
        for entry in os.listdir(folder):
            found = re.fullmatch(re.escape(name) + r"-(\d{4}-\d{2}-\d{2})\.log", entry)
            if found and found[1] < oldest:
                os.remove(os.path.join(folder, entry))
    except (OSError, ValueError):
        pass


def log_file():
    """Today's log: logs\\<log_name>-YYYY-MM-DD.log (settings.json "log_name", default: her name)."""
    name = str(settings_file.load()["log_name"])
    name = re.sub(r'[\\/:*?"<>|]', "", name).strip() or settings_file.DEFAULT_NAME
    return os.path.join(log_dir(), f"{name}-{time.strftime('%Y-%m-%d')}.log")


def write_log(text):
    """Append to today's log. A log that cannot be written must never stop her."""
    try:
        os.makedirs(log_dir(), exist_ok=True)
        with open(log_file(), "a", encoding="utf-8", errors="replace") as f:
            f.write(text)
    except OSError:
        pass


class DailyLog:
    """Stands in for the screen when she has no window; follows the date past midnight."""
    encoding = "utf-8"

    def write(self, text):
        write_log(text)
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return False


def claim(name=MUTEX):
    """True if this process is now the only holder of name. Kept until the process ends."""
    return windows.claim(name)


def is_running():
    return windows.claimed(MUTEX)


def read_pid():
    try:
        with open(PID_FILE) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def write_pid():
    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))


def forget_pid():
    try:
        os.remove(PID_FILE)
    except OSError:
        pass


def wait_for_exit(pid):
    """Block until that process ends. False if it cannot be watched."""
    return windows.wait_for_exit(pid)
