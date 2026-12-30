"""UserPromptSubmit hook: if the message came from Hiraya (starts with the marker)
or is a /hiraya question,
tell Claude to answer in spoken-style paragraphs, illustrations last. Typed messages are left alone.
settings.json "mishear_check": false leaves out the misheard-words rule (saves tokens).

Reminder: Claude gets the persona and, as intent backup, the list of spoken commands, so it can
catch one her matching missed. Given when /hiraya starts her, then every "intent_refresh" spoken
messages, when the text changes, and after a compaction (this script is also the PreCompact
hook). As the SessionStart hook for "compact" it notes that the compaction is over.
"intent_backup": false leaves out the list; the persona still comes back."""
import json
import os
import re
import sys

import common
import settings_file  # importable because common puts the project root on the path

RULE = (
    "Voice mode: this message was spoken to you, {name}, and your answer will be read aloud. "
    "Start with ONE paragraph of plain spoken sentences (several sentences are fine) with "
    "no lists, code, tables, markdown or file paths inside it. Put any diagram, table or "
    "code at the very end, after all the text, and keep the full details there."
)

# spoken_paragraphs 0: she reads the whole reply
ALL_RULE = (
    "Voice mode: this message was spoken to you, {name}, and your whole answer will be read aloud. "
    "Write it as plain spoken sentences, without lists or file paths, and keep it short. Put "
    "any diagram, table or code at the very end, after all the text."
)

MISHEAR_RULE = (
    " The message came from speech recognition and may contain misheard words. If a word "
    "changes the meaning or makes no sense, ask before acting. Confirm before anything that "
    "edits, deletes or can't be undone, and before doing anything that contradicts the "
    "user's CLAUDE.md or settings.json."
)

# Added to it when Claude Code runs without permission questions: then nothing else would stop a
# misheard word
NO_QUESTIONS_RULE = (
    " Permission questions are turned off in this session, so nothing else stops a misheard word: "
    "before you change, delete or send anything, say what you will do and wait for a yes."
)

# what Claude runs for each command, and the setting that holds its phrases
COMMANDS = (("background", "--background", "background_words"),
            ("foreground", "--foreground", "foreground_words"),
            ("show my mouse", "--mouse", "mouse_words"),
            ("help", "--help", "help_words"),
            ("go idle", "--idle", "idle_words"),
            ("repeat", "--repeat", "repeat_words"),
            ("goodbye", "--exit", "exit_words"),
            ("restart", "--restart", "restart_words"),
            ("open the logs", "--logs", None),
            ("compact the session", "--compact", "claude_compact_phrase"))


def command_list():
    settings = settings_file.load()
    script = os.path.join(common.ROOT, "hiraya.py").replace("\\", "/")
    rows = []
    for name, option, key in COMMANDS:
        phrases = settings.get(key, common.PHRASES.get(key)) if key else []
        if key == "claude_compact_phrase":     # one phrase; blank means the command is off
            if not phrases:
                continue
            phrases = [phrases]
        said = f" (said as: {', '.join(map(str, phrases))})" if phrases else ""
        if option == "--compact":
            option += ' "topic to focus on, if they gave one"'
        rows.append(f"{name}{said} = {option}")
    for c in (c for c in common.own_commands() if c["fits"]):
        said = f" (said as: {', '.join(c['phrases'])})" if c["phrases"] else ""
        rows.append(f"{c['name']}{said} = --{c['word']}")
    return (f"Your spoken commands, run with `python {script} <option>`: "
            + "; ".join(rows) + ". Your own matching can miss one. If a spoken message is probably "
            "a garbled or reworded command, ask \"Do you mean <command>?\" and run it on yes; "
            "otherwise treat it as an ordinary message.")


def starts_her(prompt):
    """True for /hiraya alone or with a question (not --exit and the like)."""
    found = re.search(r"<command-name>/?hiraya</command-name>", prompt)
    if found:
        args = re.search(r"<command-args>(.*?)</command-args>", prompt, re.S)
        args = args[1] if args else ""
    else:
        found = re.match(r"\s*/hiraya(?:\s+(.*))?$", prompt, re.S)
        if not found:
            return False
        args = found[1] or ""
    return not args.strip().startswith("--")


def due_reminder(session, start):
    """The persona and command list if Claude should get them now, else ""."""
    settings = settings_file.load()
    try:
        every = int(settings.get("intent_refresh", 30))
    except (TypeError, ValueError):
        every = 30
    text = common.persona()
    if settings.get("intent_backup", True) is not False:
        text += "\n" + command_list()
    try:
        with open(common.INTENT_FILE, encoding="utf-8") as f:
            last = json.load(f)
        since = int(last["since"]) + 1
        same = last["session"] == session and last["text"] == text
    except (OSError, ValueError, KeyError, TypeError):
        since, same = 0, False
    give = start or not same or (every > 0 and since >= every)
    with open(common.INTENT_FILE, "w", encoding="utf-8") as f:
        json.dump({"session": session, "since": 0 if give else since, "text": text}, f)
    return text if give else ""


def main():
    sys.stdout.reconfigure(encoding="utf-8")     # Python before 3.15 would not use it by itself
    data = common.read_input()
    if data.get("hook_event_name") == "PreCompact":
        common.take(common.INTENT_FILE)      # give the list again with the next spoken message
        common.touch(common.COMPACTING_FILE)     # also for a /compact you typed
        return
    if data.get("hook_event_name") == "SessionStart":
        if data.get("source") == "compact":      # it is done
            common.take(common.COMPACTING_FILE)
        return                                   # print nothing: it would join Claude's context
    prompt = data.get("prompt", "")
    common.debug("UserPromptSubmit", data, prompt)
    common.take(common.CLOSING_FILE)         # left over from an interrupted reply
    common.take(common.REPLYING_FILE)
    common.take(common.REPEAT_FILE)
    if common.is_spoken(prompt):
        common.touch(common.REPLYING_FILE)
        check = (common.has_marker(prompt)      # a typed /hiraya question was not misheard
                 and settings_file.load().get("mishear_check", True) is not False)
        # Claude Code tells the hook its permission mode; this one skips every question
        mishear = MISHEAR_RULE
        if data.get("permission_mode") == "bypassPermissions":
            mishear += NO_QUESTIONS_RULE
        rule, count = RULE, common.spoken_paragraphs()
        if count == 0:
            rule = ALL_RULE
        elif count > 1:
            rule = rule.replace("Start with ONE paragraph", f"Start with up to {count} short paragraphs")
        if not settings_file.load()["persona"]:
            rule = rule.replace(", {name}", "")     # do not address a persona that is off
        print(settings_file.fill(rule, common.name()) + (mishear if check else ""))   # stdout is added to Claude's context
    start = starts_her(prompt)
    if start or common.is_spoken(prompt):
        # only the path, for the Model menu. Not for a typed message: that may be another Claude Code
        with open(common.TRANSCRIPT_FILE, "w", encoding="utf-8") as f:
            f.write(data.get("transcript_path", ""))
        text = due_reminder(data.get("session_id", ""), start)
        if text:
            print(text)


try:
    main()
except Exception as e:       # a hook must never break the session
    common.debug("prompt_hook error", {}, repr(e))
