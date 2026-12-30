"""Hiraya's voice: the built-in Windows voice (SAPI), or Piper if you installed it.
settings.json: "voice_engine" ("sapi", the default, or "piper"), "piper_voice" (a voice in
the voices folder, e.g. "en_US-amy-medium"), "voice" (SAPI voice name), "rate" (-10 to 10).
Piper runs as a separate program from the project's venv; if it fails, SAPI speaks.
"ellipsis_pause": seconds the Piper voice is silent at "..." (0 turns it off).

On disk it writes only hooks\\.playing (no words in it) and problems in the log. The sound stays in
memory."""
import array
import contextlib
import io
import os
import re
import subprocess
import time
import wave
from concurrent.futures import ThreadPoolExecutor

import running
import settings_file
import windows

ROOT = settings_file.ROOT
PLAYING = os.path.join(ROOT, "hooks", ".playing")     # our process id while sound comes out
STEP = 0.04                                           # seconds per loudness value in it


def note(problem):
    """Write in today's log why her voice failed. The text she was to say is not written."""
    running.write_log(f"voice problem: {problem}\n")


def list_voices():
    """Names of the voices installed on this PC."""
    return windows.sapi(HIRAYA_LIST="1").stdout.strip().splitlines()


def piper_missing(name):
    """What is not there to speak with this Piper voice, as a sentence, or ""."""
    python = windows.venv_python(ROOT)
    if not os.path.exists(python) or not os.path.isdir(
            os.path.join(os.path.dirname(os.path.dirname(python)), "Lib", "site-packages", "piper")):
        return "Piper is not installed."
    for file in (f"{name}.onnx", f"{name}.onnx.json"):
        if not name or not os.path.exists(os.path.join(ROOT, "voices", file)):
            return f"The voices folder has no {file}." if name else "No Piper voice is chosen."
    return ""


