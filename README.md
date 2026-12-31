# Hiraya, a desktop assistant for Claude Code in the terminal

Hiraya is a desktop assistant for [Claude Code](https://claude.com/claude-code). Say "hey Hiraya", or "hey" and the name you chose (or hold the hotkey), speak, and your words are typed into Claude Code; the assistant reads the reply aloud. Speech recognition and the voice run on your PC.

> **You can change the name:** set `"name"` in `settings.json` to one that is easy for you, and the wake phrase follows it ("hey Hiraya" becomes "hey" and your name). You can also hold the hotkey (F8) and speak without saying any name.

https://github.com/user-attachments/assets/4a2f96d1-0f09-458a-91cb-174da8116c2d

Questions? See the [FAQ](FAQ.md).

**Asking Claude about Hiraya?** Start Claude Code in this folder. It then reads [CLAUDE.md](CLAUDE.md) by itself, which tells it how to install, test and change Hiraya safely. If you started it somewhere else, ask it to read the `CLAUDE.md` in this folder first.

## What you need

- Windows. It was built and tried on Windows 11. Other Windows versions haven't been tried, and non-Windows systems are not supported.
- Claude Code **in a terminal**. The assistant types into the terminal, so the desktop app, web app and IDE panels are not supported.
- Python 3.13 for the project's own libraries (3.15 was too new for `faster-whisper` in December 2026), and a `python` command (3.13 or newer) for `/hiraya` and the hooks.
- A microphone.
- An internet connection, once to download the libraries and the speech model, and as usual for Claude Code itself. After that, the speech recognition works offline.

## Install

Stuck? Open this folder in Claude Code and ask it to help you install.

1. Put this folder where it will stay. Use a path without spaces inside your own user folder, such as `C:\Users\you\ProjectHiraya` (here and below, put your user folder's name in place of `you`). A folder made directly under `C:\` can usually be changed by other accounts on the PC.
2. In the folder, make its virtual environment and install the libraries:

   ```
   py -3.13 -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```

3. Copy `settings.example.json` to `settings.json`.
4. Copy `skills\hiraya\SKILL.md` to `%USERPROFILE%\.claude\skills\hiraya\SKILL.md`, and in the copy replace every `{HIRAYA_DIR}` with the folder's path, written with `/` (`C:/Users/you/ProjectHiraya`).
5. Add these hooks to `%USERPROFILE%\.claude\settings.json`, with your own path, alongside any you already have.

   ```json
   {
     "hooks": {
       "UserPromptSubmit": [
         {"hooks": [{"type": "command", "command": "python", "args": ["C:\\Users\\you\\ProjectHiraya\\hooks\\prompt_hook.py"], "timeout": 10}]}
       ],
       "PreCompact": [
         {"hooks": [{"type": "command", "command": "python", "args": ["C:\\Users\\you\\ProjectHiraya\\hooks\\prompt_hook.py"], "timeout": 10}]}
       ],
       "SessionStart": [
         {"matcher": "compact", "hooks": [{"type": "command", "command": "python", "args": ["C:\\Users\\you\\ProjectHiraya\\hooks\\prompt_hook.py"], "timeout": 10}]}
       ],
       "Stop": [
         {"hooks": [{"type": "command", "command": "python", "args": ["C:\\Users\\you\\ProjectHiraya\\hooks\\speak_reply.py"], "timeout": 10}]}
       ],
       "Notification": [
         {"matcher": "permission_prompt", "hooks": [{"type": "command", "command": "python", "args": ["C:\\Users\\you\\ProjectHiraya\\hooks\\notify_hook.py"], "timeout": 10}]}
       ]
     }
   }
   ```

6. Start Claude Code and type `/hiraya`. The first start downloads the speech model, so it takes longer. If the assistant reports that it did not start, run `/hiraya --logs` and read today's log.

   ![The avatar beside Claude Code in a terminal, after the assistant's introduction](images/hiraya-introduction.png)

### A nicer voice (optional)

The assistant uses the Windows voice by default. For a [Piper](https://github.com/OHF-Voice/piper1-gpl) voice, run `.venv\Scripts\pip install piper-tts==1.9.2`, put the voice's `.onnx` and `.onnx.json` files in a `voices` folder here, and set `"voice_engine": "piper"` and `"piper_voice"` to the voice's name.

### Nvidia cards

Speech recognition runs on the processor. `"device": "cuda"` is meant for an Nvidia card with Nvidia's libraries installed, but **it has not been tested**. You can ask your own Claude to adjust it for your PC.

## Privacy

What you say is turned into text on your PC; no sound is sent anywhere. That text is then given to Claude Code like anything you type, so it goes to Anthropic under your own account's terms.

Everything Hiraya looks at on your PC, and why:

- **Microphone:** to hear you. See below for when it is open.
- **Keyboard:** only whether the hotkey is held. Other keys are not looked at or recorded.
- **Mouse:** where the pointer is, for the eyes that follow it and for "show my mouse". It is not recorded.
- **Claude Code's window:** the text on it, to see whether a question is waiting or a message is not sent yet, so nothing is typed at the wrong moment. Other windows are not read, apart from their size, place and title.
- **Claude Code's transcript of this session:** the hook takes the reply to read aloud from it, and the menu the name of the model in use.
- **Clipboard:** never read. When Claude Code started the assistant, your message is normally typed, so the clipboard is not touched. When it is pasted instead, it replaces what was there. See [Sending to Claude Code](#sending-to-claude-code).

Hiraya itself sends none of this anywhere and has no usage reports. One part goes online: `faster-whisper` downloads the speech model from Hugging Face the first time, or when you choose another `model`. After that, the copy on your PC is used.

The last reply is kept in two small files in the `hooks` folder, for "repeat" and "continue". The next spoken reply replaces it.

While Hiraya is running with `wake_word` on (the default), the microphone is always open so the assistant can hear the wake phrase, also in idle mode.

With `save_log` set to `true`, the words the assistant hears and says are also written to a log file. If that concerns you, set `save_log` to `false` (the default) and restart the assistant. Logs saved earlier stay in `log_folder` until they are older than `log_days` days or you delete them.

To keep the microphone closed except while you hold the hotkey, set `wake_word` to `false`. To close the assistant completely, say "goodbye" and its name ("goodbye hiraya").

## Commands

In Claude Code: `/hiraya` starts the assistant, `--exit` closes it, `--restart` closes and starts it again (to pick up changed settings), `--idle` stops listening, `--wake` listens again, `--repeat` says the last reply again, `--compact` compacts the session (needs `claude_compact_phrase`; `--compact "topic"` focuses the summary on it) `--mouse` (or `--pointer`) makes the avatar appear beside your mouse pointer, `--background` lets other windows cover the avatar and `--foreground` puts it back on top, `--logs` opens the log folder, `--pose-editor` (or `--editor`) opens the avatar pose editor, `--settings` opens the settings window and `--help` (or `--list`) shows all commands and reads their names. You can also just ask the assistant to restart.

## Settings

Copy `settings.example.json` to `settings.json` and edit your copy. Every setting is optional; the default is used when a setting is missing. Restart Hiraya after a change. Or use the settings window (`/hiraya --settings`, or Settings in the right-click menu): it explains and checks every setting, and keeps the file from before the last save as `settings.backup.json`. The settings window reads its explanations from this file, so keep it in the folder.

![The settings window](images/hiraya-settings.png)

### Name

| Setting | Default | What it does |
|---|---|---|
| `name` | `"Hiraya"` | What the assistant is called. `{name}` in any other setting stands for it, so the wake phrases, goodbye phrase, hint, marker and log name follow it. A name of two or three syllables that is an ordinary sound in your language is easiest to hear. The `/hiraya` command and file names stay the same |
| `persona` | `"{name} is you. ..."` | How Claude answers you: the text is given to Claude as written, so describe any character you like, such as a tsundere or a strictly professional secretary. Blank means no persona: plain Claude Code |

### Voice

| Setting | Default | What it does |
|---|---|---|
| `voice_engine` | `"sapi"` | `sapi` (Windows voice) or `piper` (install Piper and a voice yourself) |
| `voice` | `""` | Windows voice name; empty uses the system voice |
| `rate` | `0` | Speaking speed |
| `piper_voice` | `""` | Name of the [Piper voice](https://huggingface.co/rhasspy/piper-voices) you downloaded, such as `en_US-amy-medium`; check its licence before use. Empty: the Windows voice speaks |
| `ellipsis_pause` | `0.4` | Seconds of silence at "..." with the Piper voice; `0` turns it off |

### Speech recognition

| Setting | Default | What it does |
|---|---|---|
| `hotkey` | `"F8"` | Hold to talk: `F1` to `F12`, `pause` or `scrolllock` |
| `mic` | `null` | Microphone; `null` is the system default |
| `model` | `"small.en"` | [Whisper model](https://github.com/openai/whisper#available-models-and-languages); larger ones are slower and may be more accurate. How much slower depends on your computer |
| `device` | `"cpu"` | `cpu`, or `cuda` for an Nvidia card (needs Nvidia's libraries). Leave it on `cpu` for other cards, or ask your AI assistant |
| `language` | `"en"` | Spoken language (`.en` models are English only) |
| `beam_size` | `5` | Higher may be more accurate but slower; `1` is fastest |
| `prompt` | `"{name}."` | Hint that helps Whisper spell rare words |
| `words` | `[]` | Your own names and terms, added to the hint. Add words that are uncommon in English. Side effect: on noise or silence, Whisper may write one of them although nobody said it |
| `beep` | `true` | Beeps around a hotkey recording and after a spoken message |
| `max_seconds` | `60` | Longest recording, in seconds |

### Wake word and listening

| Setting | Default | What it does |
|---|---|---|
| `wake_word` | `true` | `false`: hotkey only, and the microphone opens only while the key is held |
| `wake_phrases` | `["hey {name}", "hi {name}", "{name}"]` | Phrases that wake the assistant |
| `wake_threshold` | `0.75` | 0 to 1; higher is stricter |
| `listening_sound_level` | `0.01` | Quietest sound counted as speech |
| `wake_phrase_level` | `0.01` | Quietest sound that can wake the assistant while idle; raise it (for example `0.02`) if noises do that. Values below `listening_sound_level` have no effect |
| `wake_silence` | `1.0` | Seconds of quiet before the check for the wake phrase |
| `message_silence` | `3` | Seconds of quiet that end your message |
| `listening_duration` | `"2m"` | How long listening goes on without the wake phrase (`30s`, `2m`, `1h`) |
| `min_sound` | `0.3` | Seconds of sound needed, so knocks are ignored |
| `skip_silence` | `true` | Leaves out the parts without a voice before Whisper listens. Without this, Whisper tends to write "Thank you." for silence or a breath. Set it to `false` if soft words get lost |

### Noisy places

Whisper can take noises (cutlery, humming, voices nearby) for words. Some things to try:

- Use a headset or a microphone close to your mouth.
- Lower the microphone's input volume in Windows sound settings, or try the noise suppression that comes with your microphone, sound card or graphics card.
- Raise `listening_sound_level` and `wake_phrase_level`, for example to `0.02`.
- Set `wake_word` to `false` and hold the hotkey while you speak.
- Mute the microphone when you are not talking to the assistant.

If that is not enough, another speech-to-text library may suit your room better. This needs changes to the code (`listen.py`), so ask your AI assistant.

### Spoken commands

Say one of these as the whole sentence.

| Setting | Default | What it does |
|---|---|---|
| `repeat_words` | `["please repeat", "repeat", "repeat that"]` | Reads the last reply again. A request that is not recognised goes to Claude, which can run `--repeat` |
| `continue_words` | `["continue", "proceed"]` | Reads on in the last reply; how far is the next setting |
| `continue_reads_rest` | `true` | On: continue reads all the rest of the reply. Off: it reads as many paragraphs as set in Spoken lines > Spoken paragraphs (`spoken_paragraphs`), and you can say continue again |
| `help_words` | `["show commands", "list your commands", "what are your commands"]` | Reads the command names; the list with explanations is shown in the log window |
| `mouse_words` | `["show my mouse", "show my pointer", "point to my pointer", "where is my mouse"]` | The avatar appears beside the mouse pointer |
| `background_words` | `["go to the background", "go to background", "hide yourself", "can you hide yourself", "can you please hide yourself"]` | Other windows can cover the avatar |
| `foreground_words` | `["go to the foreground", "go to foreground", "show yourself", "can you show yourself", "can you please show yourself"]` | The avatar stays on top again |
| `stop_words` | `["stop", "please stop"]` | Ends a moving command (bounce, cartwheel); heard only while one is running |
| `idle_words` | `["go idle", "you can go idle", "that's all from me", "that's all for me"]` | Stops listening until the next wake phrase |
| `restart_words` | `["restart yourself", "can you restart yourself", "please restart yourself"]` | Closes the assistant and starts it again, to pick up changed settings and code |
| `exit_words` | `["goodbye {name}"]` | Closes the assistant |
| `override_commands` | `false` | `true`: a file in `commands` named like a built-in command replaces it |
| `claude_exit_phrase` | `""` | A phrase such as `"close this session"` lets your voice close Claude Code: said alone and exactly, it types `/exit` and presses Enter, even with `autosend` off. Blank turns it off |
| `claude_compact_phrase` | `""` | A phrase such as `"please compact session"` types `/compact` and presses Enter, like the exit phrase. Add "focus on ..." after it to say what the summary should keep. Blank turns it off |
| `claude_compact_keep` | `"{persona}"` | Added to that `/compact`, so the summary keeps it. `{persona}` stands for the `persona` setting. Blank adds nothing |
| `compact_wait_seconds` | `300` | After a compact is asked for, another one by voice, menu or `--compact` is refused until Claude Code reports it is done (needs the `SessionStart` hook above), or for this long |
| `intent_backup` | `true` | Gives Claude the list of commands, so it can ask "Do you mean go idle?" when one is missed. Uses a few tokens. The `persona` is given either way |
| `intent_refresh` | `30` | Gives the persona and list again after this many spoken messages; `0` only at start, on a change and after a compaction (which needs `hooks/prompt_hook.py` as a `PreCompact` hook too) |

### Sending to Claude Code

| Setting | Default | What it does |
|---|---|---|
| `marker` | `"[{name} heard]"` | Marks a message as spoken |
| `autosend` | `false` | Presses Enter for you |
| `send_direct` | `true` | Types into Claude Code even when another window has focus |
| `mishear_check` | `true` | Asks Claude to confirm unclear or risky voice requests. Turning it off saves tokens but removes that safeguard |

**Where your words go.** Started with `/hiraya`, Hiraya types your message into the Claude Code that started it, whichever window is in front. If that fails, nothing is pasted somewhere else: you hear "That was not sent. Please say it again."

If Hiraya was not started by Claude Code, it cannot know where to type. It warns you once at the start and does not send what the open microphone hears. Hold the hotkey instead: click into the window you want, hold the key and speak, and your words are pasted there. Enter is never pressed then, even with `autosend` on.

Your words are also pasted into the window in front, without Enter, when `send_direct` is `false`, or when `autosend` is off and there is a digit in them (a typed digit could pick an answer in a question).

**After a Claude Code update, test this once.** Hiraya reads the terminal to see whether a question is open, and goes by how Claude Code words its questions today. If an update changes that, Hiraya may not recognise a permission question, and with `autosend` on, your words and Enter could answer it by accident. To test: let Claude Code ask for a permission, then say something. You should hear the `permission_line`. If your words are typed instead, set `autosend` to `false` and ask Claude to update `has_question()` in `terminal.py`.

### Spoken lines

| Setting | Default | When it is said |
|---|---|---|
| `spoken_paragraphs` | `1` | How many paragraphs of a reply are read aloud before saying there is more; `0` reads them all. Say one of the Continue words (`continue_words`) to hear more. Code and tables are never read |
| `boot_line` | the `wake_line` | At start. The example file has its own greeting, with a reminder to test after a Claude Code update; shorten it once you know |
| `help_line` | `"Here are my commands."` | Before the command names are read |
| `mouse_line` | `"Here is your pointer."` | When the avatar goes to your pointer |
| `no_avatar_line` | `"I have no avatar to show you with."` | When `avatar` is `none` |
| `background_line` | `"Going to the background."` | When sent to the background |
| `foreground_line` | `"Here I am."` | When brought back on top |
| `wake_line` | `"Listening."` | When you say only the wake phrase |
| `compact_wait_line` | `"Please wait a while before using compact again."` | When a compact is asked for too soon |
| `idling_line` | `"Please call me again if you need anything."` | When going idle (listening stops) |
| `restart_line` | `"I've restarted and I'm ready."` | After a restart; said at the start of the reply, if one is coming |
| `end_line` | `"That's all."` | After reading the rest of a reply |
| `nothing_line` | `"There is nothing more to read."` | When there is nothing left to read |
| `more_line` | `"There is more on the screen."` | When a reply continues on screen |
| `illustration_line` | `"An illustration is on the screen."` | When a reply has code, a table or a diagram |
| `permission_line` | `"Permission needed. Please look at the screen."` | When Claude Code is asking a question |
| `panel_line` | `"Another screen is open in the terminal. Please close it first."` | When you speak while a screen such as `/usage` covers the prompt |
| `exit_line` | `"Goodbye, hope to see you again."` | When the assistant closes |

### Avatar and menu

Choose an avatar that reacts to the assistant's voice. Round and picture avatars pulse steadily with the Windows voice. Drag it to move it. Right-click it for a menu: Settings (`settings.json` in a text editor, or the settings window), Commands (the built-in ones, Check usage, which types `/usage`, Clear Claude Code and Exit Claude Code, which both ask you to confirm, and yours that fit the avatar), Go idle or Wake up Assistant, Background Assistant or Foreground Assistant, and Exit Assistant. The tall avatar also has Avatar pose editor, and with `menu_models` or `menu_skills` set there are Model and Skills.

![The avatar's right-click menu](images/hiraya-menu.png)

| Setting | Default | What it does |
|---|---|---|
| `avatar` | `"chibi"` | `orb` (a small floating circle), `chibi` (a small figure in one picture), `avatar` (the tall one with movable parts), `none` for voice only, or the name of your own folder in `avatars` holding `idle.png` (8-bit PNG with a transparent background, about 512 x 512, at most 2048). Every such folder is a choice, so you can add your own. `temp` is for trying out a picture: put an `idle.png` in `avatars/temp` and choose it here. Git ignores that folder, so the picture stays with you |
| `orb_color` | `"#5ab4ff"` | Its colour, as `#rrggbb` |
| `orb_size` | `320` | Width in pixels, glow included (60 to 600) |
| `avatar_height` | `0.5` | Only for the avatar folder `avatar` (the one with movable parts): its share of the screen's height (0.2 to 1). It has no glow: its hair swings when moved, it blinks, and its mouth follows the voice. Moving commands written for `picture` leave it alone |
| `default_pose` | `"standing"` | Only for the avatar folder `avatar`: the pose from the avatar pose editor to stand in. Animations start and end there. Without such a pose the arms are out |
| `look_at_mouse` | `0.3` | Only for the avatar folder `avatar`: the eyes follow the mouse when it is this near to them, counted in heights of the avatar. Shortly after the mouse stops, they look ahead again. `0` turns it off |
| `menu_commands` | all | **Command names** (files in `commands`, without `.py`). Which of your commands are in the right-click menu, and in what order: `["wave", "bounce"]`. Others still work when you say or type them. `[]` shows none |
| `menu_models` | `[]` | Adds Model to the right-click menu, with these names: `["opus", "sonnet"]`. Choosing one types `/model opus` and Enter into Claude Code, which also makes it the default for new sessions. The menu shows the model in use, and marks it if it is in the list. Empty: no such menu |
| `menu_skills` | `[]` | The same for Skills: `["code-review"]` types `/code-review` and Enter. Any command you can type after a slash works, your own skills too. Nothing is typed while a question waits or an unsent message is in the prompt |
| `idle_animations` | `[]` | **Animation names** (files in `animate`, without `.json`), such as `heart making`; no command is needed. Only for the avatar folder `avatar`: animations from the avatar pose editor that are played by themselves now and then in idle mode (not while listening), always silently. A click or waking the assistant stops one. Empty: none |
| `idle_min_seconds` | `20` | The shortest quiet time before an idle animation |
| `idle_max_seconds` | `60` | The longest quiet time before an idle animation; the wait is chosen at random between the two |
| `talking_gestures` | `[]` | **Animation names** (files in `animate`, without `.json`); no command is needed. Only for the avatar folder `avatar`: animations played now and then during a long reply, without their lines; the mouth follows the voice. Empty: none |
| `talking_gesture_after_seconds` | `6` | How long the talking goes on before the first gesture, so short replies get none. With the Piper voice, a gesture is only started if it ends before the talking does |
| `talking_gesture_rest_seconds` | `5` | The pause after a talking gesture before the next one |
| `listening_gestures` | `[]` | **Animation names** (files in `animate`, without `.json`); no command is needed. Animations played now and then while listening, such as a nod. Empty: none |
| `listening_gesture_min_seconds` | `4` | The shortest wait before a listening gesture |
| `listening_gesture_max_seconds` | `12` | The longest wait before a listening gesture |
| `startup_command` | `""` | **Command name** (a file in `commands`, without `.py`) to run at the start; empty runs nothing. For a different one for each avatar: `{"chibi": "bounce", "avatar": "wave"}` |
| `orb_position` | `"terminal"` | `terminal`: appears in the middle of Claude Code's window at the start (or else of the window in front). `last`: where you last dragged it |
| `point_seconds` | `5` | How long it stays beside the pointer before going back; `0` stays there. The avatar with movable parts holds an open hand under the pointer |

### Window and logs

| Setting | Default | What it does |
|---|---|---|
| `show_window` | `true` | Shows the log window |
| `save_log` | `false` | `true` also saves the words heard and said |
| `log_days` | `7` | Deletes older logs; `0` keeps all |
| `log_folder` | `"logs"` | Where logs go. Keep it out of cloud sync |
| `log_name` | `"{name}"` | Start of the log file name |

## Avatar

### The avatar pose editor

![The avatar pose editor, with the dozing animation on the timeline](images/hiraya-pose-editor.png)

`/hiraya --pose-editor` opens a window where you pose the avatar with movable parts (the avatar folder `avatar`). Drag a part to turn it, or type its angle; choose hands, eyes and mouth; and lay a picture over or under the avatar to copy a pose from. Poses are saved in the `poses` folder, one JSON file each. Search filters the list, and Rename (or F2) also changes the name in the animations that use the pose. The assistant does not have to be running. To place a part more exactly than the editor can, edit `moves` in the pose file by hand; the curtsy is an example, explained in `commands/curtsy.py`.

The timeline at the bottom puts poses one after another. Choose a pose in the list and add it at a time, drag it to another time, and press Play; the movement in between is worked out for you. In "Says" you can type a line and the time to say it (the voice needs a moment to process, so a line at the very start may be heard a little late); leave it empty for a silent animation. It is not said while the assistant is already talking, nor when the animation is the `startup_command`. Snap saves the moment at the red line as a new pose and puts it on the timeline there, so you can change something halfway, such as the eyes. Insert animation puts a copy of a saved animation in, for example a countdown before a dance. Changing a pose changes every animation that uses it. In "You say", under the timeline, type the phrases that play the animation, with commas between, such as `heart, do a heart`; they are saved with it. Left empty for a new animation, its name is the phrase. Animations are saved in the `animate` folder, and saving one also makes a command in `commands` that plays it: the animation "My dance" becomes `/hiraya --my-dance`. The "Command" box shows the name of that file without `.py`. To rename the command, type another name there and save; spaces become dashes. If you listed the old name in `menu_commands`, change it there too. The phrases you can say for it are at the top of that file, and you may change them.

**Sharing an animation:** choose it in the Animations list and press Export. You get one JSON file with the animation, the poses it uses, its line and its phrases. The other person presses Import and chooses that file. To share only poses, put them in an animation and export that. The file holds no code: the command that plays the animation is made new on the computer that imports it. Import shows what is in the file before it adds anything, and replaces nothing: a different pose with the same name gets a new name.

### Your own avatar

**One still picture** (easiest): make a folder in `avatars`, for example `avatars\mine`, put a picture named `idle.png` in it (1024 x 1024, see-through background) and set `"avatar": "mine"`. It does not blink or move its arms.

**The moving avatar** is made of many small pictures in `avatars\avatar\front`, one for each body part, hand shape, eye and mouth. Copy that folder somewhere safe first, then pick how far to go:

- **Repaint** (no numbers to change): draw over a part and save it under the same name, at the same size in pixels. It stays where it was. Good for hair colour, clothes, eyes or skin.
- **New shapes:** when a picture's size or shape changes, edit `rig.json` in the same folder. All numbers are pixels on a 2240 x 2240 square that holds the whole figure:
  - `x` and `y`: where the top left corner of the picture goes.
  - `pivot`: the joint the part turns around (shoulder, elbow, knee and so on).
  - `looks`: the pictures that replace a part for a while (other hands, closed eyes, open mouths), each with its own `x` and `y`.
  - `bend` (hair): `end` is the height of the lowest point of the hair, `half` half its width.
  - `size` is the square, `figure` the height of the figure on it.

Tip for drawing: use one large canvas (for example 4096 x 4096) with every part on its own layer, already in its place. Then you know where each one belongs: shrink the whole drawing to the 2240 square, crop each layer to what is drawn on it, and write the top left corner of the crop into `rig.json`. Keep the file names and part names, so the existing poses and animations still work; a figure with other proportions may need its poses adjusted in the pose editor. Restart (`/hiraya --restart`) to see the changes.

### Your own commands

`commands/cartwheel.py` is included as a sample: say "cartwheel" or type `/hiraya --cartwheel` and the avatar rolls sideways three times. It works with picture avatars such as `chibi`, not with the tall one or the orb. Copy it, give the copy your own name, and change its header and code to make a new command.

`commands/bounce.py` is another: the avatar bounces around your screens, changing colour at each edge (in front, the window you are working in counts as an edge too; if it leaves no room, the avatar waits behind it), until you click it, say "stop" (setting `stop_words`) or ask for it again. It works with picture avatars and the orb, not with the tall one.

Put a Python file in the `commands` folder: `commands\dance.py` becomes `/hiraya --dance`. Comment lines at the top describe it, and what it prints is what the assistant says:

```python
# name: dance
# description: I turn around twice on the spot
# phrases: dance, do a dance
# avatars: picture
import math

import common


def start(me):                  # optional, runs once
    me.time = 0.0


def step(me, dt):               # about 60 times a second; dt: seconds since the last call
    me.time += dt
    me.turn(2 * math.pi * me.time)
    return me.time < 2          # False ends it


if __name__ == "__main__":
    print(common.animate() or "Watch this.")
```

A command that only says something needs just the header and a `print`. To move the avatar, give it `step(me, dt)` and call `common.animate()` as above; no change to Hiraya and no restart is needed. `me` offers:

| `me` | What it does |
|---|---|
| `x`, `y`, `size`, `screens` | Where the avatar's square window is, its width, and each screen as `(left, top, right, bottom)` |
| `move(dx, dy, avoid_window=True)` | Moves in pixels, stopping at screen edges and at the window you work in; returns `(blocked sideways, blocked up or down)` |
| `turn(angle)` | Turns the picture (radians, clockwise; `0` is upright) |
| `next_colour()` | Changes colour |
| `play(name)`, then `playing(dt)` in each step | Plays an animation saved in the avatar pose editor (the avatar with movable parts only); `playing` returns `False` at the end |

Keep your own values on `me` under other names, as `me.time` above. It runs until `step` returns `False`, you click the avatar or say "stop", or you ask for it again. It runs inside the avatar, so `step` must return quickly: a loop that never ends freezes the avatar until a restart. A mistake in it ends only that command (see the log). The `avatars` line is optional: `picture` (any avatar with an image), `orb`, or folder names in `avatars`; the command is listed and runs only for those. A file with a built-in command's name is ignored unless `override_commands` is `true`. **A script can do anything on your PC: only add one you have read or trust.**

To run one of your commands each time the assistant starts, put its name in the setting `startup_command` (`"bounce"` for `commands\bounce.py`), or one for each avatar (`{"chibi": "bounce", "avatar": "wave"}`). It runs once the avatar is on screen, not on `--restart`, and what it prints is not said, so as not to cut off the greeting. A command that does not fit your avatar is skipped quietly.

## Disclaimer

Hiraya is a project made for fun, shared free for you to enjoy. It comes as is, with no warranty, so please use it at your own discretion. If you change it or use it in ways it wasn't meant for, that part is your responsibility. **Again, scripts can do anything on your PC: only add ones you have read or trust. Ask your Claude Code for help in reviewing them.**

## Issues and suggestions

Found a problem? Please let me know by opening an issue on this project's GitHub page, though a fix is not guaranteed. Say what you did, what happened and what you expected. The log can help (`--logs` opens its folder), but it may contain what was said, so read it first and remove anything private.

Suggestions are welcome in the same place, fun ones too.

This is a project made for fun, in spare time. You are welcome to change your own copy; the licence allows it. If you want a fix right away, your Claude Code is the best choice for it.

## Licences

Hiraya's code is under the MIT licence; see the `LICENSE` file. The artwork in the `avatars` folder is under Creative Commons Attribution 4.0 (CC BY 4.0); see `avatars/LICENSE.md`.

The parts the assistant uses are not included here and have their own licences; check them before you share or sell anything that contains them:

| Part | Used for | Licence, as its project states it |
|---|---|---|
| [`faster-whisper`](https://github.com/SYSTRAN/faster-whisper) | Speech to text | MIT |
| [Whisper models](https://github.com/openai/whisper) by OpenAI | Speech to text | MIT |
| `sounddevice` | Recording | MIT |
| [`piper-tts`](https://github.com/OHF-Voice/piper1-gpl) (optional) | Voice | GPL-3.0; the assistant runs it as a separate program |
| [Piper voices](https://huggingface.co/rhasspy/piper-voices) (optional) | Voice | Differs from voice to voice; read each voice's card. [Listen to samples](https://rhasspy.github.io/piper-samples/) |
