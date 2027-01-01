"""The avatar on the screen: the orb (a small circle that glows with the voice), a picture, or the figure
with movable parts. Drag it to move it, right-click it for its menu (menu.py). hiraya.py starts it as a
program of its own, and it closes by itself when the listener stops.

What it does not do: listen, speak or type. It learns what is going on from small files in the hooks
folder (their names are in hooks/common.py), looks at them many times a second and draws. The voice writes
its loudness there too, and the glow or the mouth follows that.

The settings "avatar", "orb_color", "orb_size", "orb_position" and "avatar_height" are explained in the
README. The folder "avatar" holds the figure with movable parts. It has no glow: its hair swings when
moved, it blinks, and its mouth follows the voice. It can also play animations by itself.

The other files: windows_orb.py is the window, picture.py and rig.py make the pictures, sway.py the hair,
face.py the eyes and mouth, play.py and animations.py the movements, present.py the hand at the pointer.

main() is long, because its parts share what is going on. It has six parts:
1. settings and pictures       4. animations that play by themselves
2. the window                  5. the mouse, and tick(), the clock that runs all of it
3. the figure                  6. start"""
import math
import os
import random
import sys
import threading
import time
import tkinter
import types

import animations
import face
import menu
import picture
import play
import poses
import present
import rig
import running
import settings_file
import sway
import voice
import windows
import windows_orb

sys.path.insert(0, os.path.join(settings_file.ROOT, "hooks"))
import common  # noqa: E402

FULL = "avatar"                             # the folder in avatars with movable parts
COMMANDS = os.path.join(settings_file.ROOT, "commands")
# for me.next_colour(): red, orange, yellow, green, blue, purple
COLOURS = ((255, 80, 80), (255, 170, 40), (240, 230, 60), (80, 220, 100), (90, 180, 255), (200, 110, 255))
PULSE = (0.5, 0.65, 0.8, 0.9, 1.0)          # in a colour: glow steps from silent to loudest
POSITION = os.path.join(settings_file.ROOT, "hooks", ".orb_pos")
LEVELS = 12                                 # steps from resting to the brightest glow
TICK = 40                                   # milliseconds between frames
FRAME = 15                                  # the same while a command moves the orb or picture
POSE_FRAME = 25                             # and her with movable parts: about 30 a second
GONE = 3000                                 # milliseconds she may be away (a restart) before it closes


def colour(value):
    """(red, green, blue) from "#rrggbb"; anything else gives the default blue."""
    try:
        text = str(value).strip().lstrip("#")
        if len(text) == 6:
            return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        pass
    return (90, 180, 255)


def frame(size, rgb, glow):
    """One picture of the orb as premultiplied BGRA bytes, top row first. glow is 0 to 1."""
    centre = (size - 1) / 2
    radius = size * (0.28 + 0.03 * glow)                 # the circle grows a little
    reach = size / 2 - radius                            # room left for the halo

    pixels = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            distance = math.hypot(x - centre, y - centre)
            cover = min(1.0, max(0.0, radius - distance + 0.5))          # smooth edge
            halo = max(0.0, 1.0 - max(0.0, distance - radius) / reach) ** 2 * (0.15 + 0.75 * glow)
            alpha = cover + (1 - cover) * halo
            if alpha <= 0:
                continue
            # lighter towards the upper left, and brighter all over while she speaks
            shine = max(0.0, 1.0 - math.hypot(x - centre + radius * 0.3,
                                              y - centre + radius * 0.3) / radius)
            white = cover / alpha * (0.6 * shine + 0.3 * glow)
            i = (y * size + x) * 4
            for offset, part in zip((2, 1, 0), rgb):
                pixels[i + offset] = round((part + (255 - part) * white) * alpha)
            pixels[i + 3] = round(255 * alpha)
    return bytes(pixels)


MARGINS = None                     # empty space (left, top, right, bottom) round the picture


