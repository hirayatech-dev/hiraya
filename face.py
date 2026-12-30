"""The face of the jointed avatar: she blinks now and then, her mouth follows her voice, and her
eyes follow the mouse when it is near (Gaze).
It only picks which of the looks in rig.json to show; rig.py draws them."""
import math
import random

WAIT = (2.5, 6.0)                   # seconds between blinks
BLINK = ((0.07, "eyes_half"), (0.10, "eyes_closed"), (0.07, "eyes_half"))
REST = "mouth_smile"                # the mouth as the rig has it, so no look is needed
HOLD = 0.08                         # a mouth stays at least this long, so it does not flicker
QUIET, LOUD = 0.12, 0.55            # voice loudness (0 to 1): below smiles, above opens wide
# loudness not known (the Windows voice): the mouth goes round these while she speaks
ROUND = (REST, "mouth_half", "mouth_open", "mouth_half")

SIDEWAYS, UPDOWN = 1.0, 0.6         # how far her irises go at most, in hundredths of her height
FULL_LOOK = 0.04                    # the mouse this far from an eye (in her heights) or more: all the way
BORED = 1.5                         # seconds the mouse may lie still before she looks ahead again
QUICK = 12.0                        # how fast her eyes get there


class Gaze:
    def __init__(self, reach):
        """reach: how near to her eyes the mouse must be, in her heights; 0 turns this off."""
        self.reach = reach
        self.eyes = {"l": (0.0, 0.0), "r": (0.0, 0.0)}
        self.mouse, self.moved = None, 0.0
        self.looking = False

    def step(self, now, passed, mouse, away):
        """Where each iris goes now: {"l": (x, y), "r": (x, y)}. mouse: its place on the screen;
        away: how far it is from each eye, sideways and down as her head is turned, in her
        heights. Each eye aims by itself: with the mouse between them she looks cross-eyed."""
        if mouse != self.mouse:
            self.mouse, self.moved = mouse, now
        far = math.hypot(*((l + r) / 2 for l, r in zip(away["l"], away["r"])))
        # a little further before she looks away again, so that she does not hesitate at the edge
        self.looking = far < self.reach * (1.1 if self.looking else 1.0) and now - self.moved < BORED
        share, shown = 1 - math.exp(-QUICK * passed), {}
        for side, (x, y) in away.items():
            much = 1 / max(FULL_LOOK, math.hypot(x, y)) if self.looking else 0.0
            target = x * much * SIDEWAYS, y * much * UPDOWN
            self.eyes[side] = tuple(at + (to - at) * share for at, to in zip(self.eyes[side], target))
            shown[side] = tuple(round(v * 20) / 20 for v in self.eyes[side])    # finer is not seen
        return shown


class Face:
    def __init__(self):
        self.next = None            # when the next blink starts
        self.mouth, self.since = None, 0.0

    def eyes(self, now):
        if self.next is None:
            self.next = now + random.uniform(*WAIT)
        into = now - self.next
        if into < 0:
            return None
        for long, look in BLINK:
            if into < long:
                return look
            into -= long
        self.next = now + random.uniform(*WAIT)
        return None

    def speaking(self, now, level):
        """level: None while silent, -1 when she speaks but the loudness is not known."""
        if level is None:
            self.mouth = None       # resting: the smile, at once
            return None
        if level < 0:
            look = ROUND[int(now / 0.14) % len(ROUND)]
        else:
            look = (REST if level < QUIET else
                    "mouth_half" if level < LOUD else "mouth_open")
        if look != self.mouth and (self.mouth is None or now - self.since >= HOLD):
            self.mouth, self.since = look, now
        return self.mouth

    def step(self, now, level):
        """The looks to show now; none of them is the face at rest."""
        return tuple(look for look in (self.eyes(now), self.speaking(now, level))
                     if look and look != REST)
