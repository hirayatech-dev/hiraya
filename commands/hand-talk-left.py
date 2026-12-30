# name: hand talk left
# description: I play the animation hand talking left
# phrases: hand talk left
# avatars: avatar
# Made by the avatar pose editor. You may change the lines above, such as the phrases you say for it.
import common


def start(me):
    me.play("hand talking left")


def step(me, dt):
    return me.playing(dt)


if __name__ == "__main__":
    print(common.animate())