def margins(size):
    """The empty space between the window edge and what you see: set from the picture when
    there is one (a tall picture leaves room at the sides), else a tenth all round."""
    return MARGINS or (size // 10,) * 4


def inside(x, y, size, screens):
    """True when the picture in a window at x, y is wholly on the screens. The corners are
    enough, and the glow around the picture may hang over an edge."""
    l, t, r, b = margins(size)
    return all(any(left <= px < right and top <= py < bottom
                   for left, top, right, bottom in screens)
               for px in (x + l, x + size - r) for py in (y + t, y + size - b))


def kept_on(x, y, size, screen):
    """The place nearest to x, y where all of the visible avatar is on the screen."""
    l, t, r, b = margins(size) if MARGINS else (0, 0, 0, 0)
    left, top, right, bottom = screen
    return max(left - l, min(x, right - size + r)), max(top - t, min(y, bottom - size + b))


def standing(name):
    """The saved pose that the tall avatar stands in; arms out when there is no such pose."""
    try:
        return {**poses.load(str(name)), "body": [0.0, 0.0]} if name else poses.blank()
    except (OSError, ValueError) as e:
        running.write_log(f"default_pose {name!r} not used: {e}\n")
        return poses.blank()


def overlaps(x, y, size, box):
    """True when the picture in a window at x, y covers part of box (left, top, right, bottom)."""
    l, t, r, b = margins(size)
    return bool(box) and (x + l < box[2] and x + size - r > box[0]
                          and y + t < box[3] and y + size - b > box[1])


def free_spot(x, y, size, screens, box):
    """The nearest place to x, y that is on a screen, clear of box and has room to bounce in,
    or None when box leaves no such place."""
    l, t, r, b = margins(size)
    room = size // 4                         # less than this and she would only jitter
    best = None

    # on each screen, the four areas around the box
    for left, top, right, bottom in screens:
        across = (left - l, right - size + r)                # where the window may be
        down = (top - t, bottom - size + b)
        for xs, ys in (((across[0], min(across[1], box[0] - size + r)), down),       # left of it
                       ((max(across[0], box[2] - l), across[1]), down),              # right
                       (across, (down[0], min(down[1], box[1] - size + b))),         # above
                       (across, (max(down[0], box[3] - t), down[1]))):               # below
            if xs[1] - xs[0] < room or ys[1] - ys[0] < room:
                continue

            # the nearest place in this area; is it nearer than what was found so far?
            place = max(xs[0], min(x, xs[1])), max(ys[0], min(y, ys[1]))
            if best is None or math.dist(place, (x, y)) < math.dist(best, (x, y)):
                best = place
    return best


def move_step(state, size, dx, dy, box):
    """Move state (x, y, screens) by dx, dy pixels, stopping at the screen edges and at box, the
    window you are working in (or None). When box is already over her, she goes straight to the
    nearest free place. Gives (blocked sideways, blocked up or down, no free place at all:
    she belongs behind the windows)."""
    hidden = False

    # the window you work in is over the avatar: go to the nearest free place, at the speed asked for
    if overlaps(state["x"], state["y"], size, box):
        place = free_spot(state["x"], state["y"], size, state["screens"], box)
        if place:
            far = math.dist(place, (state["x"], state["y"]))
            share = min(1.0, math.hypot(dx, dy) * 2 / far) if far else 1.0
            for along, to in (("x", place[0]), ("y", place[1])):
                state[along] = to if share >= 1.0 else state[along] + (to - state[along]) * share
            return False, False, False
        hidden, box = True, None             # behind the windows, moving as usual

    # sideways and up or down one by one, so that it slides along an edge and does not stick to it
    hit = {"x": False, "y": False}
    for along, by in (("x", dx), ("y", dy)):
        if not by:
            continue
        next_ = dict(state)
        next_[along] += by
        if (inside(round(next_["x"]), round(next_["y"]), size, state["screens"])
                and not overlaps(next_["x"], next_["y"], size, box)):
            state[along] = next_[along]
        else:
            hit[along] = True
    return hit["x"], hit["y"], hidden


def avatar(name):
    """The picture avatars\\<name>\\idle.png, or None for the plain orb (also when the picture
    cannot be read; her log says why)."""
    path = os.path.join(settings_file.ROOT, "avatars", os.path.basename(name), "idle.png")
    if name.lower() == "orb" or not os.path.exists(path):
        return None
    try:
        return picture.read_png(path)
    except Exception as e:                  # a broken file must not leave her without the orb
        running.write_log(f"avatar {name!r} not shown: {e}\n")
        return None


def voice_loudness():
    """None while she is silent. While her voice is coming out, its loudness right now (0 to
    1), or -1 when that is not known. voice.py keeps both in one file."""
    try:
        with open(voice.PLAYING) as f:
            words = f.read().split()
        pid = int(words[0])
    except (OSError, ValueError, IndexError):
        return None

    # the voice that wrote the file has ended
    if not windows.alive(pid):
        return None

    # one loudness for every voice.STEP seconds; which one is it now?
    levels = words[2:]
    if not levels:
        return -1
    try:
        at = int((time.time() - float(words[1])) / voice.STEP)
        return float(levels[at]) if 0 <= at < len(levels) else 0.0
    except ValueError:
        return -1


def main():
    # ===== Part 1: settings and pictures =====
    # one avatar at a time; "none" means voice only
    settings = settings_file.load()
    if str(settings.get("avatar", "orb")).lower() == "none" or not running.claim(running.AVATAR):
        return

    try:
        size = max(60, min(600, int(settings.get("orb_size", 320))))
    except (TypeError, ValueError):
        size = 320

    windows_orb.real_pixels()                      # for the place and the size
    front = os.path.join(settings_file.ROOT, "avatars", FULL, "front")
    name = str(settings.get("avatar", "orb")).strip()
    image = avatar(name)
    # the avatar with movable parts stands tall and still: no glow, no growing
    full = bool(image) and name.lower() == FULL
    if full:
        try:
            share = max(0.2, min(1.0, float(settings.get("avatar_height", 0.5))))
        except (TypeError, ValueError):
            share = 0.5
        screens = windows_orb.monitors()
        if screens:
            size = round((screens[0][3] - screens[0][1]) * share)
        figure = size                            # her window is bigger: room to raise her arms
        try:
            size = rig.window_size(front, figure)
        except (OSError, ValueError, KeyError) as e:
            running.write_log(f"avatar parts not read: {e!r}\n")

    # the process id of Claude Code, given by hiraya.py: to find its window, and for the menu
    pid = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else None
    centre = windows_orb.terminal_centre(pid) if settings.get("orb_position", "terminal") != "last" else None

    # write down the process id of this program, so that hiraya.py can close it
    try:
        with open(common.ORB_PID_FILE, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass

    # the pictures, one for each step of the glow
    rgb = colour(settings.get("orb_color", "#5ab4ff"))
    frames = {}                                  # drawn when first needed
    global MARGINS
    if full:                                     # shown only if her parts cannot be drawn
        frames = {0: picture.still(picture.fit(image, figure), size)}
        MARGINS = picture.margins((size, size, frames[0]), size, 1.0)
    elif image:                                  # all drawn now: a picture takes longer
        image = picture.fit(image, size)
        soft = picture.halo(image, size)
        MARGINS = picture.margins(image, size)
        frames = {n: picture.frame(image, soft, size, rgb, n / (LEVELS - 1))
                  for n in range(LEVELS)}

    # ===== Part 2: the window, and where it is =====
    root = tkinter.Tk()
    root.withdraw()
    root.overrideredirect(True)                  # no title bar
    root.attributes("-topmost", True)

    # where: in the middle of the terminal, where you left it last time, or at the bottom right
    try:
        # the terminal was found: this error is on purpose, it skips reading the saved place.
        # "if centre" below then sets the real one
        if centre:
            raise ValueError("in the middle of the terminal instead")
        with open(POSITION) as f:
            x, y = (int(v) for v in f.read().split())
    except (OSError, ValueError):
        x, y = root.winfo_screenwidth() - size - 40, root.winfo_screenheight() - size - 80
    if centre:
        x, y = centre[0] - size // 2, centre[1] - size // 2
    # a saved place on a screen that is gone would hide it
    low_x, low_y, wide, high = windows_orb.all_screens()
    x, y = kept_on(x, y, size, (low_x, low_y, low_x + wide, low_y + high))
    root.geometry(f"{size}x{size}+{x}+{y}")
    root.update_idletasks()

    window = windows_orb.Window(root.winfo_id(), size)

    try:
        stay = max(0.0, float(settings.get("point_seconds", 5)))
    except (TypeError, ValueError):
        stay = 5.0
    pointing = {"home": None, "until": 0.0, "pose": None}      # pose: only the tall avatar, while it is there
    layer = {"back": False}

    def move(x, y, front=False, behind=False):
        """Put the window at x, y: on top, or behind the other windows when it was sent there
        (front overrides that) or has to get out of the way (behind)."""
        window.move(x, y, back=behind or layer["back"] and not front)

    def point():
        """Go to the pointer when asked; go back after point_seconds (0: stay there)."""
        if os.path.exists(common.POINT_FILE):
            # take the request away, so it is done once
            try:
                os.remove(common.POINT_FILE)
            except OSError:
                return

            # go beside the pointer, and remember the way back
            place, pointing["pose"] = beside_the_pointer()
            if not place:
                return
            if pointing["home"] is None:
                pointing["home"] = window.where()
            pointing["until"] = time.time() + stay if stay else 0.0

            # the hand is out before the window moves, so you never see it arrive
            shot = pointing["pose"] and draw_pose(pointing["pose"], hair["pose"], worn["looks"])
            if shot:
                window.show(shot)
            move(*place, front=True)
        elif pointing["home"] and pointing["until"] and time.time() > pointing["until"]:
            home, pointing["home"] = pointing["home"], None
            move(*home)

    def beside_the_pointer():
        """(place, pose): where to stand at the pointer, and the open hand that shows it. The pose is
        None for the orb and the pictures, and when the hand cannot be worked out."""
        screens = windows_orb.monitors()
        if parts and screens:
            try:
                mouse = root.winfo_pointerxy()
                x, y, pose = present.pose_beside(parts[0], rest, mouse, present.nearest(screens, *mouse),
                                                 margins(size))
                return (x, y), pose
            except Exception as e:
                running.write_log(f"hand at the pointer not shown: {e!r}\n")
        return windows_orb.beside_pointer(size, margins(size) if full else (0, 0, 0, 0)), None

    def relayer():
        """Behind the other windows or in front, as last asked; also in mid roll or bounce."""
        if os.path.exists(common.BACK_FILE) != layer["back"]:
            layer["back"] = not layer["back"]
            move(*window.where())

    def drawn(level):
        if level not in frames:
            frames[level] = frame(size, rgb, level / (LEVELS - 1))
        return frames[level]

    def draw(level):
        window.show(drawn(level))

    acting = {}                                  # the moving command that is running
    parts = []                                   # the movable parts, once read
    drawing = []                                 # the thread that draws the colours, once

    def coloured(n, step=0):
        """The picture in colour n at glow step `step`."""
        if ("colour", n, step) not in frames:
            frames["colour", n, step] = (
                picture.frame(image, soft, size, COLOURS[n], PULSE[step]) if image
                else frame(size, COLOURS[n], PULSE[step]))
        return frames["colour", n, step]

    def draw_colours():
        for step in range(len(PULSE)):
            for n in range(len(COLOURS)):
                coloured(n, step)
                time.sleep(0.03)                 # leave time to move smoothly

    # ===== Part 3: the avatar with movable parts =====
    # how it stands, and what moves by itself: hair, blinking and mouth, eyes
    rest = standing(settings.get("default_pose", "standing")) if full else None
    loose = sway.Sway() if full else None           # the hair of the tall avatar
    hair = {"pose": {}, "at": time.time()}
    look = face.Face() if full else None
    worn = {"looks": (), "eyes": {}, "pose": rest}      # what her face shows now, and how she stands
    try:
        gaze = face.Gaze(max(0.0, float(settings.get("look_at_mouse", 0.3))))
    except (TypeError, ValueError):
        gaze = face.Gaze(0.3)

    def draw_pose(pose, hanging, looks=()):
        """The window picture of the tall avatar in this pose (see poses.py), or None when it
        cannot be drawn. hanging: the angles of her hair; looks: a blink, or talking."""
        # what the pose asks for, and what goes before it: closed eyes stay closed, but a talking mouth wins
        chosen = tuple(pose["looks"])
        if any(v.startswith(("eyes_", "eye_")) for v in chosen):    # no blinking then
            looks = tuple(v for v in looks if not v.startswith("eyes_"))
        if voice_loudness() is not None:                              # talking: the voice has the mouth
            chosen = tuple(v for v in chosen if not v.startswith("mouth_"))

        # the eyes follow the mouse, unless the pose says where they look
        moves = pose["moves"]
        if worn["eyes"] and not any(name.startswith("iris") for name in moves):
            moves = {**moves, **{f"iris_{side}_front": at for side, at in worn["eyes"].items()}}

        try:
            if not parts:                                # read when first needed
                parts.append(rig.load(front, size))
            return parts[0].render({**pose["angles"], **hanging}, chosen + looks,     # talking wins
                                   moves=moves, **{key: pose[key] for key in ("front", "top", "leg")})
        except Exception as e:
            running.write_log(f"pose not drawn: {e!r}\n")
            return None

    def tilt():
        """How far her head is turned on the screen now."""
        return parts[0].angle(sway.HEAD, pose_now()["angles"]) if parts else 0

    def pose_now():
        """What the running command asks for: a whole pose, or a few angles on top of how she
        stands. Without a command she just stands, or shows you the pointer."""
        me = acting.get("me")
        if me and me.whole_pose:
            return me.whole_pose
        if me and me.pose:
            return {**rest, "angles": {**rest["angles"], **me.pose}}
        return pointing["pose"] if pointing["home"] and pointing["pose"] else rest

    def watch(passed):
        """Where her eyes look: at the mouse when it is near."""
        if not gaze.reach or not parts:
            return {}

        her = parts[0]
        change = her.changes(pose_now()["angles"])["head_front"]
        a, b, c, d, e, f = change

        mouse, place, away = root.winfo_pointerxy(), window.where(), {}
        for side in "lr":
            x, y = her.by_name[f"iris_{side}_front"]["pivot"]
            to = rig.back((a, b, c, d, 0, 0), mouse[0] - place[0] - (a * x + c * y + e),
                          mouse[1] - place[1] - (b * x + d * y + f))
            away[side] = [v / her.figure for v in to]
        return gaze.step(time.time(), passed, mouse, away)

    def swing():
        """How far the hair hangs from straight, for where the window and the head are now."""
        now = time.time()
        passed, hair["at"] = now - hair["at"], now
        return loose.step(window.where()[0], passed, tilt())

    def number(key, usual, least=0.0):
        try:
            return max(least, float(settings.get(key, usual)))
        except (TypeError, ValueError):
            return usual

    def listed(key):
        value = settings.get(key)
        return [str(n).strip() for n in value if str(n).strip()] if full and isinstance(value, list) else []

    # ===== Part 4: animations that play by themselves =====
    # animations she plays by herself: in idle mode, while listening and while she talks
    gestures = {"idle": listed("idle_animations"), "listening": listed("listening_gestures"),
                "talking": listed("talking_gestures")}
    low = number("idle_min_seconds", 20.0, 1.0)
    waits = {"idle": (low, max(low, number("idle_max_seconds", 60.0, 1.0)))}
    low = number("listening_gesture_min_seconds", 4.0, 1.0)
    waits["listening"] = (low, max(low, number("listening_gesture_max_seconds", 12.0, 1.0)))
    rest_between = number("talking_gesture_rest_seconds", 5.0)     # after one, before the next
    waits["talking"] = (rest_between, rest_between)
    first_after = number("talking_gesture_after_seconds", 6.0)     # talking this long first
    own = {"mode": None, "at": 0.0, "last": None, "lengths": {}}

    def mode():
        """What she is doing: "idle", "listening", "talking", or None when she has to hold still."""
        if state["held"] or pointing["home"] is not None:
            return None
        if voice_loudness() is not None:
            return "talking"
        if settings.get("wake_word", True) is not False and not os.path.exists(common.ASLEEP_FILE):
            return "listening"
        return None if os.path.exists(common.REPLYING_FILE) else "idle"    # hotkey only: nothing to listen for

    def rest_a_while():
        if own["mode"]:
            own["at"] = time.time() + random.uniform(*waits[own["mode"]])

    def talk_left():
        """(seconds she has been talking, seconds still to come or None when not known)"""
        # hooks\.playing: process id, when it started, and one loudness for every voice.STEP seconds
        try:
            with open(voice.PLAYING) as f:
                words = f.read().split()
            gone = time.time() - float(words[1])
        except (OSError, ValueError, IndexError):
            return 0.0, None
        return gone, len(words) - 2 and (len(words) - 2) * voice.STEP - gone or None

    def fitting():
        """The gestures that may start now."""
        names = gestures[own["mode"]]
        if own["mode"] != "talking":
            return names

        # while talking: only those that are over before the voice is
        left = talk_left()[1]
        if left is None:                             # the Windows voice: it cannot be told
            return names
        for name in names:
            if name not in own["lengths"]:
                try:
                    own["lengths"][name] = animations.from_rest(animations.read(name), rest)[-1][0]
                except (OSError, ValueError, IndexError):
                    own["lengths"][name] = 0.0       # play() will say what is wrong

        return [n for n in names if own["lengths"][n] <= left]      # over when she stops talking

    def start_own(names):
        """Play one of these, not the same twice in a row, without its line."""
        name = random.choice([n for n in names if n != own["last"]] or names)
        own["last"] = name
        try:
            x, y = window.where()
            me = play.Me(x, y, size, windows_orb.monitors() or [(0, 0, root.winfo_screenwidth(),
                                                                  root.winfo_screenheight())],
                         move_step, lambda: None, figure, rest)
            me.quiet = True
            me.play(name)
        except Exception as e:
            running.write_log(f"animation {name!r} not played: {e!r}\n")
            rest_a_while()
            return

        module = types.SimpleNamespace(step=lambda me, dt: me.playing(dt))
        acting.update(me=me, module=module, path=None, kind=own["mode"], at=time.time(), shown=None)

    def stop_play():
        rest_a_while()
        if acting:
            acting["me"].stopped()
        acting.clear()
        hair["pose"] = {}

        # hooks\.play is the sign that a command runs; taking it away ends it
        try:
            os.remove(common.PLAY_FILE)
        except OSError:
            pass
        state["shown"] = -1                      # upright, in its own colour again
        worn["pose"] = None                      # and drawn again as it stands now

    def start_play():
        """Load the command named in hooks\\.play and let it move the avatar."""
        try:
            # which command file: hiraya.py or listen.py wrote its path in hooks\.play
            with open(common.PLAY_FILE, encoding="utf-8") as f:
                path, _, how = (part.strip() for part in f.read().partition("\n"))

            # start from where the avatar is now, on a screen
            screens = windows_orb.monitors()
            x, y = window.where()
            if screens and not inside(x, y, size, screens):      # partly off: start on a screen
                nearest = min(
                    screens, key=lambda s: abs((s[0] + s[2]) / 2 - x) + abs((s[1] + s[3]) / 2 - y))
                x, y = kept_on(x, y, size, nearest)

            # the window you work in, asked ten times a second at most
            seen = {"at": 0.0, "box": None}

            def window_box():
                if time.time() - seen["at"] >= 0.1:              # you may move or change windows
                    seen["at"] = time.time()
                    seen["box"] = (None if layer["back"]
                                   else windows_orb.focused(window.window))
                return seen["box"]

            # load the command and run its start(). play.load() only takes files from the commands folder
            me = play.Me(x, y, size, screens or [(0, 0, root.winfo_screenwidth(),
                                                  root.winfo_screenheight())],
                         move_step, window_box, figure if full else size, rest)
            me.quiet = how == "quiet"                        # she is greeting you
            module = play.load(path, COMMANDS)
            if callable(getattr(module, "start", None)):
                module.start(me)
        except Exception as e:                   # your command's mistake must not close her
            running.write_log(f"command not run: {e!r}\n")
            stop_play()
            return

        pointing["home"] = None
        acting.update(me=me, module=module, path=path, at=time.time(), shown=None)

    def act():
        """One step of the running command, then draw what it asked for."""
        # let the command do its step, and move the window
        now = time.time()
        passed, acting["at"] = min(0.1, now - acting["at"]), now
        me = acting["me"]
        try:
            more = acting["module"].step(me, passed)
            place = round(me.x), round(me.y)
            if more is False or not full:       # with movable parts: moved below, with the picture
                move(*place, behind=me.hidden)
        except Exception as e:
            running.write_log(f"command stopped: {e!r}\n")
            more = False

        if more is False:
            stop_play()
            return

        # the voice goes on meanwhile
        if now - state["followed"] >= TICK / 1000:           # the usual pace of the glow
            state["followed"] = now
            follow_voice()

        # the avatar with movable parts: draw the pose of this moment
        if full:
            hair["pose"], worn["looks"] = swing(), look.step(time.time(), voice_loudness())
            worn["eyes"] = watch(passed)
            shot = draw_pose(pose_now(), hair["pose"], worn["looks"])
            if shot is None:
                stop_play()
                return
            window.show(picture.turn(shot, size, me.angle) if me.angle and me.pose is None
                        else shot, place)
            move(*place, behind=me.hidden)      # already there: this only puts it in front or behind
            acting["shown"] = None
            return

        # a picture or the orb: in its own colour, or in one that the command chose
        if me.colour_number is None:
            key = round(state["glow"] * (LEVELS - 1)), me.angle
        else:
            if not drawing:
                drawing.append(threading.Thread(target=draw_colours, daemon=True))
                drawing[0].start()
            n = me.colour_number % len(COLOURS)
            step = round(state["glow"] * (len(PULSE) - 1))
            while step and ("colour", n, step) not in frames:
                step -= 1
            key = n, step, me.angle

        # only draw when something changed
        if key != acting["shown"]:
            acting["shown"] = key
            picture_now = (drawn(key[0]) if me.colour_number is None
                           else coloured(*key[:2]))
            window.show(picture.turn(picture_now, size, me.angle) if me.angle else picture_now)

    # ===== Part 5: the mouse, and the clock that runs all of it =====
    def press(event):
        state["held"] = True
        pointing["home"] = None                  # dragged: it stays where you put it
        stop_play()                              # a click ends a moving command
        grab[:] = event.x, event.y

    grab = [0, 0]

    def drag(event):
        move(event.x_root - grab[0], event.y_root - grab[1])

    def drop(event):
        # remember the place for orb_position "last"
        state["held"] = False
        try:
            with open(POSITION, "w") as f:
                f.write("%d %d" % window.where())
        except OSError:
            pass

    def right_click(event):
        pointing["home"] = None
        stop_play()                              # hold still while you choose
        menu.show(root, window.window, event.x_root, event.y_root, pid)

    root.bind("<ButtonPress-1>", press)
    root.bind("<ButtonRelease-3>", right_click)
    root.bind("<B1-Motion>", drag)
    root.bind("<ButtonRelease-1>", drop)

    # what is going on now
    state = {"ticks": 0, "glow": 0.0, "shown": -1, "gone": 0, "followed": 0.0, "held": False}

    def follow_voice():
        """The glow follows her voice; without its loudness it rises and falls steadily."""
        if full:
            return                               # stays at 0: one still picture
        target, speed = voice_loudness(), 0.65
        if target is None:
            target, speed = 0.0, 0.3              # fade out
        elif target < 0:
            target, speed = 0.65 + 0.35 * math.sin(time.time() * 7), 0.3
        state["glow"] += (target - state["glow"]) * speed

    def tick():
        began = time.perf_counter()
        state["ticks"] += 1

        # Step 1: behind or in front
        relayer()

        # Step 2: is the listener still there? If it is gone for 3 seconds, close too
        if state["ticks"] % 12 == 0:             # about twice a second
            state["gone"] = 0 if running.is_running() else state["gone"] + 12 * TICK
            if state["gone"] >= GONE:
                root.destroy()
                return

        # Step 3: should a movement stop?
        if os.path.exists(common.POINT_FILE) and (acting or os.path.exists(common.PLAY_FILE)):
            stop_play()                          # asked to the pointer instead
        elif acting and not acting.get("kind") and not os.path.exists(common.PLAY_FILE):
            stop_play()                          # told to stop

        # Step 4: a command was asked for, or is running: do one step of it, and nothing else
        if os.path.exists(common.PLAY_FILE):
            if acting.get("kind"):               # a command goes before her own animations
                acting["me"].stopped()
                acting.clear()

            if acting and state["ticks"] % 6 == 0:          # asked for another one?
                try:
                    with open(common.PLAY_FILE, encoding="utf-8") as f:
                        if f.read().partition("\n")[0].strip() != acting["path"]:
                            acting["me"].stopped()
                            acting.clear()
                except OSError:
                    pass

            if not acting:
                start_play()

            if acting:
                act()
                spent = (time.perf_counter() - began) * 1000        # drawing took some of it
                root.after(max(1, round((POSE_FRAME if full else FRAME) - spent)), tick)
                return

        # Step 5: was the avatar asked to the mouse pointer?
        point()

        # Step 6: an animation of its own: idle, listening or talking
        if any(gestures.values()):
            now = mode()
            if now != own["mode"]:
                own["mode"] = now
                if now == "talking":
                    own["at"] = time.time() + first_after
                else:
                    rest_a_while()
            # an idle animation stops when she is needed; a gesture is finished
            if acting and (now is None or acting.get("kind") == "idle" and now != "idle"):
                stop_play()

            if not acting and now and gestures[now] and time.time() >= own["at"]:
                names = fitting()
                if names:
                    start_own(names)

            if acting:
                act()
                spent = (time.perf_counter() - began) * 1000
                root.after(max(1, round(POSE_FRAME - spent)), tick)
                return

        # Step 7: nothing special: the glow, or the hair, a blink and the mouth
        follow_voice()
        if full:                                     # hair still swinging, a blink, talking
            pose, looks, eyes = swing(), look.step(time.time(), voice_loudness()), watch(TICK / 1000)
            stands = pose_now()                      # as usual, or with a hand at the pointer
            if (pose, looks, eyes) != (hair["pose"], worn["looks"], worn["eyes"]) or stands is not worn["pose"]:
                hair["pose"], worn["looks"], worn["eyes"], worn["pose"] = pose, looks, eyes, stands
                shot = draw_pose(stands, pose, looks)
                window.show(shot or drawn(0))
                state["shown"] = 0                   # this picture is newer than the still one below

        level = round(state["glow"] * (LEVELS - 1))
        if level != state["shown"]:
            state["shown"] = level
            draw(level)

        # again in 40 milliseconds
        root.after(TICK, tick)

    # ===== Part 6: start =====
    # take away requests from an earlier run
    try:
        os.remove(common.POINT_FILE)       # left over from an earlier run
    except OSError:
        pass
    try:
        os.remove(common.BACK_FILE)       # she starts in front
    except OSError:
        pass
    try:
        os.remove(common.PLAY_FILE)
    except OSError:
        pass

    if full:
        # rest on the picture drawn from the parts: one scaled from idle.png differs by a
        # pixel here and there, and her eyes seem to change size when the hair starts swinging
        draw_pose(rest, {})                          # reads the parts, so her tilt is known
        still = draw_pose(rest, loose.settle(tilt()))
        if still:
            frames[0] = still
            MARGINS = picture.margins((size, size, still), size, 1.0)

    # show it, and say that requests are taken from now on
    draw(0)
    state["shown"] = 0
    try:
        with open(common.ORB_READY_FILE, "w"):       # requests from now on are kept
            pass
    except OSError:
        pass

    root.deiconify()
    tick()
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as e:                       # she works without it; say why it is missing
        running.write_log(f"orb: {e!r}\n")
        sys.exit(1)
