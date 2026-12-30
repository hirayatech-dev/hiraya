# Project Hiraya

A desktop assistant for Claude Code. `README.md` is the source for installing, using and configuring it; read it before answering questions or changing things. `FAQ.md` answers common questions; keep both in step when something changes.

**When you help someone install Hiraya, first ask whether they want to change the name.** Do this before any other step, and only while there is no `settings.json` yet. Hiraya is a word from the Philippines that may be hard to say or to recognise in some accents, and the wake phrase uses it ("hey Hiraya"). If they choose another name, put it in `"name"` in their new `settings.json`; do not change it in the code or in `settings.example.json`.

**Offer to do the install for them.** Follow "Install" in the README step by step, with these rules:

- Ask before each step that installs something or changes a file outside this folder, and say what it does.
- Fill in this folder's real path yourself, in the skill file and in the hooks.
- The hooks go in the user's own `%USERPROFILE%\.claude\settings.json`. Read that file first, keep a copy of it, and add the hooks to what is there. Never replace hooks or other settings the user already has. Check afterwards that the file is still valid JSON.
- At the end, tell them to restart Claude Code and type `/hiraya`.

- Windows-only code lives in `windows.py`, `windows_orb.py`, `windows_draw.py` and `terminal.py`.
- `settings_file.py` reads `settings.json` for every other file: use `settings_file.load()`.
- A new setting goes in `settings.example.json` and the README table; `settings_editor.py` (`/hiraya --settings`) then shows it by itself. `settings.json` is the user's own file and is not committed.
- `editor.py` is the avatar pose editor (`/hiraya --pose-editor`); `timeline.py` is its timeline. `poses.py` explains the files in `poses/`, `animations.py` those in `animate/`. `share.py` exports and imports an animation as one JSON file without code; the file comes from strangers, so keep its checks.
- Two kinds of names in the settings: `menu_commands` and `startup_command` take command names (files in `commands/`, without `.py`); `idle_animations`, `talking_gestures` and `listening_gestures` take animation names (files in `animate/`, without `.json`) and need no command. They can differ: the command `wave` plays the animation `waving`.
- User commands are files in `commands/`; `user_commands.py` explains their header.
- `.venv` holds the libraries for `listen.py`. Do not install anything without the user's permission.
- After changing code or settings, restart with `/hiraya --restart`.

## When Hiraya does not hear the user

Follow "The assistant does not hear me" in `FAQ.md`. A person has to speak during these tests, so say "I am starting the test now, please say something for five seconds" before you run `listen.py --test`; else it records silence and seems to show a broken microphone. `listen.py --wake` never ends by itself: ask the user to run it in their own terminal. `--devices` you can run at any time.

## Remind the user: test after a Claude Code update

At the start of each session in this folder, remind the user in one short line: after a Claude Code update, check that Hiraya still notices permission questions. The test is in the README, under "Sending to Claude Code".

`has_question()`, `has_panel()` and `has_draft()` in `terminal.py` recognise Claude Code's screen by its wording and layout, so an update can break them. A missed question is the serious one: with `autosend` on, Hiraya could type into it and press Enter, and so approve something. If the test fails, tell the user to set `autosend` to `false` first, then fix the function to match the new screen, and test again. Never loosen these checks to make typing work.

## Making a PNG of the avatar

To save a pose of the avatar with movable parts as one still picture, for example a new `avatars/avatar/idle.png` after they redrew parts, draw a saved pose from the parts and write it with `Picture.save` in `windows_draw.py`. Run this in the project folder, with a pose name from `poses/` and a file name of their choice:

```python
import poses, rig, windows_draw

FRONT, HEIGHT = "avatars/avatar/front", 980         # her height in the picture, in pixels
pose = poses.load("standing")
her = rig.load(FRONT, rig.window_size(FRONT, HEIGHT))
her.draw(pose["angles"], pose["looks"], pose["moves"], pose["front"], pose["top"], pose["leg"])
side, edge = 1024, (her.out.wide - 1024) / 2        # cut a square out of the middle
picture = windows_draw.Picture(side, side, windows_draw.FINE)
picture.draw(her.out.image, (0, 0, side, side), (edge, edge, side, side))
picture.save("avatar.png")                          # the background is see-through
```

Look at the result before you use it: raised arms may need a wider `side`. Ask before replacing a picture that is there.

## Adding a command for the user

Make it plug and play: one new file `commands/<word>.py`, without changing Hiraya's own code. No restart is needed. Change the core only if the functions below cannot do it, and tell the user first, as such edits may clash with later versions. Show the user what the file does; it can do anything on their PC.

Header, as comment lines at the top: `# name:`, `# description:`, `# phrases:` (comma separated, spoken), and optionally `# avatars:` (`picture`, `orb` or folder names). A command that only speaks is the header and a `print`.

A command that moves the avatar also has `step(me, dt)` and ends with `if __name__ == "__main__": print(common.animate() or "Here I go.")`. See `commands/bounce.py` and `commands/cartwheel.py`.

Offered functions:

| Function | What it does |
|---|---|
| `start(me)` (yours, optional) | Runs once before the first step |
| `step(me, dt)` (yours) | Runs about 60 times a second, `dt` in seconds; return `False` to end. Must return quickly |
| `me.x`, `me.y`, `me.size`, `me.screens` | Where the avatar's square window is, its width, each screen as `(left, top, right, bottom)` |
| `me.move(dx, dy, avoid_window=True)` | Moves in pixels, stops at screen edges and the window worked in; returns `(blocked sideways, blocked up or down)` |
| `me.turn(angle)` | Turns the picture, radians clockwise, `0` upright |
| `me.next_colour()` | Changes colour |
| `common.animate()` | Starts this file's movement; asked again, stops it |
| `common.say(text)`, `print(text)` | `print` in `__main__` is what she says; `say` speaks during a movement |

Keep your own values on `me` under other names (`me.time`). A click or "stop" ends a movement. When a new function is added to the core, list it here and in the README.
