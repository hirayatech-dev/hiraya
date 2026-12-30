"""Hiraya listens. This program keeps the microphone, turns speech into text and gives it to Claude Code.

What happens to what you say:
1. The microphone gives sound (open_mic, or push_to_talk while the hotkey is held).
2. Whisper turns it into text on this PC (hear). The sound is not saved or sent anywhere.
3. While idle, only a sentence with a wake phrase counts, such as "hey {name}, ..."; others are ignored
   (wake_reply). {name} is the "name" in settings.json, Hiraya unless you change it. After a reply, no
   phrase is needed until listening_duration runs out.
4. A sentence that is a command, such as "go idle" or "goodbye {name}", is done here (send). It does not
   go to Claude.
5. Everything else is a message. It gets the marker in front and is typed into the Claude Code that
   started Hiraya (deliver, terminal.py). While Claude Code shows a question, nothing is sent and Hiraya
   tells you. When Hiraya was not started by Claude Code, only what you say with the hotkey held is
   used: it is pasted into the window in front, without Enter.

With "wake_word": false the microphone opens only while the hotkey is held.
The settings are in settings.json; the README explains them.

The /hiraya skill starts this through hiraya.py (--background). To try something, run it yourself with the
project's venv, which holds the libraries:
    .venv\\Scripts\\python listen.py             normal mode
    .venv\\Scripts\\python listen.py --test      record 5 seconds and print what was heard
    .venv\\Scripts\\python listen.py --devices   list the microphones
    .venv\\Scripts\\python listen.py --wake      try the wake phrase: the mic stays open, prints only"""
import argparse
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks"))
import common  # noqa: E402  (also puts the project root on the path)
import running  # noqa: E402
import settings_file  # noqa: E402
import terminal  # noqa: E402
import voice  # noqa: E402
import wake  # noqa: E402
import windows  # noqa: E402

try:
    import numpy as np
    import sounddevice as sd
    from faster_whisper import WhisperModel
except ImportError as e:
    sys.exit(f"Missing library '{e.name}'. Run this with the project's venv: "
             r".venv\Scripts\python listen.py")

# What is used when settings.json does not say otherwise. The README explains each one.
DEFAULTS = {
    "hotkey": "F8",
    "model": "small.en",
    "language": "en",
    "beam_size": 5,

    # Where Whisper runs: "cpu", or "cuda" for an Nvidia card (needs Nvidia's libraries).
    "device": "cpu",
    "mic": None,
    "autosend": False,
    "send_direct": True,
    "beep": True,
    "max_seconds": 60,

    # Vocabulary hint for Whisper (names it has rarely seen). Put your own words in settings.json as
    # "words": [...]; they are added to this. "prompt" replaces it all. "prompt", "wake_phrases",
    # "claude_compact_keep" and "marker" hold the name, so their defaults are in settings_file.NAMED.
    "words": [],

    # One of these, said alone, reads the rest of the last reply.
    "continue_words": ["continue", "proceed"],

    # repeat_words, exit_words, idle_words and the others: see common.PHRASES.
    **common.PHRASES,

    # A phrase here lets your voice close Claude Code (types /exit, Enter) when it is said as the whole
    # sentence. Blank: off, and the words go to Claude as a message.
    "claude_exit_phrase": "",

    # The same for /compact. "focus on ..." after the phrase is passed to it.
    "claude_compact_phrase": "",

    "wake_threshold": 0.75,
    "listening_sound_level": 0.01,
    "wake_phrase_level": 0.01,
    "wake_silence": 1.0,
    "message_silence": 3,
    "wake_word": True,
    "listening_duration": "2m",

    # Seconds of actual sound a sentence needs on the open mic; less is a knock or bump.
    "min_sound": 0.3,

    # Leave out the parts without a voice: Whisper likes to write "Thank you." for silence.
    "skip_silence": True,
}


def usable(value, default):
    """value as the kind of thing that default is, or None when it cannot be that. What is clearly meant is
    understood: "3" in quotes is the number 3, and one phrase without [ ] is a list with one phrase."""
    if isinstance(default, bool):
        return {"true": True, "false": False}.get(str(value).strip().lower())
    if isinstance(default, (int, float)):
        try:
            number = float(value) if not isinstance(value, bool) else -1.0
        except (TypeError, ValueError):
            return None
        if not math.isfinite(number) or number < 0:
            return None
        return int(number) if number == int(number) else number
    if isinstance(default, list):
        items = [value] if isinstance(value, str) else value
        return [str(item) for item in items if item is not None] if isinstance(items, list) else None
    return value if isinstance(value, str) else None