def piper_wav(text, name, rate):
    """The sound of text in a Piper voice (WAV bytes), or None if Piper cannot make it."""
    python = windows.venv_python(ROOT)
    model = os.path.join(ROOT, "voices", f"{name}.onnx")     # only read, by Piper
    missing = piper_missing(name)
    if missing:
        note(f"{missing} The Windows voice is used.")
        return None
    scale = 1.0 - max(-10, min(10, float(rate))) * 0.05        # higher rate, shorter sounds
    try:
        # "-f -": Piper gives the sound back to us here, instead of writing a file
        done = subprocess.run([python, "-m", "piper", "-m", model, "--length-scale", str(scale),
                               "-f", "-"],
                              input=" ".join(text.split()).encode("utf-8"), capture_output=True,
                              env={**os.environ, "PYTHONUTF8": "1"}, timeout=300,
                              creationflags=windows.NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        note(f"Piper: {type(e).__name__}")
        return None
    if done.returncode == 0 and done.stdout[:4] == b"RIFF":
        return done.stdout
    last = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
    note(f"Piper gave no sound (code {done.returncode}) {' '.join(last)[:200]}")
    return None


def join_wavs(sounds, pause):
    """The WAV sounds one after the other, with pause seconds of silence between them."""
    out = io.BytesIO()
    with wave.open(out, "wb") as joined:
        for i, sound in enumerate(sounds):
            with wave.open(io.BytesIO(sound)) as part:
                if i == 0:
                    joined.setparams(part.getparams())
                else:
                    size = part.getnchannels() * part.getsampwidth()
                    joined.writeframes(bytes(int(pause * part.getframerate()) * size))
                joined.writeframes(part.readframes(part.getnframes()))
    return out.getvalue()


def piper_paused(text, name, rate, pause):
    """piper_wav, with a silence at each ellipsis (Piper alone runs straight over it)."""
    try:
        pause = max(0.0, min(5.0, float(pause)))
    except (TypeError, ValueError):
        pause = 0.4
    parts = [p.strip() for p in re.split("\\.{3,}|\u2026", text)]
    parts = [p for p in parts if any(c.isalnum() for c in p)]
    if not pause or len(parts) < 2:
        return piper_wav(text, name, rate)
    with ThreadPoolExecutor(max_workers=4) as pool:     # side by side, so the wait stays short
        sounds = list(pool.map(lambda p: piper_wav(p, name, rate), parts))
    return join_wavs(sounds, pause) if all(sounds) else None


def loudness(sound):
    """How loud a WAV (16-bit) is in each STEP seconds, 0 to 1. Empty if it cannot be told."""
    try:
        with wave.open(io.BytesIO(sound)) as w:
            if w.getsampwidth() != 2:
                return []
            size = max(1, int(w.getframerate() * STEP)) * w.getnchannels()
            samples = array.array("h", w.readframes(w.getnframes()))
    except (wave.Error, EOFError, ValueError):
        return []
    parts = [samples[i:i + size] for i in range(0, len(samples), size)]
    levels = [(sum(s * s for s in p) / len(p)) ** 0.5 for p in parts]
    peak = sorted(levels)[int(len(levels) * 0.95)] if levels else 0      # one click is no measure
    return [min(1.0, x / peak) for x in levels] if peak else []


@contextlib.contextmanager
def playing(levels=()):
    """Mark that she can be heard, for the orb: our process id, then (if known) the time the
    sound starts and its loudness. The mark never stops her speaking."""
    try:
        # write hooks\.playing: our own process id, the time and the loudness. orb.py reads it, to move
        # her mouth or glow, and to see whether this process still runs. None of the words are in it
        with open(PLAYING, "w") as f:
            f.write(f"{os.getpid()}\n{time.time():.3f} " + " ".join(f"{x:.2f}" for x in levels))
    except OSError:
        pass
    try:
        yield
    finally:
        try:
            # the sound is over: delete hooks\.playing again
            os.remove(PLAYING)
        except OSError:
            pass


def wait_until(moment):
    if moment:
        time.sleep(max(0.0, moment - time.time()))


def speak(text, voice=None, rate=None, at=None):
    """Say text out loud. voice = a name from list_voices(); rate = -10 (slow) to 10 (fast).
    Anything not given comes from settings.json, then from the Windows default.
    A voice given here is a Windows voice. at: when to start, as time.time() counts; the sound is
    made before that, so it is on time."""
    s = settings_file.load()
    if voice is None and s.get("voice_engine") == "piper":
        sound = piper_paused(text, s.get("piper_voice", ""),
                             rate if rate is not None else s.get("rate", 0),
                             s.get("ellipsis_pause", 0.4))
        if sound:
            levels = loudness(sound)
            wait_until(at)
            began = time.time()
            with playing(levels):
                windows.play(sound)
            took, length = time.time() - began, len(levels) * STEP
            if took < length / 2:
                note(f"playing ended after {took:.1f} s of {length:.1f} s")
            return
    voice = voice if voice is not None else s.get("voice", "")
    rate = rate if rate is not None else s.get("rate", 0)
    wait_until(at)
    with playing():
        done = windows.sapi(HIRAYA_TEXT=text, HIRAYA_VOICE=voice, HIRAYA_RATE=str(rate))
    if done.returncode:
        note(f"Windows voice failed (code {done.returncode}) {done.stderr.strip()[-200:]}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "--say":   # used by the hooks: py voice.py --say "text"
        try:
            speak(sys.argv[2], at=float(sys.argv[3]) if len(sys.argv) > 3 else None)
        except Exception as e:
            note(repr(e))
            raise
        finally:     # forget our pid, so nobody later kills an unrelated program that reuses it
            pid_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks", ".speaking.pid")
            try:
                # read the process id that common.say() saved when it started this program
                with open(pid_file) as f:
                    mine = f.read().strip() == str(os.getpid())
                # it is another one when she already says something new: then that file stays
                if mine:
                    os.remove(pid_file)
            except OSError:
                pass
        sys.exit()
    # run by itself, "python voice.py" is a quick test: can she be heard?
    print("Installed voices:", list_voices())
    speak(f"Hello. I am {settings_file.load()['name']}, and this is my voice.")
