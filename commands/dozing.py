# name: dozing
# description: I play the animation dozing
# phrases: dozing
# avatars: avatar
# Made by the avatar pose editor. You may change the lines above, such as the phrases you say for it.
import common


def start(me):
    me.play("dozing")


def step(me, dt):
    return me.playing(dt)


if __name__ == "__main__":
    print(common.animate())
