"""What a moving command of your own can do to the avatar. The avatar's program (orb.py) loads
the command file and calls its step(me, dt); `me` is a Me. Standard library only.

A command file:

    # name: nod
    # phrases: nod
    import math

    import common

    def start(me):                  # optional, once
        me.time = 0.0

    def step(me, dt):               # about 60 times a second; dt: seconds since the last call
        me.time += dt
        me.turn(0.2 * math.sin(me.time * 8))
        return me.time < 2          # False ends the command

    if __name__ == "__main__":
        print(common.animate() or "Here I go.")

You may keep your own values on `me` (me.time above) under any name Me does not use."""
import importlib.util
import os
import sys


class Me:
    """The avatar as your command sees it. Positions are screen pixels of its square window."""

    def __init__(self, x, y, size, screens, mover, window_box, height=None, rest=None):
        self._state = {"x": float(x), "y": float(y), "screens": screens}
        self._size = size
        self._mover = mover                  # moves the state, stopping at edges
        self._window_box = window_box        # () -> the window being worked in, or None
        self.angle = 0.0
        self.colour_number = None            # None: its own colour
        self.hidden = False                  # out of the way behind the other windows
        self.pose = None                     # movable parts: {name: degrees clockwise}
        self.whole_pose = None               # the same with hands, eyes and so on: see poses.py
        self._height = height or size        # hers, in pixels
        self._rest = rest                    # the pose she stands in
        self.quiet = False                   # True: do not say the line of an animation
        self._animation = None

    x = property(lambda self: self._state["x"])
    y = property(lambda self: self._state["y"])
    size = property(lambda self: self._size)
    screens = property(lambda self: list(self._state["screens"]))   # (left, top, right, bottom)

    def move(self, dx, dy, avoid_window=True):
        """Move by dx, dy pixels, stopping at the screen edges and, with avoid_window, at the
        window being worked in. Returns (blocked sideways, blocked up or down)."""
        box = self._window_box() if avoid_window else None
        hit_x, hit_y, self.hidden = self._mover(self._state, self._size, dx, dy, box)
        return hit_x, hit_y

    def turn(self, angle):
        """Turn the picture clockwise by angle (radians) around its middle; 0 is upright."""
        self.angle = float(angle)

    def play(self, name):
        """Get ready to play the saved animation called name (made in the avatar pose editor)."""
        import animations                    # only the avatar with movable parts needs it
        if not self._rest:
            raise ValueError("only the avatar with movable parts can play an animation")
        own = animations.read(name)
        now = animations.Animation(animations.from_rest(own, self._rest))
        text, at = animations.load_line(name)
        wait = now.times[1] - own[0][0]      # getting to the first pose takes this much longer
        said = None if self.quiet else animations.speak_line(text, at + wait)
        self._animation = {"now": now, "time": 0.0, "from": (self.x, self.y), "said": said}

    def stopped(self):
        """The command has ended; an animation that was not over yet stops talking too."""
        run = self._animation
        if run and run["said"] and run["time"] < run["now"].length:
            import animations
            animations.hush(run["said"])

    def playing(self, dt):
        """One step of the animation; False when it is over."""
        run = self._animation
        run["time"] += dt
        self.whole_pose = run["now"].at(run["time"])
        self.pose = self.whole_pose["angles"]
        to_x, to_y = (at + by * self._height for at, by in zip(run["from"], self.whole_pose["body"]))
        self.move(to_x - self.x, to_y - self.y, avoid_window=False)
        return run["time"] < run["now"].length

    def next_colour(self):
        """Change to the next of the avatar's colours."""
        self.colour_number = 0 if self.colour_number is None else self.colour_number + 1


def load(path, folder):
    """Open a command file and run it. Gives the module, whose step(me, dt) orb.py then calls.
    path: the file, as common.animate() wrote it in hooks\\.play. folder: the commands folder."""
    # only a file directly in the commands folder, whatever hooks\.play says
    path = os.path.realpath(path)
    if os.path.dirname(path) != os.path.realpath(folder):
        raise ValueError(f"not in the commands folder: {path}")
    root = os.path.dirname(os.path.abspath(__file__))
    for place in (root, os.path.join(root, "hooks")):      # so it can `import common`
        if place not in sys.path:
            sys.path.append(place)
    # load the file; exec_module runs its code, which can do anything on this PC
    name = "command_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True           # no __pycache__ among the commands
    spec.loader.exec_module(module)          # read afresh each time, so edits show at once
    # without a step there is nothing to play
    if not callable(getattr(module, "step", None)):
        raise ValueError("it has no step(me, dt) function")
    return module
