# name: curtsy
# description: I play the animation curtsying
# phrases: curtsy, do a curtsy, can you curtsy, curtsying
# avatars: avatar
# Made by the avatar pose editor. You may change the lines above, such as the phrases you say for it.
import common

# Tip: this curtsy also shifts a part that the pose editor cannot drag.
# In the poses "curtsy 10", "curtsy 20" and "curtsy 30", "moves" lifts the back shin, for example:
#     "moves": {"leg_l_front": [0.0, -7.0]}
# The numbers are x and y in hundredths of the figure's height; a negative y is up.
# You can do the same in your own pose files, for any part, to place it more precisely.


def start(me):
    me.play("curtsying")


def step(me, dt):
    return me.playing(dt)


if __name__ == "__main__":
    print(common.animate())
