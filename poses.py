"""Saved poses of the avatar with movable parts: one JSON file each in the poses folder.

{"angles": {part: degrees clockwise}, "moves": {part: [x, y]}, "body": [x, y],
 "looks": [look names of rig.json], "front": [arm parts], "top": "l" or "r",
 "leg": "l" or "r"}

angles turn a part about its joint, and what hangs on it follows; hips_front turns all of her.
moves are for the irises and eyebrows, in hundredths of her height. body moves all of her, in her
own heights (right and down are more). front: the arm parts drawn over her body; the others are
behind it. top: whose arm is over the other; leg: the same for the legs. Left and right are hers. Her hair is not saved: it falls by itself."""
import json
import os
import re

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "poses")
IN_FRONT = ["forearm_l_front", "forearm_r_front", "hand_l_down", "hand_r_down"]     # at first
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,59}")


def blank():
    return {"angles": {}, "moves": {}, "body": [0.0, 0.0], "looks": [], "front": list(IN_FRONT),
            "top": "r", "leg": "r"}


def path(name):
    if not NAME.fullmatch(name) or name != name.strip():
        raise ValueError("Use letters, digits, spaces, - and _ only, and start with a letter or digit.")
    return os.path.join(FOLDER, name + ".json")


def by_number(name):
    """To sort names so that "heart 2" comes before "heart 10"."""
    return [int(part) if i % 2 else part for i, part in enumerate(re.split(r"(\d+)", name.lower()))]


def names(folder=None):
    try:
        return sorted((f[:-5] for f in os.listdir(folder or FOLDER) if f.lower().endswith(".json")), key=by_number)
    except OSError:
        return []


def clean(data):
    """data as a pose with every entry there and of the right kind. Raises ValueError if it is not
    a pose; the file may have been edited by hand."""
    try:
        front = data.get("front")
        if front is None:                       # an early file: "behind" named whole arms
            front = [p for p in IN_FRONT if p.split("_")[1] not in data.get("behind", [])]
        pair = lambda v: [float(v[0]), float(v[1])]
        return {"angles": {str(k): float(v) for k, v in data.get("angles", {}).items() if float(v)},
                "moves": {str(k): pair(v) for k, v in data.get("moves", {}).items() if any(pair(v))},
                "body": pair(data.get("body", (0, 0))),
                "looks": sorted(str(v) for v in data.get("looks", [])),
                "front": sorted({str(v) for v in front}),
                "top": "l" if data.get("top") == "l" else "r",
                "leg": "l" if data.get("leg") == "l" else "r"}
    except (AttributeError, TypeError, IndexError, KeyError) as e:
        raise ValueError(f"not a pose ({e})") from e


def load(name):
    with open(path(name), encoding="utf-8-sig") as f:
        return clean(json.load(f))


def save(name, pose):
    write_json(path(name), clean(pose))


def write_json(target, data):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(target + ".tmp", target)             # never left half written
