"""Give an animation to someone else, or take one in: the Export and Import buttons in the avatar pose
editor (timeline.py). One JSON file holds all of it:

    {"hiraya": "animation", "version": 1, "name": ..., "phrases": what you say to play it,
     "say": the line said during it, "say_at": seconds, "frames": [{"time", "pose"}, ...],
     "poses": {name: the pose, ...}}

There is no code in that file, only data. The command that plays the animation is made new on the
computer that imports it, from the template in animations.py. The file comes from someone else, so read()
checks all of it before anything is saved, and nothing that is already there is replaced."""
import json
import os

import animations
import poses

VERSION = 1
MOST_BYTES = 5_000_000              # no real animation comes near these limits
MOST_FRAMES = 2000
LONGEST = 3600.0                    # seconds
HIGHEST = 100_000                   # no angle or place comes near this
LONGEST_LINE = 500                  # letters
PHRASES, WORDS, LETTERS = 10, 8, 60         # how many phrases, and how long each may be


# --- export ---

def pack(name):
    """The saved animation and the poses it uses, as one dict."""
    frames = animations.load(name)
    if not frames:
        raise ValueError("the animation has no poses yet")
    say, say_at = animations.load_line(name)
    used = {}
    for frame in frames:
        try:
            used.setdefault(frame["pose"], poses.load(frame["pose"]))
        except OSError as e:
            raise ValueError(f"the pose {frame['pose']} is missing") from e
    return {"hiraya": "animation", "version": VERSION, "name": name, "phrases": animations.load_phrases(name),
            "say": say, "say_at": say_at, "frames": frames, "poses": used}


def export(name, target):
    """Write the animation to the file target."""
    # not among the animations or poses themselves, where it would replace one
    folder = os.path.realpath(os.path.dirname(target))
    if folder in (os.path.realpath(animations.FOLDER), os.path.realpath(poses.FOLDER)):
        raise ValueError("Choose a folder other than animate and poses: those are for the files in use.")
    poses.write_json(target, pack(name))


# --- import ---

def numbers(value):
    """Every number in the data, however deep."""
    if isinstance(value, (int, float)):
        yield value
    elif isinstance(value, (dict, list)):
        for inner in value.values() if isinstance(value, dict) else value:
            yield from numbers(inner)


def good_phrases(text):
    """The phrases that can be used. They are also given to Claude, in the list of commands, so only short
    ones of plain words are taken: a phrase must not be able to hold instructions."""
    good = []
    for phrase in animations.tidy(str(text or "")).split(", "):
        plain = all(c.isalnum() or c in " '?-" for c in phrase)
        if phrase and plain and len(phrase) <= LETTERS and len(phrase.split()) <= WORDS:
            good.append(phrase)
    return ", ".join(good[:PHRASES])


def read(source):
    """The animation in the file source, checked. Raises ValueError with what is wrong. Saves nothing."""
    # Step 1: is it a file of this kind at all?
    if os.path.getsize(source) > MOST_BYTES:
        raise ValueError("the file is too big to be an animation")
    try:
        with open(source, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (ValueError, RecursionError) as e:
        raise ValueError("it is not a JSON file") from e
    if not isinstance(data, dict) or data.get("hiraya") != "animation":
        raise ValueError("it is not an animation exported from the avatar pose editor")
    if data.get("version") != VERSION:
        raise ValueError("it was made with another version of Hiraya")

    # Step 2: the name must be one that a file and a command can have
    name = str(data.get("name", ""))
    poses.path(name)
    animations.command_word(name)

    # Step 3: the frames, and the pose of each
    frames, given = data.get("frames"), data.get("poses")
    if not isinstance(frames, list) or not isinstance(given, dict) or not 0 < len(frames) <= MOST_FRAMES:
        raise ValueError("it has no poses, or too many")
    used = {}
    try:
        frames = animations.clean(frames)
        for frame in frames:
            pose = frame["pose"]
            poses.path(pose)
            if pose not in given:
                raise ValueError(f"the pose {pose} is missing in it")
            used[pose] = poses.clean(given[pose])
    except OverflowError as e:
        raise ValueError("it has a number that is too big") from e
    if frames[-1]["time"] > LONGEST:
        raise ValueError("it is longer than an hour")
    if not all(abs(n) <= HIGHEST for n in numbers(used)):      # also false for "not a number"
        raise ValueError("it has a number that cannot be used")

    # Step 4: the line and the phrases. Only what is known is taken along; the rest of the file is not used
    say = " ".join(str(data.get("say") or "").split())[:LONGEST_LINE]
    say = "".join(c for c in say if c.isprintable())
    try:
        say_at = round(min(LONGEST, max(0.0, float(data.get("say_at") or 0))), 2)
    except (TypeError, ValueError, OverflowError) as e:
        raise ValueError("it has no usable time for the line") from e
    return {"name": name, "phrases": good_phrases(data.get("phrases")), "say": say, "say_at": say_at,
            "frames": frames, "poses": used}


def taken(name):
    """True when there is an animation or a command of this name. Raises ValueError for a bad name."""
    return os.path.exists(animations.path(name)) or animations.command_state(name) != "none"


def free(name, used):
    """name, or else the first of "name 2", "name 3", ... for which used(name) is not true."""
    number, tried = 1, name
    while used(tried):
        number += 1
        tried = f"{name[:50].rstrip()} {number}"
    return tried


def add(data, name):
    """Save what read() gave as the animation name, with its poses and its command. Nothing is replaced: a
    pose that is there already is used when it is the same, else the new one gets another name."""
    if taken(name):
        raise ValueError(f"There is already an animation or command called {name}.")

    # Step 1: a name for each pose
    names, new = {}, {}

    def busy(tried, pose):
        """True when this name belongs to a different pose."""
        if tried.lower() in new:
            return new[tried.lower()][1] != pose
        if not os.path.exists(poses.path(tried)):
            return False
        try:
            return poses.load(tried) != pose
        except (OSError, ValueError):
            return True                              # it cannot be read: leave it alone

    for old, pose in data["poses"].items():
        names[old] = free(old, lambda tried: busy(tried, pose))
        new[names[old].lower()] = names[old], pose

    # Step 2: save the poses that are not there yet, then the animation
    for pose_name, pose in new.values():
        if not os.path.exists(poses.path(pose_name)):
            poses.save(pose_name, pose)
    frames = [{**frame, "pose": names[frame["pose"]]} for frame in data["frames"]]
    animations.save(name, frames, data["say"], data["say_at"])

    # Step 3: the command, from our own template; only the phrases come from the file
    animations.save_command(name)
    if data["phrases"]:
        animations.save_phrases(name, data["phrases"])
