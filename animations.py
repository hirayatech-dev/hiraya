"""Saved animations of the avatar with movable parts: one JSON file each in the animate folder.

{"frames": [{"time": seconds, "pose": name of a pose in the poses folder}, ...],
 "say": what she says, or "", "say_at": when, in seconds}

The poses stay in their own files, so changing a pose changes every animation that uses it. An
Animation works out the pose at any moment in between: she moves through the poses without stopping
at each one, and holds still between two of the same. Pictures (hands, eyes, mouth) and what is in
front change at the time of the pose. Arms, legs and head take the shortest way to the next pose;
only the whole body (hips_front) turns by the number of degrees you typed, so 360 is a full turn."""
import bisect
import json
import os
import sys
import time

import poses
import user_commands

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "animate")
BODY = "hips_front"
LEAD = 0.4                          # seconds from standing to the first pose, and back at the end
SAME_TIME = 0.005                   # frames closer than this are at the same time

COMMAND = '''# name: {name}
# description: I play the animation {name}
# phrases: {phrase}
# avatars: avatar
# Made by the avatar pose editor. You may change the lines above, such as the phrases you say for it.
import common


def start(me):
    me.play("{name}")


def step(me, dt):
    return me.playing(dt)


if __name__ == "__main__":
    print(common.animate())
'''


def path(name):
    return os.path.join(FOLDER, os.path.basename(poses.path(name)))


def names():
    return poses.names(FOLDER)


def clean(frames):
    """The frames in order of time. Raises ValueError for something that is not a frame."""
    try:
        done = sorted(({"time": round(max(0.0, float(f["time"])), 2), "pose": str(f["pose"])} for f in frames),
                      key=lambda f: f["time"])
    except (TypeError, KeyError, AttributeError) as e:
        raise ValueError(f"not an animation ({e})") from e
    for before, after in zip(done, done[1:]):
        if after["time"] - before["time"] < SAME_TIME:
            raise ValueError(f"two poses at {after['time']:g} seconds")
    return done


