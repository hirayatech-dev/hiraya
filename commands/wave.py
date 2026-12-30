# name: wave
# description: I wave my right arm
# phrases: wave, wave at me, can you wave, do a wave
# avatars: avatar
# Made by the avatar pose editor. You may change the lines above, such as the phrases you say for it.
import common


def start(me):
    me.play("waving")


def step(me, dt):
    return me.playing(dt)


if __name__ == "__main__":
    print(common.animate())
