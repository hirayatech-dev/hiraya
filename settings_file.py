"""Reads settings.json, for every part of Hiraya. Standard library only, and it imports nothing of
the project. A setting that is not there gets its default where it is used; the few defaults that
hold her name are here (NAMED)."""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "settings.json")

# "{name}" in any setting stands for the "name" setting. These defaults use it.
DEFAULT_NAME = "Hiraya"
NAMED = {"prompt": "{name}.",
         "wake_phrases": ["hey {name}", "hi {name}", "{name}"],
         "exit_words": ["goodbye {name}"],
         "persona": ("{name} is you. Speak about {name} in the first person (I, me). "
                     "If asked, say you are Claude speaking as {name}."),
         "claude_compact_keep": "{persona}",
         "marker": "[{name} heard]",
         "log_name": "{name}"}


def fill(value, name):
    """The setting with "{name}" replaced, also inside a list."""
    if isinstance(value, str):
        return value.replace("{name}", name)
    if isinstance(value, list):
        return [fill(v, name) for v in value]
    return value


def problem():
    """What is wrong with settings.json, as a sentence for the user, or "". No file is fine."""
    try:
        with open(PATH, encoding="utf-8-sig") as f:
            good = isinstance(json.load(f), dict)
        return "" if good else "settings.json must start with { and end with }."
    except FileNotFoundError:
        return ""
    except json.JSONDecodeError as e:
        return f"settings.json has a mistake near line {e.lineno}: {e.msg}."
    except (OSError, ValueError) as e:
        return f"settings.json cannot be read: {e}"


def load():
    """Read settings.json next to this file; missing file or bad JSON means defaults.
    The result always holds "name" and the NAMED settings, with the name filled in."""
    try:
        with open(PATH, encoding="utf-8-sig") as f:      # -sig: an editor may put a BOM first
            settings = json.load(f)
    except (OSError, ValueError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    name = str(settings.get("name") or "").replace("{", "").replace("}", "")
    name = " ".join(name.split()) or DEFAULT_NAME
    result = {key: fill(value, name) for key, value in {**NAMED, **settings}.items()}
    result["name"] = name
    result["persona"] = " ".join(str(result["persona"] or "").split())     # blank: no persona
    keep = str(result["claude_compact_keep"] or "")
    result["claude_compact_keep"] = keep.replace("{persona}", result["persona"]).strip()
    return result