def checked(settings):
    """(the settings with the defaults filled in, the names of those that could not be used). settings.json
    may have been edited by hand, and one wrong value must not stop Hiraya: its default is used."""
    name, result, wrong = settings["name"], {**DEFAULTS, **settings}, []
    # the defaults that hold the name are in settings_file.py
    named = {key: settings_file.fill(settings_file.NAMED[key], name)
             for key in ("prompt", "wake_phrases", "exit_words")}
    for key, default in {**DEFAULTS, **named}.items():
        value = result[key]
        # these may be null: the system's microphone, and "find out the language yourself". A time may be
        # a plain number of seconds
        if key == "mic" or key == "language" and value is None:
            continue
        if key == "listening_duration" and isinstance(value, (int, float)):
            value = str(value)
        result[key] = usable(value, default)
        if key == "beam_size" and result[key] is not None and result[key] != max(1, int(result[key])):
            result[key] = None                   # whole numbers from 1 only
        if result[key] is None:
            result[key] = default
            wrong.append(key)
    return result, wrong


cfg, WRONG = checked(settings_file.load())

RATE = 16000                       # Whisper wants 16 kHz mono
# For skip_silence. A lower threshold lets breaths through, a higher one may drop soft words.
VOICE_FILTER = {"threshold": 0.5, "min_silence_duration_ms": 700, "speech_pad_ms": 400}
MIN_SECONDS = 0.4                  # shorter than this is a slip of the key
MIN_LEVEL = 0.01                   # quieter than this is silence (Whisper invents words on silence)
claude = None                      # process id of the Claude Code that started her

# Said when a message cannot reach Claude Code. Not in the settings: these belong to a safety rule, see
# deliver()
NO_CLAUDE = "I can't find Claude Code. Please restart me from there, or hold the hotkey to speak."
NOT_SENT = "That was not sent. Please say it again."


def beep(freq):
    if cfg["beep"]:
        windows.beep(freq)


def record(keep_going, max_seconds):
    """Record the microphone while keep_going() is true. Returns float32 samples at RATE."""
    chunks = []

    def on_audio(indata, frames, t, status):
        chunks.append(indata[:, 0].copy())

    # open the microphone; Windows calls on_audio with each piece of sound. It is closed at the end of
    # this block
    with sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                        device=cfg["mic"], callback=on_audio):
        start = time.time()
        while keep_going() and time.time() - start < max_seconds:
            time.sleep(0.02)
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype="float32")


def hint():
    """The vocabulary hint: the prompt plus the user's own words."""
    words = ", ".join(w for w in cfg["words"] if w)
    return " ".join(p for p in (cfg["prompt"], words and words + ".") if p)


def is_echo(text):
    """Whisper sometimes repeats its hint when the audio is unclear. Three or more words, all
    from the hint, is that echo (a lone 'Hiraya' or a two-word phrase is kept as real speech)."""
    split = lambda s: re.findall(r"[a-z0-9']+", s.lower())
    heard = split(text)
    return len(heard) >= 3 and set(heard) <= set(split(hint()))


def collapse_repeats(text, limit=8, longest=6):
    """Whisper can loop on unclear sound: one letter, word or short phrase over and over.
    A run of 'limit' or more is cut to one; fewer repeats are kept, as people do say them."""
    # the same letter ten times or more
    text = re.sub(r"([^\W\d_])\1{9,}", r"\1\1\1", text)

    # the same words, one to six at a time
    words = text.split()
    plain = [re.sub(r"\W", "", w).lower() for w in words]
    kept, i = [], 0
    while i < len(words):
        for size in range(1, longest + 1):
            count = 1
            while plain[i:i + size] == plain[i + count * size:i + (count + 1) * size]:
                count += 1
            if count >= limit:
                kept += words[i:i + size]
                i += count * size
                break
        else:
            kept.append(words[i])
            i += 1
    return " ".join(kept)


def hear(model, audio, **options):
    """Text of what was said, or '' (with the reason printed) if nothing usable."""
    # Step 1: too short or too quiet? Then do not bother Whisper
    seconds = len(audio) / RATE
    if seconds < MIN_SECONDS:
        print("too short, ignored.")
        return ""
    if float(np.abs(audio).max()) < MIN_LEVEL:
        print("too quiet, ignored (is the mic muted?).")
        return ""

    # Step 2: turn the sound into text, on this PC. The sound itself is not saved
    if cfg["skip_silence"] is not False:
        options.update(vad_filter=True, vad_parameters=VOICE_FILTER)
    t0 = time.time()
    segments, _ = model.transcribe(audio, language=cfg["language"], beam_size=cfg["beam_size"],
                                   condition_on_previous_text=False,
                                   initial_prompt=hint() or None, **options)
    text = collapse_repeats(" ".join(s.text.strip() for s in segments).strip())

    # Step 3: tell the log. Without save_log the words are left out
    shown = running.private(text) if isinstance(sys.stdout, running.DailyLog) else text
    print(f"heard ({seconds:.1f} s of audio, {time.time() - t0:.1f} s to transcribe): {shown!r}")

    # Step 4: only its own hint again? Then nothing was said
    if is_echo(text):
        print("that is the vocabulary hint repeated back, not speech. Ignored.")
        return ""
    return text


