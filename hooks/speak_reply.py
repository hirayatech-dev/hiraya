"""Stop hook: when Claude finishes a reply to a voice message (starts with the marker)
or to a /hiraya question,
read the first paragraph aloud (setting spoken_paragraphs for more). Tables, code and diagrams: say an illustration is on screen."""
import json
import re

import common



def text_of(content):
    """Plain text of a message whose content is a string or a list of blocks."""
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content if b.get("type") == "text")


def last_exchange(path):
    """(last real user message, text of the assistant's answer to it)."""
    user, answer = "", []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            msg = e.get("message") or {}
            # Claude Code adds its own user entries (a skill's instructions, command notes).
            # They are flagged isMeta and must not replace what the user really said.
            if e.get("isMeta") or e.get("isCompactSummary"):
                continue
            if e.get("type") == "user":
                t = text_of(msg.get("content", ""))
                if t.strip():                      # tool results have no text block
                    user, answer = t, []
            elif e.get("type") == "assistant":
                answer.append(text_of(msg.get("content", [])))
    return user, "\n".join(answer).strip()


def has_illustration(text):
    return "```" in text or re.search(r"^\s*\|.*\|\s*$", text, re.M) is not None


def has_more(text):
    """True when the reply goes on after what she reads (more text, a list, notes)."""
    return bool(common.split_reply(text)[1])


try:
    data = common.read_input()
    common.debug("Stop", data)
    common.unblock()         # a finished reply means no permission question is waiting
    closing = common.take(common.CLOSING_FILE)
    # prompt_hook.py leaves this for a spoken message. It also tells of one that came while Claude was
    # still busy with something typed: the transcript does not show that as the last user message.
    expected = common.take(common.REPLYING_FILE)
    repeat = common.take(common.REPEAT_FILE)
    user, answer = last_exchange(data.get("transcript_path", ""))
    # The transcript may not hold the final reply yet; the hook input carries it directly.
    answer = (data.get("last_assistant_message") or answer or "").strip()
    spoken = expected or common.is_spoken(user)
    if not (spoken and answer):
        common.debug("skipped", {}, "spoken=%s answer=%d user=%r" % (spoken, len(answer), user[:60]))
    if spoken and answer:
        said = common.speech(common.split_reply(answer)[0])
        if has_illustration(answer):
            said += " " + common.line("illustration_line")
        elif has_more(answer):
            said += " " + common.line("more_line")
        if repeat:             # asked to repeat: the last reply again, not this one
            said = common.last_reply()
        else:
            with open(common.LAST_FILE, "w", encoding="utf-8") as f:
                f.write(said)
            with open(common.REST_FILE, "w", encoding="utf-8") as f:
                f.write(common.rest_of(answer))      # for "continue"
        if closing:            # sent idle during this reply: say so last, not over it
            said += " " + common.line("idling_line")
        if common.take(common.RESTARTED_FILE):   # first, so the restart is not missed
            said = common.line("restart_line") + " " + said
        common.say(said)
        common.debug("spoke", {}, said)
except Exception as e:       # a hook must never break the session
    common.debug("speak_reply error", {}, repr(e))
