# name: bounce
# description: I bounce around the screens until you click me or say stop
# phrases: bounce, do a bounce, can you bounce, do bounce, do the DVD
# avatars: orb, picture
import common

SPEED = 320                             # pixels a second, each way


def start(me):
    me.way_x, me.way_y = 1, 1


def step(me, dt):
    hit_x, hit_y = me.move(me.way_x * SPEED * dt, me.way_y * SPEED * dt)
    if hit_x:
        me.way_x = -me.way_x
    if hit_y:
        me.way_y = -me.way_y
    if me.colour_number is None or hit_x or hit_y:
        me.next_colour()
    return True                         # until clicked or told to stop


if __name__ == "__main__":
    print(common.animate() or "Here I go.")