def long_enough(blocks, idle=False):
    """False for a knock or bump: too little of the clip is louder than listening_sound_level, or,
    while idle, than wake_phrase_level. Whisper would turn such a noise into a word."""
    level = cfg["listening_sound_level"]
    if idle:
        level = max(level, cfg["wake_phrase_level"])
    loud = sum(len(b) for b in blocks if np.sqrt(np.mean(b ** 2)) >= level) / RATE
    if loud >= cfg["min_sound"]:
        return True
    print(f"only {loud:.2f} s of sound, ignored.")
    return False


def is_continue(text):
    """True when the whole utterance is one of the continue words."""
    said = re.sub(r"[^a-z]", "", text.lower())
    return said != "" and said in [w.lower() for w in cfg["continue_words"]]


def is_exit(text):
    """True when the whole utterance is one of the exit words or phrases."""
    return is_phrase(text, cfg["exit_words"])


def is_exit_claude(text):
    """True only for the exact claude_exit_phrase: a near miss must not close the session."""
    plain = lambda s: re.sub(r"[^a-z]", "", str(s).lower())
    said = plain(text)
    return said != "" and said == plain(cfg["claude_exit_phrase"] or "")


def exit_claude():
    """Type /exit and Enter into the Claude Code that started her, and nothing else.
    Never pasted, and not while a question waits. She closes when Claude Code does."""
    if not claude:
        print("not started by Claude Code; nothing typed.")
    elif not blocked():
        print("closing Claude Code.")
        terminal.send(claude, "/exit", True)


def compact_command(text):
    """"/compact", plus any "focus on ..." and claude_compact_keep, when the whole utterance is
    claude_compact_phrase, else "". Exact words, like the exit phrase: a near miss goes to Claude as a message."""
    # the words of the phrase, in this order; behind them may come "focus on" and a topic
    words = re.findall(r"[a-z0-9']+", str(cfg["claude_compact_phrase"] or "").lower())
    if not words:
        return ""
    pattern = (r"\W*" + r"\W+".join(map(re.escape, words))
               + r"(?:\W+(focus\s+on\b.*?\w))?\W*")
    found = re.fullmatch(pattern, text, re.I | re.S)
    if not found:
        return ""

    keep = str(cfg["claude_compact_keep"] or "").strip()
    focus = found[1] + "." if found[1] and keep else found[1]
    return " ".join(p for p in ("/compact", focus, keep) if p)


def compact_claude(command):
    """Type the /compact command and Enter into the Claude Code that started her."""
    if not claude:
        print("not started by Claude Code; nothing typed.")
    elif not blocked():
        print("compacting the session.")
        common.touch(common.COMPACTING_FILE)
        terminal.send(claude, command, True)
        return
    common.take(common.COMPACTING_FILE)      # nothing was typed, so nothing to wait for


def take_compact_request():
    """Type /compact if hiraya.py --compact asked for it and no reply is still coming."""
    # a reply is being written: wait, the request stays where it is
    if os.path.exists(common.REPLYING_FILE):
        return

    # read the request (hooks\.compact) and take it away, so it is typed only once
    try:
        with open(common.COMPACT_FILE, encoding="utf-8") as f:
            topic = f.read().strip()
    except OSError:
        return
    if not common.take(common.COMPACT_FILE):
        return

    # make the command, as if it had been said
    phrase = cfg["claude_compact_phrase"] or ""
    topic = re.sub(r"^focus\s+on\b\s*", "", topic, flags=re.I)
    command = compact_command(f"{phrase} focus on {topic}" if topic else phrase)
    if command:
        compact_claude(command)


def watch_compact():
    while True:
        time.sleep(0.5)
        take_compact_request()


def is_repeat(text):
    """True when the whole utterance asks her to say the last reply again."""
    return is_phrase(text, cfg["repeat_words"])


def is_idle(text):
    """True when the whole utterance asks her to go idle."""
    return is_phrase(text, cfg["idle_words"])


def is_phrase(text, phrases):
    """True when the whole utterance is one of the phrases."""
    plain = lambda s: re.sub(r"[^a-z]", "", str(s).lower())
    said = plain(text)
    if said != "" and said in [plain(w) for w in phrases]:
        return True
    for phrase in phrases:                   # allow a slightly misheard word, nothing after it
        ok, _, _, rest = wake.match(text, [phrase], cfg["wake_threshold"])
        if ok and not rest:
            return True
    return False


