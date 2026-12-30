# name: cartwheel
# description: I roll sideways, three turns
# phrases: cartwheel, do a cartwheel, can you do a cartwheel
# avatars: picture
import math

import common

TURNS = 3
SECONDS = 1.0                           # one turn
TRAVEL = 1.0                            # avatar widths sideways per turn


def start(me):
    me.time = 0.0
    right = max(screen[2] for screen in me.screens) - me.size - me.x
    left = me.x - min(screen[0] for screen in me.screens)
    me.side = 1 if right >= left else -1        # towards the side with more room


def step(me, dt):
    me.time += dt
    me.turn(me.side * 2 * math.pi * me.time / SECONDS)
    me.move(me.side * TRAVEL * me.size * dt / SECONDS, 0, avoid_window=False)
    return me.time < TURNS * SECONDS


if __name__ == "__main__":
    print(common.animate() or "Here I go.")