def data_of(name):
    with open(path(name), encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("not an animation")
    return data


def load(name):
    return clean(data_of(name).get("frames", []))


def load_line(name):
    """(what she says during the animation, or "", and at how many seconds)"""
    data = data_of(name)
    try:
        return " ".join(str(data.get("say") or "").split()), round(max(0.0, float(data.get("say_at") or 0)), 2)
    except (TypeError, ValueError) as e:
        raise ValueError(f"not a time to say it ({e})") from e


def save(name, frames, say="", say_at=0.0):
    poses.write_json(path(name), {"frames": clean(frames), "say": say, "say_at": say_at})


def users(pose):
    """The names of the saved animations that use this pose."""
    found = []
    for name in names():
        try:
            if any(f["pose"].lower() == pose.lower() for f in load(name)):
                found.append(name)
        except (OSError, ValueError):
            pass                                    # a broken file uses nothing
    return found


def renamed(frames, old, new):
    """A copy of the frames in which the pose named `old` is now named `new`. The rest stays the same."""
    return [{**f, "pose": new} if f["pose"].lower() == old.lower() else f for f in frames]


def rename_pose(old, new):
    """Give a pose another name, also in every animation that uses it. Raises ValueError when the
    name cannot be used."""
    source, target = poses.path(old), poses.path(new)
    if old.lower() != new.lower() and os.path.exists(target):
        raise ValueError(f"There is already a pose called {new}.")
    used = users(old)
    os.rename(source, target)
    for name in used:
        data = data_of(name)
        data["frames"] = renamed(data["frames"], old, new)
        poses.write_json(path(name), data)


def inserted(frames, new, time, gap=0.5):
    """frames with a copy of the frames `new` put in at time; what comes later moves on."""
    if not new:
        return clean(frames)
    new = clean(new)
    begin, length = new[0]["time"], new[-1]["time"] - new[0]["time"]
    return clean([{**f, "time": f["time"] + (length + gap if f["time"] > time - SAME_TIME else 0)} for f in frames]
                 + [{**f, "time": f["time"] - begin + time} for f in new])


# --- the command that plays it ---

def command_word(name):
    """What to type after /hiraya-- for this animation. Raises ValueError when that cannot be."""
    word = "-".join(name.lower().split())
    if not user_commands.WORD.fullmatch(word):
        raise ValueError(f"{word} cannot be the name of a command.")
    if word in user_commands.BUILT_IN:
        raise ValueError(f"Hiraya already has a built-in command called {word}.")
    return word


def plays(path, name):
    """0: this command does not play the animation; 1: it does; 2: and the editor made it."""
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError:
        return 0
    return (f'me.play("{name}")' in text) and 1 + ("# Made by the avatar pose editor" in text)


def command_path(name):
    """The command that plays this animation, also when you gave its file another name (wave.py for
    waving); else where that command would be."""
    usual = os.path.join(user_commands.FOLDER, command_word(name) + ".py")
    if not plays(usual, name) and os.path.isdir(user_commands.FOLDER):
        for file in sorted(os.listdir(user_commands.FOLDER)):
            other = os.path.join(user_commands.FOLDER, file)
            if file.endswith(".py") and plays(other, name) == 2:
                return other
    return usual


def command_state(name):
    """"none": there is no such command yet; "ours": it plays this animation; "other": it is a
    command that does something else."""
    path = command_path(name)
    if plays(path, name):
        return "ours"
    return "other" if os.path.exists(path) else "none"


def save_command(name):
    os.makedirs(user_commands.FOLDER, exist_ok=True)
    phrase = " ".join(name.lower().replace("-", " ").replace("_", " ").split())
    with open(command_path(name), "w", encoding="utf-8", newline="\n") as f:
        f.write(COMMAND.format(name=name, phrase=phrase))


def load_command(name):
    """The name of the command that plays this animation, which is its file name without .py;
    "" if there is none."""
    try:
        if command_state(name) == "ours":
            return os.path.splitext(os.path.basename(command_path(name)))[0]
    except (OSError, ValueError):
        pass
    return ""


def rename_command(name, new):
    """Give the command that plays this animation another name: its file is renamed, and what is
    in it stays. Spaces become dashes. Raises ValueError when the name cannot be used."""
    source = command_path(name)
    target = os.path.join(user_commands.FOLDER, command_word(new) + ".py")

    if os.path.normcase(source) == os.path.normcase(target):
        return
    if os.path.exists(target):
        raise ValueError(f"There is already a command called {command_word(new)}.")
    os.rename(source, target)

    # lists and the menu show the "name" line, so it follows the file name
    set_header(target, "name", command_word(new).replace("-", " "))


def tidy(phrases):
    """What was typed as phrases, in the form the command file has them."""
    return ", ".join(p for p in (" ".join(p.split()) for p in phrases.split(",")) if p)


def load_phrases(name):
    """What you say for the command that plays this animation, with commas between; "" if none."""
    try:
        if command_state(name) == "ours":
            return tidy(user_commands.header(command_path(name)).get("phrases", ""))
    except (OSError, ValueError):
        pass
    return ""


def save_phrases(name, phrases):
    """Change only the phrases line at the top of the command that plays this animation."""
    set_header(command_path(name), "phrases", tidy(phrases))


def set_header(path, key, value):
    """Change only the "# key: value" line at the top of a command file; add it when it is missing."""
    with open(path, encoding="utf-8-sig") as f:
        lines = f.read().split("\n")
    top = next((i for i, line in enumerate(lines) if not line.startswith("#")), len(lines))
    at = next((i for i in range(top) if lines[i][1:].partition(":")[0].strip().lower() == key), None)
    new = f"# {key}: {value}".rstrip()
    if at is None:
        lines.insert(0, new)
    else:
        lines[at] = new
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    os.replace(path + ".tmp", path)                 # never left half written


# --- the line she says ---

def voice_tools():
    hooks = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks")
    if hooks not in sys.path:
        sys.path.append(hooks)
    import common
    return common


def speak_line(text, seconds):
    """Say text that many seconds from now. She does not interrupt herself: nothing is said while
    she speaks or a reply is coming. Gives what hush() needs."""
    common = voice_tools()
    if not text or common.speaking_pid() or os.path.exists(common.REPLYING_FILE):
        return None
    return common.say(text, at=time.time() + seconds)


def hush(said):
    """The animation was stopped: stop its line too, unless she is saying something else by now."""
    common = voice_tools()
    if said and common.speaking_pid() == said:
        common.stop_speaking()


# --- the movement ---

def shortest(before, angle):
    """angle as the number nearest to before that points the same way."""
    return before + (angle - before + 180) % 360 - 180


def curve(times, values):
    """A function of time through these values that never goes past them (a monotone cubic)."""
    gaps = [b - a for a, b in zip(times, times[1:])]
    slopes = [(b - a) / gap for a, b, gap in zip(values, values[1:], gaps)]
    speeds = [0.0] * len(times)                     # still at the start and at the end
    for i in range(1, len(times) - 1):
        before, after = slopes[i - 1], slopes[i]
        if before * after > 0:                      # the same way on: pass through without stopping
            w1, w2 = 2 * gaps[i] + gaps[i - 1], gaps[i] + 2 * gaps[i - 1]
            speeds[i] = (w1 + w2) / (w1 / before + w2 / after)

    def at(time):
        if time <= times[0]:
            return values[0]
        if time >= times[-1]:
            return values[-1]
        i = bisect.bisect_right(times, time) - 1
        gap = gaps[i]
        t = (time - times[i]) / gap
        return ((1 + 2 * t) * (1 - t) ** 2 * values[i] + t * (1 - t) ** 2 * gap * speeds[i]
                + t * t * (3 - 2 * t) * values[i + 1] + t * t * (t - 1) * gap * speeds[i + 1])

    return at


class Animation:
    """steps: [(seconds, pose), ...] in order of time, with the poses themselves, not their names."""

    def __init__(self, steps):
        if not steps:
            raise ValueError("the animation has no poses yet")
        self.times, self.poses = [t for t, _ in steps], [p for _, p in steps]
        self.length = self.times[-1]
        self.angles, self.moves = {}, {}
        for part in {name for p in self.poses for name in p["angles"]}:
            values = [p["angles"].get(part, 0.0) for p in self.poses]
            if part != BODY:
                for i in range(1, len(values)):
                    values[i] = shortest(values[i - 1], values[i])
            self.angles[part] = curve(self.times, values)
        for part in {name for p in self.poses for name in p["moves"]}:
            self.moves[part] = [curve(self.times, [p["moves"].get(part, (0.0, 0.0))[i] for p in self.poses])
                                for i in (0, 1)]
        self.body = [curve(self.times, [p["body"][i] for p in self.poses]) for i in (0, 1)]

    def at(self, time):
        """The pose at this moment."""
        now = self.poses[max(0, bisect.bisect_right(self.times, time + 1e-6) - 1)]
        return {**now, "angles": {part: go(time) for part, go in self.angles.items()},
                "moves": {part: [go(time) for go in both] for part, both in self.moves.items()},
                "body": [go(time) for go in self.body]}


def read(name):
    """The saved animation as steps for an Animation. Raises ValueError when a pose is missing."""
    steps = []
    for frame in load(name):
        try:
            steps.append((frame["time"], poses.load(frame["pose"])))
        except OSError as e:
            raise ValueError(f"the pose {frame['pose']} is missing") from e
    return steps


def from_rest(steps, rest):
    """The same steps, starting and ending in the pose she stands in."""
    if not steps:
        return steps
    wait = max(0.0, LEAD - steps[0][0])
    turns = 360.0 * round(steps[-1][1]["angles"].get(BODY, 0.0) / 360)      # no turning back at the end
    end = {**rest, "angles": {**rest["angles"], BODY: rest["angles"].get(BODY, 0.0) + turns}}
    return [(0.0, rest)] + [(t + wait, p) for t, p in steps] + [(steps[-1][0] + wait + LEAD, end)]
