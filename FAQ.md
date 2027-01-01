# Frequently asked questions

Installing and every setting are explained in the [README](README.md).

## Talking to your assistant

### Why does the assistant not answer unless I say the wake phrase?

The assistant only listens freely for a while after speaking (setting `listening_duration`). After that it waits for the wake phrase, "hey Hiraya" (or "hey" and the name you chose), so it does not react to every conversation in the room. You can also hold the hotkey (F8) and talk without a wake phrase.

### The assistant does not recognise it when I say "Hiraya". What can I do?

Set `"name"` in `settings.json` to a name that is easy for you, and restart the assistant with `/hiraya --restart`. Or use the settings editor (`/hiraya --settings`): update the name and click "Save and restart". The wake phrase follows the name. You can also change `wake_phrases` to phrases without a name. Just be careful not to choose a common phrase, or the assistant may wake by accident.

### The assistant heard something different from what I said.

Speech recognition makes mistakes, more so with noise, an accent or a blocked nose. Things that help:

- Add names and uncommon words you use to `words` in the settings.
- Try a larger `model`. It is slower, but may be more accurate.
- See "Noisy places" in the README.

A spoken command must match one of its phrases. If it does not, the message goes to Claude, who may ask whether you meant the command.

### Can a misheard word do damage?

It can. What you say becomes a message to Claude Code, and Claude Code can change and delete files. The assistant tells Claude that a message was spoken and to confirm before editing or deleting, but that is an instruction, not a lock. So:

- Keep Claude Code's permission questions on if you can. Never use bypass permissions mode with your voice. If you use auto mode, set up deny rules first and keep backups.
- If you'd rather not set up rules (not recommended), leave auto mode off.
- Leave `autosend` on `false` to read each message before you press Enter, especially if you allow Claude Code to modify your files.
- Keep backups, or use git, for anything you would miss.

## Privacy and cost

### Is my voice sent anywhere?

No. Your speech is turned into text on your own PC. That text then goes to Claude Code, like anything you type. See "Privacy" in the README.

### Does the assistant use extra tokens?

A little. Each spoken message adds a short note for Claude, about 130 tokens. The list of spoken commands, about 500 tokens, is added when the assistant starts, after a compact, when it changes, and once every 30 spoken messages. To save some, set `mishear_check` or `intent_backup` to `false`, or raise `intent_refresh`. These numbers are estimates.

### I want to type, but hear the answer. What is the cheapest way?

Start your message with the marker, for example `[hiraya heard] what does this file do?`. The assistant reads the answer aloud, just as if you had spoken.

`/hiraya` followed by a question does the same, but it adds the whole skill text to the conversation every time, more than a thousand tokens. Use `/hiraya` to start the assistant, and the marker after that.

The marker has the assistant's name in it. If you changed the name, use yours: with the name Claude it is `[Claude heard]`. The setting is called `marker`, and capital letters do not matter.

### Do I need to pay for anything besides Claude Code?

No. The speech recognition and the voices the assistant uses are free and run on your PC.

## Voice and speech recognition

### What turns my speech into text?