def goodbye():
    """Say the goodbye line, then close. Spoken to the end before the program stops."""
    print("closing.")

    common.stop_speaking()
    common.log(f"{cfg['name']}: {running.private(common.line('exit_line'))}")
    voice.speak(common.line("exit_line"))
    running.forget_pid()
    os._exit(0)


def restart_self():
    """Run hiraya.py --restart apart from this program: it closes this one and starts a new one,
    which says restart_line. Nothing is said here."""
    print("restarting.")
    # A go-between starts it and ends at once. Closing this program also closes everything it
    # started (taskkill /T), which would stop the restart half way; a program whose parent has
    # ended is no longer counted as part of this program's tree.

    # the go-between, a tiny program written as text; menu.py explains it with a drawing
    code = ("import subprocess, sys; subprocess.Popen([sys.executable, sys.argv[1], '--restart'], "
            "cwd=sys.argv[2], creationflags=0x08000000 | 0x00000200, stdin=subprocess.DEVNULL, "
            "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)")

    # the new program must know which Claude Code it belongs to
    env = {**os.environ, "HIRAYA_CLAUDE_PID": str(claude)} if claude else None
    windows.start_apart([sys.executable, "-c", code, os.path.join(common.ROOT, "hiraya.py"),
                         common.ROOT],
                        cwd=common.ROOT, env=env, stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def read_rest():
    # read the part that is left (hooks\.rest.txt) and remove it
    try:
        with open(common.REST_FILE, encoding="utf-8") as f:
            rest = f.read().strip()
        os.remove(common.REST_FILE)          # each part is read once
    except OSError:
        rest = ""
    print("reading on." if rest else "nothing more to read.")

    said, left = common.continued(rest)
    if left:                                 # for the next "continue"
        with open(common.REST_FILE, "w", encoding="utf-8") as f:
            f.write(left)
    common.say(said)


def is_speaking():
    """True while her voice is playing (the saved process is still running)."""
    try:
        with open(common.PID_FILE) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return False
    return windows.alive(pid)


def seconds(value):
    """"30s", "2m", "1h" or a plain number of seconds. Anything else means 2 minutes."""
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smh]?)\s*", str(value).lower())
    if not found:
        return 120.0
    return float(found[1]) * {"": 1, "s": 1, "m": 60, "h": 3600}[found[2]]


def take_idle_request():
    """None, or once what hiraya.py --idle left in its file ("after_reply" or "")."""
    try:
        with open(common.IDLE_FILE, encoding="utf-8") as f:
            request = f.read()
        os.remove(common.IDLE_FILE)
    except OSError:
        return None
    return request


def blocked():
    """True when a permission question is waiting, or another screen such as /usage covers the
    prompt: then nothing is sent and Hiraya tells you. Her own look at Claude Code's screen decides; if it cannot be read, the hook's flag does."""
    # look at the screen; when that is not possible, go by the flag that notify_hook.py leaves
    waiting = terminal.question_waiting(claude) if claude else None
    if waiting is None:
        waiting = common.is_blocked()

    # another screen is open
    if waiting == "panel":
        print("another screen is open in Claude Code; not sent.")
        common.say(common.line("panel_line"))
        return True

    # nothing in the way
    if not waiting:
        common.unblock()
        return False

    # a question
    print("a question is waiting on the screen; not sent.")
    common.say(common.line("permission_line"))
    return True


def own_command(text, replacing):
    """Run your command whose phrase this is. replacing: only those that stand in for a built-in.
    Returns "" when there is none, "spoke", or "silent" when it had nothing to say."""
    for command in common.own_commands():
        if bool(command["replaces"]) == replacing and command["phrases"] \
                and is_phrase(text, command["phrases"]):
            print(f"running --{command['word']}.")
            said = common.run_own(command)
            if said:
                common.say(said)
            return "spoke" if said else "silent"
    return ""


