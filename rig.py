"""The avatar with movable parts: read the parts of one view and draw them in a pose.

A view folder (avatars\\avatar\\front) holds one PNG per part and rig.json:
{"size": side of the square she can move in, "figure": side of the square she fills with her
 arms out, "parts": [ from back to front:
 {"name", "parent" (or null), "x", "y" (where the picture sits), "pivot": [x, y]}, ...]}
A pose is {part name: degrees clockwise}; a part turns with its parent.
rig.json may also have "looks": {look name: {part name: {"name", "x", "y"} or null}}. While a look
is on, that picture is drawn in the part's place (null: the part is left out).
A part with "bend": {"end": lowest pixel, "half": half its width, "reach": 0 to 1} is hair: it does
not turn like a board but curves, fully bent at that share of its length.
A part with "inside": another part's name (the iris in the white of the eye) shows only there."""
import json
import math
import os

import windows_draw

# A "change" is six numbers (a, b, c, d, e, f) that say where a picture goes. The point x, y lands at
#     a * x + c * y + e,  b * x + d * y + f
# so a, b, c, d turn it, and e, f move it right and down. This one leaves everything where it is:
STILL = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
SLICES = 64                                     # hair is drawn as this many thin strips


def read(folder):
    with open(os.path.join(folder, "rig.json"), encoding="utf-8") as f:
        return json.load(f)


def window_size(folder, figure):
    """How big the window must be for a figure of this many pixels, with room to raise her arms."""
    rig = read(folder)
    return round(figure * rig["size"] / rig.get("figure", rig["size"]))


def load(folder, size, out=None):
    """The view in folder, for a window of size pixels. out: the Picture to draw on, when it is
    not simply that window."""
    rig = read(folder)
    scale = size / rig["size"]

    def piece(name, x, y):
        return {"x": x * scale, "y": y * scale,
                "picture": windows_draw.read(os.path.join(folder, name + ".png"), scale)}

    parts = []
    for part in rig["parts"]:
        bend = part.get("bend")
        parts.append({"name": part["name"], "parent": part["parent"],
                      "pivot": (part["pivot"][0] * scale, part["pivot"][1] * scale),
                      "bend": bend and {"end": bend["end"] * scale, "half": bend["half"] * scale,
                                        "reach": bend["reach"]},
                      **piece(part["name"], part["x"], part["y"])})
    by_name = {p["name"]: p for p in parts}
    for part, described in zip(parts, rig["parts"]):
        around = by_name.get(described.get("inside"))
        part["inside"] = around and {"name": around["name"], "shape": [
            (around["x"] + x, around["y"] + y) for x, y in around["picture"].outline()]}
    looks = {}
    for look, swaps in rig.get("looks", {}).items():
        if all(os.path.exists(os.path.join(folder, s["name"] + ".png"))     # all of it, or none
               for s in swaps.values() if s):
            looks[look] = {name: s and piece(s["name"], s["x"], s["y"])
                           for name, s in swaps.items()}
    return Rig(parts, size, looks, size * rig.get("figure", rig["size"]) / rig["size"], out)


def turned(parent, pivot, degrees):
    """The change for a part that turns about pivot (its joint) and then follows its parent: the
    hand turns at the wrist, and goes along with the arm. Returns six numbers like STILL, which
    do both at once."""
    # the turn by itself is (c, s, -s, c, e, f); e and f keep the joint in its place
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    px, py = pivot
    e, f = px - c * px + s * py, py - s * px - c * py
    a, b, g, d, h, k = parent           # the parent's six; g, h, k because c, e, f are taken
    # the two put together: how it is turned (four numbers), then where it is moved (two)
    return (a * c + g * s, b * c + d * s, -a * s + g * c, -b * s + d * c,
            a * e + g * f + h, b * e + d * f + k)


def moved(parent, x, y):
    """The change for a part that is moved by x, y and then follows its parent."""
    a, b, c, d, e, f = parent
    return a, b, c, d, a * x + c * y + e, b * x + d * y + f


def back(change, x, y):
    """The other way round: which point does change move to x, y? It tells what is under the mouse."""
    a, b, c, d, e, f = change
    size = a * d - b * c
    return (d * (x - e) - c * (y - f)) / size, (a * (y - f) - b * (x - e)) / size


def limb(name):
    """("arm", "l") for arm_l_front; (None, None) for a part that is not of an arm."""
    words = name.split("_")
    return tuple(words[:2]) if words[0] in ("arm", "forearm", "hand") else (None, None)


