"""The avatar with movable parts shows where the mouse pointer is: she stands beside it with an open hand
just under it. This file only works out the place and the pose; orb.py moves and draws her.

All of her stays on the screen. So her arm is raised when the pointer is at the top, and lowered towards
the floor when it is at the bottom. There it is too short to reach the pointer, so she stands a little further
away and her arm and open hand point at it."""
import math
import random

import rig

# lengths, in her heights
GAP = 0.05                          # from the tip of the pointer down to her palm: room for the arrow
PALM = (0.05, -0.01)                # the middle of her palm, from the wrist towards the fingers and down
LOWER = 0.06                        # her hand is this far below the shoulder, where the screen has room

# angles, in degrees
HIGHEST, LOWEST = 65, 55            # how far the arm goes up and down
ELBOW = 10                          # a slightly bent arm looks less stiff
SOON = 0.1                          # this far out of reach (in her heights) the hand points all the way down

# eyebrows, in hundredths of her height
BOTH, ONE = 0.5, 0.9
ONE_IN = 5                          # one time in five only one eyebrow goes up


def nearest(screens, x, y):
    """The screen (left, top, right, bottom) with x, y on it, or else the nearest one."""
    return min(screens, key=lambda s: math.dist((x, y), (max(s[0], min(x, s[2])), max(s[1], min(y, s[3])))))


def spot(change, x, y):
    """Where the point x, y of a part is drawn (see rig.STILL)."""
    a, b, c, d, e, f = change
    return a * x + c * y + e, b * x + d * y + f


def eyebrows():
    """Both raised a little ("here you go"), or now and then only one ("really, again?")."""
    if random.randrange(ONE_IN):
        return {"brow_l_front": (0.0, -BOTH), "brow_r_front": (0.0, -BOTH)}
    return {random.choice(("brow_l_front", "brow_r_front")): (0.0, -ONE)}


def pose_beside(her, rest, pointer, screen, empty):
    """(x, y, pose): where the window goes, and how she stands in it.
    her: the Rig; rest: how she stands otherwise; pointer: x, y; screen: left, top, right, bottom;
    empty: the see-through space at the window's left, top, right and bottom when she is at rest."""
    # Step 1: right of the pointer with her right arm out, or left of it when there is no room
    place = stretched(her, rest, pointer, screen, empty, "r")
    if place[0] + her.size - empty[2] > screen[2]:
        place = stretched(her, rest, pointer, screen, empty, "l")
    x, y, angles, side = place

    # Step 2: palm up, a calm mouth, open eyes and the eyebrows; the rest as she stands otherwise
    looks = [v for v in rest["looks"] if not v.startswith((f"hand_{side}_", "mouth_", "eyes_", "eye_"))]
    arm = {f"forearm_{side}_front", f"hand_{side}_down"}
    return x, y, {**rest, "angles": angles, "moves": {**rest["moves"], **eyebrows()},
                  "looks": sorted(looks + [f"hand_{side}_palm_up", "mouth_closed"]),
                  "front": sorted({*rest["front"], *arm}), "top": side}


def stretched(her, rest, pointer, screen, empty, side):
    """(x, y, angles, side) with the arm of this side ("l" or "r", hers) held out to the pointer."""
    arm, forearm, hand = f"arm_{side}_front", f"forearm_{side}_front", f"hand_{side}_down"
    out = 1 if side == "l" else -1                      # her left arm points to the right on the screen
    angles = {k: v for k, v in rest["angles"].items() if k not in (arm, forearm, hand)}
    tilt = her.angle(arm, angles)                       # she may lean a little
    shoulder = spot(her.changes(angles)[arm], *her.by_name[arm]["pivot"])

    # Step 1: how high she stands. The hand goes a little below the shoulder, if the screen has room
    palm_y = pointer[1] + GAP * her.figure
    y = palm_y - LOWER * her.figure - shoulder[1]
    y = max(screen[1] - empty[1], min(y, screen[3] - her.size + empty[3]))

    # Step 2: the angle that brings the palm to that height, as far as an arm can go
    joints = [her.by_name[name]["pivot"] for name in (arm, forearm, hand)]
    long = (math.dist(*joints[:2]) + math.dist(*joints[1:])) * math.cos(math.radians(ELBOW))
    down = palm_y - PALM[1] * her.figure - (y + shoulder[1])            # from the shoulder to the wrist
    up_most, down_most = math.sin(math.radians(HIGHEST)), math.sin(math.radians(LOWEST))
    line = math.degrees(math.asin(max(-up_most, min(down / long, down_most))))
    short = max(0.0, down - down_most * long)           # how much too short the arm is for a low pointer
    # in the pictures, the arm already hangs a few degrees
    slope = line - math.degrees(math.atan2(joints[2][1] - joints[0][1], abs(joints[2][0] - joints[0][0])))

    # Step 3: the elbow a little lower than that line. The hand is level, so the palm is up; out of reach
    # it goes on in the line of the arm
    angles[arm] = out * (slope + ELBOW) - tilt
    angles[forearm] = -out * 2 * ELBOW
    angles[hand] = -out * (slope - ELBOW - line * min(1.0, short / (SOON * her.figure)))

    # Step 4: stand where the palm ends up under the pointer, or where the arm points at it
    wrist = joints[2]
    palm = spot(her.changes(angles)[hand], wrist[0] + out * PALM[0] * her.figure, wrist[1])
    far = 0.0
    if short:
        far = max(0.0, pointer[1] - y - palm[1]) / math.tan(math.radians(line))
    return round(pointer[0] - palm[0] - out * far), round(y), angles, side