def send(text, by_key=False):
    """What to do with a finished message: do it when it is a command, or give it to Claude.
    While a question waits, a message is dropped, not kept. by_key: said while the hotkey was held.
    Returns "idle" when she was asked to go idle, so the caller stops listening, and "silent" after
    a command that said nothing: no speech follows, so the caller has to go on listening itself."""
    # your own commands that replace a built-in come first
    ran = own_command(text, replacing=True)
    if ran:
        return ran

    # close Hiraya, or Claude Code
    if is_exit(text):
        goodbye()
    elif is_exit_claude(text):
        exit_claude()
    # compact the session, but not twice
    elif compact_command(text) and common.compacting():
        common.say(common.line("compact_wait_line"))
    elif compact_command(text):
        compact_claude(compact_command(text))
    # stop a movement that is running
    elif common.playing() and is_phrase(text, cfg["stop_words"]):
        common.take(common.PLAY_FILE)
        common.say(common.line("stopped_line"))
    # restart or go idle
    elif is_phrase(text, cfg["restart_words"]):
        restart_self()
    elif is_idle(text):
        print("going idle.")
        common.say(common.line("idling_line"))
        return "idle"
    # help, the pointer, and the avatar behind or in front
    elif is_phrase(text, cfg["help_words"]):
        print(common.help_list().replace("*", "").replace("`", ""))      # in her log window
        common.say(common.help_speech())
    elif is_phrase(text, cfg["mouse_words"]):
        common.say(common.point_at_mouse())
    elif is_phrase(text, cfg["background_words"]):
        common.say(common.set_layer(True))
    elif is_phrase(text, cfg["foreground_words"]):
        common.say(common.set_layer(False))
    # read the last reply again, or go on with it
    elif is_repeat(text):
        print("repeating.")
        common.say(common.last_reply())
    elif is_continue(text):
        read_rest()
    else:
        # your other commands
        ran = own_command(text, replacing=False)
        if ran:
            return ran

        # no command, so it is a message for Claude. Not while a question is on the screen
        if not blocked():
            deliver(f"{common.marker()} {text}", by_key)


def deliver(text, by_key=False):
    """Give a message to Claude Code. The rule: your words never land in a window that you did not choose.

    - Started by Claude Code: they are typed into its own window, whichever window is in front. With
      autosend, Enter is pressed too, after a look at the screen (terminal.py). If that fails, nothing
      is pasted instead; Hiraya says that it was not sent.
    - Not started by Claude Code, so it is not known where it is: only what you say with the hotkey held
      (by_key) is pasted, into the window you have in front. Enter is never pressed then, whatever
      autosend says. What the open microphone hears is not pasted.
    - Two cases are pasted by choice, also without Enter: "send_direct" is false, or autosend is off and
      there is a digit in the text, as a typed digit would pick an option in a question."""
    # Step 1: no Claude Code, and no hotkey: say so, and use the words for nothing
    if not claude and not by_key:
        print("not started by Claude Code; nothing pasted. Hold the hotkey to paste.")
        common.say(NO_CLAUDE)
        return

    # Step 2: type it into Claude Code
    enter = bool(cfg["autosend"])
    if claude and (enter or (cfg["send_direct"] and not any(c.isdigit() for c in text))):
        if not terminal.send(claude, text, enter):       # it prints why
            common.say(NOT_SENT)
        elif enter and terminal.enter_missed:
            print("typed into Claude Code, but Enter was NOT pressed.")
        else:
            print("sent to Claude Code." if enter else "typed into Claude Code.")
        return

    # Step 3: put it on the clipboard and press Ctrl+V in the window in front, without Enter
    windows.paste(text)


def push_to_talk(model, vk):
    """Record while the hotkey is held, then send what was said."""
    common.stop_speaking()           # she must not hear herself
    beep(1000)
    print("listening... ", end="", flush=True)
    try:
        audio = record(lambda: windows.key_down(vk), cfg["max_seconds"])
    except sd.PortAudioError as e:
        print(f"microphone problem: {e}")
        audio = np.zeros(0, dtype="float32")
    beep(600)

    # to text, and do what it says
    text = hear(model, audio)
    result = send(text, by_key=True) if text else None

    while windows.key_down(vk):              # wait for release (if max_seconds ended the clip)
        time.sleep(0.05)
    return result


def wake_reply(text, waiting):
    """What a sentence from the open mic means: ("ignore"|"listen"|"send", message).
    waiting = she is listening, so no phrase is needed."""
    # it starts with the wake phrase: what comes after it is the message
    ok, score, phrase, rest = wake.match(text, cfg["wake_phrases"], cfg["wake_threshold"])
    if ok:
        print(f"  wake phrase {phrase!r} ({score:.2f})")
        return ("send", rest) if rest else ("listen", "")

    # no phrase needed while listening; "goodbye" and "stop" work without it too
    if waiting or is_exit(text) or (common.playing() and is_phrase(text, cfg["stop_words"])):
        return ("send", text)
    print(f"  no wake phrase (closest score {score:.2f})")
    return ("ignore", "")