class Rig:
    def __init__(self, parts, size, looks=None, figure=None, out=None):
        self.parts, self.size, self.looks = parts, size, looks or {}
        self.figure = figure or size                # her height in pixels, about
        self.by_name = {p["name"]: p for p in parts}
        self.out = out or windows_draw.Picture(size, size)
        self.base = STILL                           # where the whole of her is drawn
        self.drawn = []                             # what the last picture showed, back to front

    def angle(self, name, pose):
        """How far the part is turned on the screen: its own angle and those of its parents."""
        total = 0.0
        while name:
            total += pose.get(name, 0)
            name = self.by_name[name]["parent"]
        return total

    def changes(self, pose, moves=None):
        """{part name: where its picture goes in this pose}. moves: see render()."""
        found, moves = {}, moves or {}

        def change(name):
            if name not in found:
                part = self.by_name[name]
                above = change(part["parent"]) if part["parent"] else self.base
                if name in moves:
                    above = moved(above, *(v * self.figure / 100 for v in moves[name]))
                angle = 0 if part.get("bend") else pose.get(name, 0)        # hair curves instead
                found[name] = turned(above, part["pivot"], angle) if angle else above
            return found[name]

        for part in self.parts:
            change(part["name"])
        return found

    def order(self, front=None, top=None, leg=None):
        """The parts from back to front. front: the arm parts drawn over her body; one
        that is not is behind all of her (None: as in
        rig.json). top: the side ("l", "r") whose arm is over that of the other side; leg: the
        same for the legs."""
        parts = list(self.parts)
        if leg:                                     # one whole leg, then the other, in their places
            places = [i for i, p in enumerate(parts) if p["name"].startswith(("thigh_", "leg_", "foot_"))]
            legs = sorted((parts[i] for i in places), key=lambda p: p["name"].split("_")[1] == leg)
            for i, part in zip(places, legs):
                parts[i] = part

        def place(part):
            if part["name"] == "hair_b_front":       # the back hair is behind even those arms
                return -2
            kind, side = limb(part["name"])
            if kind is None or front is not None and part["name"] not in front:
                return 0 if kind is None else -1
            return {"arm": 2, "forearm": 4, "hand": 6}[kind] + (side == top)
        return parts if front is None else sorted(parts, key=place)

    def render(self, pose, looks=(), **more):
        """One window picture of the pose with these looks on, as bytes. more: see draw()."""
        self.out.clear()
        self.draw(pose, looks, **more)
        return self.out.data()

    def draw(self, pose, looks=(), moves=None, front=None, top=None, leg=None, light=()):
        """Draw her on self.out. moves: {part: (x, y)}, in hundredths of her height;
        front, top and leg: see order(); light: names of parts to draw lighter."""
        swapped = {}
        for look in looks:
            swapped.update(self.looks.get(look, {}))
        changes = self.changes(pose, moves)
        self.drawn = []
        for part in self.order(front, top, leg):
            shown = swapped.get(part["name"], part)
            if not shown:
                continue
            self.drawn.append((part["name"], shown, changes[part["name"]]))
            bend = pose.get(part["name"], 0) if part.get("bend") else 0
            how = windows_draw.shade(light=0.18) if part["name"] in light else None
            inside = part.get("inside")
            if inside:
                self.out.move(changes[inside["name"]])
                self.out.only_inside(inside["shape"])
            if bend:
                self.curve(part, changes[part["name"]], bend, how)
            else:
                self.paste(shown, changes[part["name"]], how=how)
            if inside:
                self.out.only_inside()
        self.out.move(STILL)

    def at(self, x, y):
        """The name of the part seen at x, y in the last picture, or None."""
        for name, part, change in reversed(self.drawn):
            u, v = back(change, x, y)
            u, v, picture = int(u - part["x"]), int(v - part["y"]), part["picture"]
            if (0 <= u < picture.wide and 0 <= v < picture.high
                    and picture.pixels[(v * picture.wide + u) * 4 + 3] > 60):
                return name
        return None

    def paste(self, part, change, top=0.0, high=None, how=None):
        """Draw a part's picture, or only the strip of it from top that is high pixels tall."""
        picture = part["picture"]
        high = min(picture.high - top, picture.high if high is None else high)
        if high > 0:
            self.out.move(change)
            self.out.draw(picture.image, (part["x"], part["y"] + top, picture.wide, high),
                          (0, top, picture.wide, high), how)

    def curve(self, part, change, bend, how=None):
        """Draw hair as thin strips, each turned a little more than the one above it."""
        (px, py), shape = part["pivot"], part["bend"]
        step = (shape["end"] - py) / SLICES

        def turn(i):
            t = min(1.0, (i + 0.5) / SLICES / shape["reach"])
            return bend * t * t * (3 - 2 * t)           # starts and ends gently

        self.paste(part, change, 0.0, py - part["y"] + 2, how)  # the roots stay with the head
        x, y = px, py
        for i in range(SLICES):
            angle, top = turn(i), py + i * step
            # each strip reaches under the next one, so no gap opens at the edge of the bend
            high = step + 2 + shape["half"] * abs(math.radians(turn(i + 1) - angle))
            self.paste(part, moved(turned(moved(change, x, y), (0, 0), angle), -px, -top),
                       top - part["y"], high, how)
            x -= math.sin(math.radians(angle)) * step
            y += math.cos(math.radians(angle)) * step