[Whisper](https://github.com/openai/whisper), a model by OpenAI, run by [faster-whisper](https://github.com/SYSTRAN/faster-whisper). The model is downloaded once, at the first start.

### The assistant does not speak. What can I check?

1. In the project folder, run `python voice.py`. It lists the Windows voices on your PC and says one sentence.
2. **You hear the sentence:** the voice works, so the replies do not reach it. Check that the hooks from step 5 of "Install" in the README are in your Claude Code settings, and restart Claude Code. Remember that only answers to spoken messages, to `/hiraya` with a question, and to messages with the marker are read aloud.
3. **You hear nothing:** check the volume and which speaker Windows uses. Then open the logs with `/hiraya --logs` and look for a line that starts with "voice problem". It says what went wrong.

You can also start Claude Code in this folder and ask it to guide you through these checks.

### Whose voice is it, and can I change it?

By default it is the voice that comes with Windows. You can choose another Windows voice (`voice`), or install [Piper](https://github.com/OHF-Voice/piper1-gpl) for a more natural one. See "A nicer voice" in the README.

### The assistant does not hear me, or does not react. What can I check?

There are three small tests. They are not `/hiraya` commands: open a terminal in the project folder and run them there. Nothing you say in them is sent to Claude or typed anywhere.

```
.venv\Scripts\python listen.py --devices    lists the microphones
.venv\Scripts\python listen.py --test       records 5 seconds and shows what was heard
.venv\Scripts\python listen.py --wake       tries the wake phrase; Ctrl+C stops it
```

1. Start with `--test` and say a sentence. "Too quiet" means that the microphone is muted or that it is the wrong one. Choose another from the `--devices` list, and put its number in the setting `mic`.
2. Then try `--wake` and say "hey" and the name a few times. It shows a score from 0 to 1. If yours is always a little below the limit (0.75), lower `wake_threshold` a bit, or choose a name that is easier to recognise in your accent.
3. If both work, the log says what happened: `/hiraya --logs` opens its folder. "Only 0.09 s of sound, ignored" means that the sound was too short or too quiet to be speech.

You can also start Claude Code in this folder and ask it to guide you through these checks.

## Animations and commands

### Why is the command called `wave` but the animation `waving`?

They are two different things. An animation is a file in `animate`, made in the avatar pose editor. A command is a file in `commands`, and it can play an animation. The names may be the same, but do not have to be.

- `menu_commands` and `startup_command` use **command** names.
- `idle_animations`, `talking_gestures` and `listening_gestures` use **animation** names.

### How do I change the phrase that plays an animation?

Load it in the avatar pose editor (`/hiraya --pose-editor`) and type the phrases in "You say", with commas between them. Then save. You can also change the `# phrases:` line at the top of the command's file.

### How do I share an animation, and is it safe to import one?

Use Export and Import in the avatar pose editor. You share one JSON file: the animation, its poses, the line and the phrases. That is only data, no code. The Python command that plays it is not in the file; it is made new on the computer that imports it. The file is also checked before anything is added. Look at the line and the phrases that Import shows you, because the assistant will say that line and react to those phrases. This is only for animations: a command file (`.py`) that someone sends you can do anything on your PC, so read it before you use it.

### A command says it does not work with this avatar.

Each command says which avatars it is for. `bounce` moves a picture or the orb, `cartwheel` only a picture; `wave`, `heart` and the other animations need the avatar with movable parts (`"avatar": "avatar"`).

## HirayaTech

### Why a desktop assistant?

There is a saying that laziness is the father of innovation. But kidding aside, using this helps me make code changes for some personal projects and organize my ideas while I do other tasks, since I might forget those ideas if I don't jot them down.

But I had fun during development, so the features kept on increasing (scope creep!) until the app ended up as what you see in the screenshots in the README.

### Why 'Hiraya'?

Hiraya is a word from the Philippines which means 'imagination'. I am fond of the word and also think that software development and imagination can go hand in hand.

### Any problems with using the desktop assistant?

Since English is not my primary language, the app sometimes mishears my pronunciation. But Claude mostly understands my intention from the context. When a transcribed word doesn't fit the context, the assistant's hooks have Claude confirm my intention before acting on my instructions.

In my personal setup, I use auto mode, and I haven't had any problems using the desktop assistant, aside from it occasionally confirming what I meant. The allow and deny lists in my Claude settings.json are set up so that even in auto mode, it is much less likely to accidentally harm my machine.

### Has your token consumption increased?

To be honest, I haven't noticed any change, though I am not a heavy user (I don't run out of tokens within the 5-hour window). So even with the small extra consumption to keep Claude Code always aware of the persona and animation commands, it is not that big of a change in my experience.

### Will this get updated?

This is a side project that I made to help me with my other personal projects. I'll probably release updates if there are breaking changes, such as a Claude Code update that breaks the assistant. Since I'll be fixing it on my end anyway, I might as well push the fix. I use it often, so I'll notice quickly if something breaks. There may also be some updates to the art assets, but there's no definite time for when that will happen.

Non-breaking updates are not guaranteed, though, as I feel this release is complete enough to stand as an MVP.

### Work distribution

| Role | Who |
|---|---|
| Product owner | Manny |
| Design and art team | Manny |
| Developer | Claude Code |
| QA/Tester | Manny |
| Code reviewer | Manny |

I reviewed the code, but I haven't used Python professionally, so I might have missed something. I also had Claude Code do a security audit of the main parts of the code, and the issues that needed fixing were fixed. Still, as a general rule, you should review anything you download from the internet before you run it.