def open_mic(model, vk=None, dry_run=False, greeting="", listen_now=False):
    """Keep the microphone open and act on sentences that start with a wake phrase.
    dry_run only prints. vk is the hotkey, which keeps working."""
    # cuts the sound into sentences, at the silences (wake.py)
    block = RATE * 30 // 1000
    splitter = wake.Splitter(block / RATE, cfg["listening_sound_level"], cfg["message_silence"],
                             cfg["max_seconds"], short_silence=cfg["wake_silence"])

    # on_audio puts the sound here, in pieces of 0.03 seconds; the loop below takes them out
    blocks = queue.Queue()

    # what Hiraya is doing now
    duration = seconds(cfg["listening_duration"])
    deadline = None                  # set while she is listening (no wake phrase needed)
    spoke = False                    # her voice was playing a moment ago
    closing = False                  # ...and it was the closing line, so do not listen again
    quiet = False                    # told to go idle by --idle: her speech does not reopen listening

    reply = None                     # a message went to Claude: when to give up waiting, or "coming"
    asleep = not (greeting or listen_now)    # idle: the menu offers "Wake up", else "Go idle"
    marked = None                            # what the file says now

    def on_audio(indata, frames, t, status):
        blocks.put(indata[:, 0].copy())

    def forget():
        splitter.reset()
        while not blocks.empty():
            blocks.get()

    # open the microphone. It stays open until Hiraya closes
    with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=block,
                        device=cfg["mic"], callback=on_audio):
        if greeting:
            common.say(greeting)     # listening starts when she has finished
        if listen_now:               # after a restart, even when the reply was read before this
            spoke = True             # same as having just spoken: start listening
        while True:
            # Step 1: tell the menu whether Hiraya is idle (hooks\.asleep)
            if asleep != marked and not dry_run:
                marked = asleep
                (common.touch if asleep else common.take)(common.ASLEEP_FILE)

            # Step 2: the hotkey is held: record until it is let go
            if vk is not None and windows.key_down(vk):
                deadline, spoke, closing, quiet = None, False, False, False
                result = push_to_talk(model, vk)
                closing = asleep = result == "idle"
                if result == "silent":
                    deadline = time.time() + duration
                reply = None if result else time.time() + 10
                forget()             # the open mic heard the same words; do not act twice
                continue

            # Step 3: the next piece of sound; none yet, then look again
            try:
                data = blocks.get(timeout=0.03)
            except queue.Empty:
                continue

            # Step 4: woken up or sent idle by a click in the menu or by hiraya.py
            if not dry_run and common.take(common.WAKE_FILE):
                print("waking up (--wake).")
                splitter.reset()
                closing, quiet, asleep = False, False, False
                if not blocked():
                    common.say(common.line("wake_line"))
                deadline = time.time() + duration    # restarts when she has finished
                continue

            request = None if dry_run else take_idle_request()
            if request is not None:
                print("going idle (--idle).")
                deadline, quiet, asleep = None, True, True
                splitter.reset()
                if request != "after_reply":     # else the reply hook says the line
                    common.say(common.line("idling_line"))
                continue

            # Step 5: Hiraya is speaking: throw the sound away. When it is over, start listening
            if is_speaking():        # she must not hear herself
                splitter.reset()
                spoke = True
                continue
            if spoke:                # she has finished: listen, and start the silence timer
                spoke, reply = False, None
                if closing or quiet:
                    closing = False
                else:
                    deadline, asleep = time.time() + duration, False
                    print("  listening; no wake phrase needed.")
            # Listen again when there will be nothing to read: Claude ended without a word, or no reply
            # ever started (10 s), for example when your words landed after a command you were typing.
            # A compact that is running counts as a reply still coming
            if reply:
                coming = os.path.exists(common.REPLYING_FILE) or common.compacting()
                if coming:
                    reply = "coming"
                elif reply == "coming":
                    reply = time.time() + 3          # her voice needs a moment to start
                elif time.time() > reply:
                    reply = None
                    if deadline is None and not (closing or quiet or asleep):
                        deadline = time.time() + duration
                        print("  nothing to read; listening, no wake phrase needed.")

            # Step 6: nobody spoke for listening_duration: go idle
            if deadline and not splitter.blocks and time.time() > deadline:
                deadline, asleep = None, True
                print("  stopped listening; say the wake phrase again.")
                if not dry_run:
                    closing = True
                    common.say(common.line("idling_line"))
                continue

            # Step 7: add the piece. done holds a whole sentence once there was silence after it
            done = splitter.add(data, float(np.sqrt(np.mean(data ** 2))))
            text = None

            # idle: after a short pause, see whether it starts with the wake phrase
            if done is None:
                if deadline is not None or not splitter.short_pause():
                    continue
                # Not listening yet: after a short pause, see whether this is for her.
                if not long_enough(splitter.blocks, idle=True):
                    splitter.reset()
                    continue
                text = hear(model, np.concatenate(splitter.blocks), temperature=0)
                ok, _, _, rest = wake.match(text, cfg["wake_phrases"], cfg["wake_threshold"])
                if ok and rest:          # a message follows the phrase: wait for all of it
                    splitter.checked = True
                    continue
                splitter.reset()         # the phrase alone, or not for her: act now

            # Step 8: turn the sentence into text
            if text is None:
                if not long_enough(done, idle=deadline is None):
                    continue
                # temperature=0: no slow retries on laughter and noise
                text = hear(model, np.concatenate(done), temperature=0)
            if not text:
                continue

            # Step 9: what does it mean? Without the wake phrase, while idle, it is ignored
            action, message = wake_reply(text, deadline is not None)
            if action == "ignore":
                continue
            # Turning speech into text takes a moment. If a reply started to be read meanwhile, do not
            # cut it off with wake_line: Hiraya listens by itself when the reply is over
            if action == "listen" and is_speaking():
                print("  a reply is being read; not interrupted.")
                spoke = True
                continue

            deadline, closing, quiet = None, False, False    # no timer while Claude works
            asleep = False

            # Step 10: do it
            if dry_run:
                print(f"  would send: {message!r}" if action == "send"
                      else f"  would answer {common.line('wake_line')!r}")
                if action == "listen":
                    deadline = time.time() + duration
            elif action == "listen":
                if not blocked():
                    common.say(common.line("wake_line"))
                deadline = time.time() + duration    # restarts when she has finished
            else:
                result = send(message)
                closing = asleep = result == "idle"  # idle: do not listen after her line
                if result == "silent":
                    deadline = time.time() + duration
                    print("  listening; no wake phrase needed.")
                reply = None if result else time.time() + 10
                beep(600)


