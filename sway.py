"""Loose hair on the jointed avatar. Each strand does two things that are added up: it hangs, always
falling towards the ground however she is turned, and it swings like a small pendulum when she is
moved sideways."""
import math

# (part, how slow and heavy it is, how much a move pushes it, degrees it swings at most)
STRANDS = (("bangs_r_front", 1.0, 10.0, 9.0), ("bangs_l_front", 1.15, 11.5, 9.0),
           ("hair_b_front", 2.6, 5.0, 5.0))
HEAD = "head_front"
SPRING, DAMPING = 45.0, 3.5         # how fast it swings back, and how soon it stops
FALL, SLOW = 40.0, 5.0              # the same for hanging: how fast it falls into place
PUSH = 0.02                         # degrees a second, for each pixel a second she speeds up
STEP = 0.5                          # degrees; smaller changes are not drawn


def wrap(angle):
    """The same direction as a number from -180 to 180."""
    return (angle + 180) % 360 - 180


class Sway:
    def __init__(self):
        # for each strand: how far it swings and hangs, and how fast each of those changes
        self.strands = {name: {"swing": 0.0, "swinging": 0.0, "hang": 0.0, "falling": 0.0}
                        for name, *_ in STRANDS}
        self.x = None               # where the window was, and how fast it went
        self.going = 0.0

    def settle(self, tilt):
        """Hang still at once, with the head turned tilt degrees. Gives the strands' angles."""
        for s in self.strands.values():
            s.update(swing=0.0, swinging=0.0, hang=wrap(-tilt), falling=0.0)
        return {name: s["hang"] for name, s in self.strands.items() if s["hang"]}

    def step(self, x, passed, tilt=0.0):
        """The strands' angles after passed seconds, with the window now at x and the head
        turned tilt degrees on the screen. Only strands that are bent are returned."""
        if self.x is None or passed <= 0:
            self.x = x
            return {}
        passed = min(passed, 0.1)
        going = (x - self.x) / passed
        pushed = max(-2000.0, min(2000.0, going - self.going)) * PUSH
        self.x, self.going = x, going
        pose = {}
        for name, loose, push, most in STRANDS:
            s = self.strands[name]
            s["swinging"] += pushed * push
            for _ in range(4):                                  # small steps stay steady
                dt = passed / 4
                s["swinging"] += (-SPRING / loose * s["swing"] - DAMPING * s["swinging"]) * dt
                s["swing"] += s["swinging"] * dt
                s["falling"] += (FALL * wrap(-tilt - s["hang"]) - SLOW * s["falling"]) * dt
                s["hang"] = wrap(s["hang"] + s["falling"] * dt)
            s["swing"] = max(-most, min(most, s["swing"]))
            if abs(s["swing"]) < 0.5 and abs(s["swinging"]) < 4:
                s["swing"] = s["swinging"] = 0.0                # settled
            if abs(wrap(-tilt - s["hang"])) < 0.5 and abs(s["falling"]) < 4:
                s["hang"], s["falling"] = wrap(-tilt), 0.0
            angle = STEP * math.floor((s["swing"] + s["hang"]) / STEP + 0.5)
            if angle:
                pose[name] = angle
        return pose
