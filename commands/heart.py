# name: heart
# description: I play the animation heart making
# phrases: heart, do a heart, make a heart, can you do a heart, can you make a heart
# avatars: avatar
# Made by the avatar pose editor. You may change the lines above, such as the phrases you say for it.
import common


def start(me):
    me.play("heart making")


def step(me, dt):
    return me.playing(dt)


if __name__ == "__main__":
    print(common.animate())