def boot_line():
    return str(cfg.get("boot_line") or common.line("wake_line"))


def wait_for_reply():
    """After a restart, let a reply that is coming be read first, so neither cuts the other off."""
    end = time.time() + 60
    while os.path.exists(common.REPLYING_FILE) and time.time() < end:
        time.sleep(0.2)
    time.sleep(1)                    # the reply hook starts her voice just after that file goes
    while is_speaking() and time.time() < end:
        time.sleep(0.2)


def close_with(pid):
    """Quit when the Claude Code session that started her ends."""
    if running.wait_for_exit(pid):
        print("Claude Code has closed.")
        goodbye()
    print("cannot watch Claude Code; use /hiraya --exit to close me.")


def whisper(name, **options):
    """The model already on this PC. Only when it is not there (or not all of it), go online for it."""
    try:
        return WhisperModel(name, local_files_only=True, **options)
    except Exception:
        return WhisperModel(name, **options)


def load_model():
    """Whisper on the chosen device. If the graphics card cannot be used, the processor is."""
    name, device = cfg["model"], str(cfg["device"]).lower()
    if device != "cpu":
        try:
            model = whisper(name, device=device, compute_type="default")
            # Missing Nvidia libraries often show only on first use, so try one second of silence.
            list(model.transcribe(np.zeros(RATE, dtype="float32"), language=cfg["language"])[0])
            return model
        except Exception as e:      # whatever the reason, she should still start
            print(f"cannot use device '{device}' ({e}). Using the processor instead.")
    return whisper(name, device="cpu", compute_type="int8")


