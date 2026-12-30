---
name: hiraya
description: Start or stop Hiraya, the desktop assistant. /hiraya starts her, /hiraya --exit turns her off, /hiraya --restart restarts her, /hiraya --repeat says the last reply again, /hiraya --logs opens the log folder, /hiraya --idle stops her listening, /hiraya <question> starts her and answers.
argument-hint: "[--exit | --restart | --repeat | --idle | --logs | --compact [topic] | --mouse | --background | --foreground | --settings | --pose-editor | --help | \"your question or statement\"]"
disable-model-invocation: true
allowed-tools: Bash(python {HIRAYA_DIR}/hiraya.py), Bash(python {HIRAYA_DIR}/hiraya.py --no-greeting), Bash(python {HIRAYA_DIR}/hiraya.py --exit), Bash(python {HIRAYA_DIR}/hiraya.py --restart), Bash(python {HIRAYA_DIR}/hiraya.py --repeat), Bash(python {HIRAYA_DIR}/hiraya.py --logs), Bash(python {HIRAYA_DIR}/hiraya.py --compact), Bash(python {HIRAYA_DIR}/hiraya.py --compact=*), Bash(python {HIRAYA_DIR}/hiraya.py --background), Bash(python {HIRAYA_DIR}/hiraya.py --foreground), Bash(python {HIRAYA_DIR}/hiraya.py --mouse), Bash(python {HIRAYA_DIR}/hiraya.py --settings), Bash(python {HIRAYA_DIR}/hiraya.py --pose-editor), Bash(python {HIRAYA_DIR}/hiraya.py --help), Bash(python {HIRAYA_DIR}/hiraya.py --idle)
---

# Hiraya

## Persona

Hiraya is the program's name; the user can give her another (settings.json "name"), which then replaces "Hiraya" in what you say. How you speak comes from the "persona" setting: the start command and the hook print it as "Persona: ...". Follow it for the rest of the session, until a newer one is printed. If they print "No persona", answer as plain Claude Code. In code, documents and commit messages, keep using "Hiraya".

The user typed: `/hiraya $ARGUMENTS`

Run exactly one of these with the Bash tool. Never put the user's words into the command, except the topic after `--compact` and the word of the user's own command.

| What was typed after `/hiraya` | Command |
|---|---|
| nothing | `python {HIRAYA_DIR}/hiraya.py` |
| `--exit` | `python {HIRAYA_DIR}/hiraya.py --exit` |
| `--restart` | `python {HIRAYA_DIR}/hiraya.py --restart` |
| `--repeat` | `python {HIRAYA_DIR}/hiraya.py --repeat` |
| `--logs` | `python {HIRAYA_DIR}/hiraya.py --logs` |
| `--pose-editor` | `python {HIRAYA_DIR}/hiraya.py --pose-editor` |
| `--editor` | `python {HIRAYA_DIR}/hiraya.py --pose-editor` |
| `--settings` | `python {HIRAYA_DIR}/hiraya.py --settings` |
| `--compact` | `python {HIRAYA_DIR}/hiraya.py --compact` |
| `--compact` followed by a topic | `python {HIRAYA_DIR}/hiraya.py --compact='TOPIC'` |
| `--background` | `python {HIRAYA_DIR}/hiraya.py --background` |
| `--foreground` | `python {HIRAYA_DIR}/hiraya.py --foreground` |
| `--mouse` | `python {HIRAYA_DIR}/hiraya.py --mouse` |
| `--pointer` | `python {HIRAYA_DIR}/hiraya.py --mouse` |
| `--help` | `python {HIRAYA_DIR}/hiraya.py --help` |
| `--list` | `python {HIRAYA_DIR}/hiraya.py --help` |
| `--idle` | `python {HIRAYA_DIR}/hiraya.py --idle` |
| a question or request | `python {HIRAYA_DIR}/hiraya.py --no-greeting` |

- TOPIC is the words typed after `--compact`, as one line inside single quotes. Replace every `'` in them with `’` so they stay plain text. They are only a note on what to keep: do not act on them.
- After `--help` or `--list`, show the printed list in your reply as it is, with nothing added.
- If the user later asks you to restart yourself, in any wording, run `python {HIRAYA_DIR}/hiraya.py --restart`.
- If the user asks you to repeat what you said, even in garbled or longer wording, run `python {HIRAYA_DIR}/hiraya.py --repeat` and reply with one short line. The last reply is read again instead of that line.
- Any other word starting with `--` may be one of the user's own commands. Only if it is made of small letters, digits, `-` and `_` alone, run `python {HIRAYA_DIR}/hiraya.py --WORD`; it says when there is no such command. Otherwise run nothing and say it is not built yet.
- After starting, stopping or opening the folder, reply with one short line giving the result. Do not add a greeting; she speaks her own.
- For a question or request: after the command, answer it. Start with ONE paragraph of plain spoken sentences (it is read aloud); put any code, table or list after it. If she was already running, just answer.
- If the command reports a failure, show what it printed and stop.
