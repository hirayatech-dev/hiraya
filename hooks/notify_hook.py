"""Notification hook: Claude Code is waiting for a permission. While Hiraya runs, set the
"blocked" flag and say so aloud. She sends nothing until the question is gone (listen.py)."""
import common

try:
    data = common.read_input()
    message = str(data.get("message", ""))
    common.debug("Notification", data, message)
    kind = data.get("notification_type")
    asked = kind == "permission_prompt" if kind else "permission" in message.lower()
    if asked and common.running.is_running():
        common.block()
        common.say(common.line("permission_line"))
except Exception as e:       # a hook must never break the session
    common.debug("notify_hook error", {}, repr(e))