def main():
    """Start listening. Normally hiraya.py runs this, with --background and the process id of Claude Code.
    It gets everything ready, then stays in one of two loops until Hiraya is closed: open_mic(), or, with
    "wake_word": false, the small loop at the end that only waits for the hotkey."""
    # Step 1: read the options
    ap = argparse.ArgumentParser(description="Hiraya listens.")
    ap.add_argument("--test", action="store_true", help="record 5 seconds, print the text, paste nothing")
    ap.add_argument("--devices", action="store_true", help="list the microphones and exit")
    ap.add_argument("--wake", action="store_true",
                    help="keep the mic open and print wake phrase matches, paste nothing")
    ap.add_argument("--background", action="store_true", help="started by hiraya.py")
    ap.add_argument("--no-greeting", action="store_true", help="with --background: say nothing at start")
    ap.add_argument("--claude-pid", type=int, help="quit when this process ends")
    ap.add_argument("--restarted", action="store_true", help="with --background: say restart_line")
    args = ap.parse_args()

    # which Claude Code to type into; None when it was not given
    global claude
    claude = args.claude_pid

    # no window: print to today's log, where the hooks add lines too
    if args.background:
        sys.stdout = sys.stderr = running.DailyLog()

    # --devices: only show the microphones, for the setting "mic"
    if args.devices:
        print(sd.query_devices())
        return

    # Step 2: the hotkey, as the number that Windows has for it (vk: "virtual key")
    hotkey = str(cfg["hotkey"]).upper()
    if hotkey not in windows.KEYS:
        sys.exit(f"Unknown hotkey '{hotkey}'. Use one of: {', '.join(windows.KEYS)}")
    vk = windows.KEYS[hotkey]

    # Step 3: get ready to run for real. The tests skip this, so that they can run beside Hiraya
    if not (args.test or args.wake):
        # only one at a time: claim the mutex, or stop when another one has it
        if not running.claim():
            sys.exit(f"{cfg['name']} is already running (/hiraya --exit turns it off).")

        # write the process id to hooks\.hiraya.pid, so that hiraya.py knows what to close
        running.write_pid()

        # a setting that could not be used: say which, in the log and in a Windows message
        if WRONG:
            text = (f"These settings in settings.json have a value that cannot be used: {', '.join(WRONG)}.\n\n"
                    "Their defaults are used until you correct them. The README says what each one can be.")
            print(text.replace("\n\n", " "))
            threading.Thread(target=windows.alert, args=(text, cfg["name"]), daemon=True).start()

        # say which of your commands cannot be used
        for left_out in common.user_commands.read(cfg.get("override_commands") is True)[1]:
            print(f"command left out: {left_out}")

        # remove the flag files that an earlier run may have left in hooks: old requests must not be done
        # now. After a restart two of them are kept, as they belong to the restart or to a running compact
        common.unblock()
        take_idle_request()
        common.take(common.WAKE_FILE)
        common.take(common.ASLEEP_FILE)
        common.take(common.COMPACT_FILE)
        if not args.restarted:
            common.take(common.COMPACTING_FILE)
            common.take(common.RESTARTED_FILE)

        # two helpers that run beside the listening, each in a thread of its own: close_with() waits until
        # Claude Code ends, then says goodbye and closes Hiraya; watch_compact() looks for a compact request
        if args.claude_pid:
            threading.Thread(target=close_with, args=(args.claude_pid,), daemon=True).start()
            threading.Thread(target=watch_compact, daemon=True).start()

    # Step 4: what to say first: boot_line, or nothing
    greeting = boot_line() if args.background and not args.no_greeting else ""

    # Step 5: load Whisper. This takes the longest. It is in memory from here on, so each sentence is quick
    print(f"Loading Whisper model '{cfg['model']}' (the first run downloads it, so it can take a while)...")
    model = load_model()

    # Step 6: after a restart, restart_line takes the place of the greeting. A reply that is coming says it
    # first and takes the flag away; without one, it is said here
    if args.restarted:
        wait_for_reply()
        greeting = common.line("restart_line") if common.take(common.RESTARTED_FILE) else ""

    # not started by Claude Code: warn once, at the start (see deliver)
    if not claude and not (args.wake or args.test):
        print("not started by Claude Code; only what you say with the hotkey held is pasted.")
        greeting = f"{greeting} {NO_CLAUDE}".strip()

    # Step 7: the two tests. They end here, and send nothing
    # --wake: the open microphone as usual, but it only prints what it would do
    if args.wake:
        print(f"Wake test. The mic stays open; nothing is pasted. Ctrl+C quits.\n"
              f"Phrases: {', '.join(cfg['wake_phrases'])} (threshold {cfg['wake_threshold']})")
        try:
            open_mic(model, dry_run=True)
        except KeyboardInterrupt:
            print("\nBye.")
        except sd.PortAudioError as e:
            print(f"microphone problem: {e}")
        return

    # --test: 5 seconds from the microphone, and what Whisper makes of it
    if args.test:
        print("Speak now, for 5 seconds...")
        end = time.time() + 5
        beep(1000)
        audio = record(lambda: time.time() < end, 5)
        beep(600)
        hear(model, audio)
        return

    # Step 8: ready. Say in the log how to use it
    mode = "and press Enter for you" if cfg["autosend"] and claude else "paste only, you press Enter"
    how = f"Say the wake phrase, or hold {hotkey}" if cfg["wake_word"] else f"Hold {hotkey}"
    print(f"Ready. {how} and speak ({mode}). {'' if args.background else 'Ctrl+C quits.'}")

    # Step 9: listen
    try:
        # "wake_word" is on: open_mic() says the greeting and listens. It does not come back, except when
        # the microphone cannot be used; then the loop below goes on with the hotkey
        if cfg["wake_word"]:
            try:
                open_mic(model, vk, greeting=greeting, listen_now=args.restarted)
            except sd.PortAudioError as e:
                print(f"microphone problem: {e}\nOnly the hotkey works until you restart.")
        # off: the microphone stays closed, so say the greeting here
        elif greeting:
            common.say(greeting)

        # hotkey only: look about 30 times a second whether it is held, and record while it is
        while True:
            if windows.key_down(vk):
                push_to_talk(model, vk)
            time.sleep(0.03)
    except KeyboardInterrupt:
        print("\nBye.")


if __name__ == "__main__":
    main()
