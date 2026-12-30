"""The settings window (/hiraya --settings): settings.json without editing text. The groups and the
explanations come from the tables in README.md, the settings and their first values from
settings.example.json, so a new setting that is in both shows up here by itself. Only what you
change is written, in its place in settings.json; the rest of the file stays as it was."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading

import windows

try:
    import tkinter
    from tkinter import colorchooser, messagebox, ttk
except ImportError:
    windows.alert(windows.TK_MISSING)
    sys.exit(1)

import poses
import running
import settings_file
import voice
import windows_orb

EXAMPLE = os.path.join(settings_file.ROOT, "settings.example.json")
README = os.path.join(settings_file.ROOT, "README.md")
BACKUP = os.path.join(settings_file.ROOT, "settings.backup.json")       # the file as it was before the last save
MUTEX = "Local\\HirayaSettings"                                  # one window is enough
TITLE = "Hiraya settings"
OTHER = "Other"

HOTKEYS = [f"F{n}" for n in range(1, 13)] + ["pause", "scrolllock"]
MODELS = ["tiny.en", "base.en", "small.en", "medium.en", "tiny", "base", "small", "medium", "large-v3"]
CHOICES = {"voice_engine": ["sapi", "piper"], "device": ["cpu", "cuda"], "orb_position": ["terminal", "last"],
           "hotkey": HOTKEYS}                                    # one of these
IDEAS = {"model": MODELS}                                        # these, or something you type
WHOLE = {"rate", "beam_size", "orb_size", "spoken_paragraphs", "intent_refresh", "log_days"}
LIMITS = {"rate": (-10, 10), "beam_size": (1, 100), "wake_threshold": (0, 1), "listening_sound_level": (0, 1),
          "wake_phrase_level": (0, 1), "orb_size": (60, 600), "avatar_height": (0.2, 1), "max_seconds": (1, 3600),
          "idle_min_seconds": (1, 3600), "idle_max_seconds": (1, 3600),
          "listening_gesture_min_seconds": (1, 3600), "listening_gesture_max_seconds": (1, 3600)}


# --- the files ---

def explanations():
    """{setting: (group, what it does)} from the tables in the README."""
    found, group = {}, OTHER

    try:
        with open(README, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#"):
                    group = line.strip("# \r\n")
                row = re.match(r"\| `([a-z_]+)` \| .*? \| (.*) \|\s*$", line)
                if row:                                 # without the signs for bold, code and links
                    words = re.sub(r"\[([^\]]+)\]\(http[^)]*\)", r"\1", row[2])
                    found.setdefault(row[1], (group, words.replace("`", "").replace("**", "")))
    except OSError:
        pass                                            # it works without them
    return found


def places(text):
    """{setting: (where its value starts, where it ends)} and where the last value ends, in the
    text of a settings file. Raises ValueError when it is not one."""
    decoder, found = json.JSONDecoder(), {}
    skip = lambda i: re.compile(r"\s*").match(text, i).end()
    if not isinstance(json.loads(text), dict):          # also says where a mistake is
        raise ValueError("it does not start with {")

    # go through the file from { to }, and note where each value is
    at = last = skip(0) + 1
    while text[skip(at)] != "}":
        key, at = decoder.raw_decode(text, skip(at))
        start = skip(skip(at) + 1)                      # after the colon
        _, last = decoder.raw_decode(text, start)
        found[key] = start, last
        at = skip(last)
        at += text[at] == ","
    return found, last


def with_changes(text, changes):
    """The text of a settings file with these values in it; everything else stays as it is."""
    # Step 1: settings that are in the file already: only the value is replaced
    where, last = places(text)
    pieces = [(*where[key], json.dumps(value, ensure_ascii=False)) for key, value in changes.items() if key in where]

    # Step 2: new ones go at the end, before the last }
    new = [f'  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}'
           for key, value in changes.items() if key not in where]
    if new:
        end = "\r\n" if "\r\n" in text else "\n"
        rest = text[last:].lstrip()
        after = len(text) - len(rest) if rest.startswith("}") else last
        pieces.append((last, after, ("," if where else "") + end + ("," + end).join(new) + end))

    # Step 3: from the back to the front, so the places noted before stay right
    for start, stop, value in sorted(pieces, reverse=True):
        text = text[:start] + value + text[stop:]

    # a last check: raises ValueError when the result is not valid, and then nothing is written
    json.loads(text)
    return text


def read_text():
    try:
        with open(settings_file.PATH, encoding="utf-8-sig", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return "{\n}\n"


def write(changes):
    # Step 1: make the new text
    text = with_changes(read_text(), changes)           # read again: you may have edited the file too

    # Step 2: keep a copy of the file as it is now (settings.backup.json)
    if os.path.exists(settings_file.PATH):
        shutil.copyfile(settings_file.PATH, BACKUP)

    # Step 3: write to a second file and swap it in, so settings.json is never half written
    with open(settings_file.PATH + ".tmp", "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(settings_file.PATH + ".tmp", settings_file.PATH)


# --- values as you see and type them ---

def folders():
    """The avatars there are."""
    place = os.path.join(settings_file.ROOT, "avatars")
    try:
        found = sorted(n for n in os.listdir(place) if os.path.exists(os.path.join(place, n, "idle.png")))
    except OSError:
        found = []
    return ["orb", *found, "none"]


def piper_voices():
    try:
        return sorted(f[:-5] for f in os.listdir(os.path.join(settings_file.ROOT, "voices")) if f.endswith(".onnx"))
    except OSError:
        return []


def shown(key, value):
    """The value as text."""
    if key == "startup_command" and isinstance(value, dict):
        return "\n".join(f"{avatar}: {command}" for avatar, command in value.items())
    if isinstance(value, list):
        return "\n".join(str(v) for v in value)
    return "" if value is None else str(value)


def understood(key, text, example):
    """The value that this text stands for. Raises ValueError, with what to do, when there is none."""
    text = text.strip()

    # the startup command: one word, or a line for each avatar
    if key == "startup_command":
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if any(":" in line for line in lines):
            if not all(re.fullmatch(r"[^:]+:[^:]+", line) for line in lines):
                raise ValueError("Write each line as avatar: command, for example chibi: bounce.")
            return {a.strip(): c.strip() for a, c in (line.split(":") for line in lines)}
        if len(lines) > 1:
            raise ValueError("Write one command, or a line for each avatar such as chibi: bounce.")
        return lines[0] if lines else ""

    # a list: one on each line
    if isinstance(example, list):
        return [" ".join(line.split()) for line in text.splitlines() if line.strip()]

    # a number
    if isinstance(example, (int, float)):
        try:
            number = float(text.replace(",", "."))
        except ValueError:
            raise ValueError("This must be a number.") from None
        low, high = LIMITS.get(key, (0, 1e6))
        if not low <= number <= high:                   # not a number (nan) is refused here too
            raise ValueError(f"This must be from {low:g} to {high:g}.")
        if key in WHOLE and number != int(number):
            raise ValueError("This must be a whole number.")
        return int(number) if number == int(number) and not (isinstance(example, float) and "." in text) else number

    # text, with rules for some settings
    if key == "mic":
        return None if text.lower() in ("", "null") else int(text) if text.isdigit() else text
    if key == "listening_duration" and not re.fullmatch(r"\d+(\.\d+)?\s*[smh]?", text):
        raise ValueError("Write a time such as 30s, 2m or 1h.")
    if key == "orb_color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", text):
        raise ValueError("Write a colour as #rrggbb, for example #5ab4ff.")
    if key == "name" and not text:
        raise ValueError("The name cannot be empty.")
    return " ".join(text.split())


class Window:
    def __init__(self, root):
        self.root = root
        with open(EXAMPLE, encoding="utf-8") as f:
            self.example = json.load(f)
        self.saved = self.read()
        self.edits, self.wrong = {}, {}                 # new values; and texts that are not one, with why

        about = explanations()
        self.about = {key: about.get(key, (OTHER, "")) for key in self.example}
        self.groups = list(dict.fromkeys(group for group, _ in self.about.values()))
        self.voices = None                              # the Windows voices, once known
        self.marks = {}

        self.build()
        self.groups_list.selection_set(0)
        self.show()

        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-s>", lambda e: self.save())

    def read(self):
        """What is in settings.json now; the example's value for what is not."""
        values = json.loads(read_text())
        if not isinstance(values, dict):                # such as a list: main() shows this
            raise ValueError("it does not start with {")
        return {**self.example, **values}

    def build(self):
        root = self.root

        # the buttons at the bottom
        bottom = ttk.Frame(root, padding=8)
        bottom.pack(side="bottom", fill="x")
        self.status = ttk.Label(bottom)
        self.status.pack(side="left")
        for text, action in (("Close", self.close), ("Save and restart", self.save_and_restart), ("Save", self.save),
                             ("Discard changes", self.discard)):
            ttk.Button(bottom, text=text, command=action).pack(side="right", padx=3)

        # left: search, and the groups
        left = ttk.Frame(root, padding=8)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Search").pack(anchor="w")
        self.search = tkinter.StringVar()
        ttk.Entry(left, textvariable=self.search).pack(fill="x", pady=(0, 8))
        self.search.trace_add("write", lambda *_: self.show())
        self.groups_list = tkinter.Listbox(left, width=24, exportselection=False, activestyle="none", font="TkDefaultFont")
        self.groups_list.insert("end", *self.groups)
        self.groups_list.pack(fill="both", expand=True)
        self.groups_list.bind("<<ListboxSelect>>", lambda e: self.search.set(""))      # shows the group

        # right: the page with the settings, with a scrollbar
        self.page = tkinter.Canvas(root, highlightthickness=0, width=720, height=620)
        bar = ttk.Scrollbar(root, command=self.page.yview)
        bar.pack(side="right", fill="y")
        self.page.pack(side="left", fill="both", expand=True)
        self.page.configure(yscrollcommand=bar.set)
        self.inside = None
        self.page.bind("<Configure>", lambda e: self.inside and self.page.itemconfigure("inside", width=e.width))
        root.bind_all("<MouseWheel>", self.wheel)

    def wheel(self, event):
        over = event.widget
        if isinstance(over, str) or over.winfo_toplevel() is not self.root or over is self.groups_list:
            return
        if self.inside and self.inside.winfo_height() > self.page.winfo_height():
            self.page.yview_scroll(int(-event.delta / 60), "units")

    # --- the settings of a group, or those found ---

    def chosen(self):
        words = self.search.get().lower().replace("_", " ").split()
        if words:
            return [key for key in self.example
                    if all(w in f"{key.replace('_', ' ')} {self.about[key][1]}".lower() for w in words)]
        at = self.groups_list.curselection()
        return [key for key in self.example if at and self.about[key][0] == self.groups[at[0]]]

    def show(self):
        if self.inside:
            self.inside.destroy()
        self.page.delete("all")
        self.marks = {}
        self.inside = ttk.Frame(self.page, padding=(10, 6))
        self.inside.columnconfigure(0, weight=1)
        self.page.create_window(0, 0, window=self.inside, anchor="nw", tags="inside", width=self.page.winfo_width())
        self.inside.bind("<Configure>", lambda e: self.page.configure(scrollregion=(0, 0, e.width, e.height)))

        # a row for each setting
        keys = self.chosen()
        for key in keys:
            self.row(key)
        if not keys:
            ttk.Label(self.inside, text="Nothing found.").grid()

        self.page.yview_moveto(0)
        self.tell()

    def value(self, key):
        return self.edits.get(key, self.saved.get(key))

    def row(self, key):
        box = ttk.Frame(self.inside, padding=(0, 6))
        box.grid(sticky="ew")
        box.columnconfigure(0, weight=1)

        # the name, the word "changed" when it is, and the button for the default
        top = ttk.Frame(box)
        top.grid(sticky="ew")
        ttk.Label(top, text=key.replace("_", " ").capitalize(), font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Label(top, text=key, foreground="#888").pack(side="left", padx=8)
        mark = ttk.Label(top, foreground="#b35c00")
        mark.pack(side="left")
        ttk.Button(top, text="Default", command=lambda: self.default(key)).pack(side="right")

        # where you change it
        self.input(box, key).grid(sticky="ew", pady=3)

        # what is wrong with it, in red
        problem = ttk.Label(box, foreground="#c00000", justify="left")
        problem.bind("<Configure>", lambda e: problem.configure(wraplength=max(200, e.width - 4)))
        problem.grid(sticky="ew")
        self.marks[key] = mark, problem

        # what it does, from the README
        text = ttk.Label(box, text=self.about[key][1], foreground="#555", justify="left")
        text.grid(sticky="ew")
        text.bind("<Configure>", lambda e: text.configure(wraplength=max(200, e.width - 4)))
        ttk.Separator(box).grid(sticky="ew", pady=(8, 0))
        self.mark(key)

    def input(self, box, key):
        example = self.example[key]
        text = self.wrong[key][0] if key in self.wrong else shown(key, self.value(key))

        # true or false: a tick
        if isinstance(example, bool):
            tick = tkinter.BooleanVar(value=bool(self.value(key)))
            made = ttk.Checkbutton(box, text="On", variable=tick, command=lambda: self.change(key, tick.get()))
            made.tick = tick                            # kept, or Tk forgets it
            return made

        # a list: a box with one on each line
        if isinstance(example, list) or key == "startup_command":
            frame = ttk.Frame(box)
            made = tkinter.Text(frame, height=min(8, max(2, text.count("\n") + 2)), width=40, wrap="word",
                                font="TkTextFont", relief="solid", borderwidth=1)
            made.insert("1.0", text)
            made.pack(fill="x")
            ttk.Label(frame, foreground="#888", text="One command, or a line for each avatar such as chibi: bounce"
                      if key == "startup_command" else "One on each line").pack(anchor="w")
            made.bind("<KeyRelease>", lambda e: self.typed(key, made.get("1.0", "end")))
            made.bind("<<Paste>>", lambda e: self.root.after_idle(lambda: self.typed(key, made.get("1.0", "end"))))
            return frame

        # a list to choose from; "fixed" allows only those, with "ideas" you may type something else
        var = tkinter.StringVar(value=text)
        fixed = folders() if key == "avatar" else poses.names() if key == "default_pose" else CHOICES.get(key)
        ideas = piper_voices() if key == "piper_voice" else IDEAS.get(key)
        if key == "voice":
            ideas = self.voices or []
        if fixed is not None or ideas is not None:
            values = list(fixed if fixed is not None else ideas)
            if fixed is not None and text not in values:
                values.append(text)                     # what is there now stays possible
            made = ttk.Combobox(box, textvariable=var, values=values, state="readonly" if fixed is not None else "normal")
            made.bind("<MouseWheel>", lambda e: "break")        # scrolling past must not change it
            if key == "voice" and self.voices is None:
                self.find_voices()
        # a colour, with a button to choose it
        elif key == "orb_color":
            made = ttk.Frame(box)
            ttk.Entry(made, textvariable=var).pack(side="left", fill="x", expand=True)
            ttk.Button(made, text="Choose...", command=lambda: self.colour(var)).pack(side="left", padx=4)
        else:
            made = ttk.Entry(box, textvariable=var)

        # whatever it is: typed() checks it at every change
        var.trace_add("write", lambda *_: self.typed(key, var.get()))
        made.var = var
        return made

    def colour(self, var):
        now = var.get() if re.fullmatch(r"#[0-9a-fA-F]{6}", var.get()) else self.example["orb_color"]
        chosen = colorchooser.askcolor(now, parent=self.root)[1]
        if chosen:
            var.set(chosen)

    def find_voices(self):
        """Ask Windows for its voices; that takes a moment, so not while you wait."""
        self.voices = []
        found = []

        def look():
            try:
                found.append(voice.list_voices())
            except Exception:
                found.append([])

        def done():
            if not found:
                self.root.after(200, done)
                return
            self.voices = found[0]
            if self.voices and "voice" in self.marks and "voice" not in self.edits:
                self.show()                             # now with the list

        threading.Thread(target=look, daemon=True).start()
        self.root.after(200, done)

    # --- changes ---

    def typed(self, key, text):
        try:
            value = understood(key, text, self.example[key])
        except ValueError as e:
            self.wrong[key] = text, str(e)
            self.mark(key)
            self.tell()
            return
        self.wrong.pop(key, None)
        self.change(key, value)

    def change(self, key, value):
        if value == self.saved.get(key) and type(value) is type(self.saved.get(key)):
            self.edits.pop(key, None)
        else:
            self.edits[key] = value
        self.mark(key)
        for other in ("voice_engine", "piper_voice"):
            if key != other and key in ("voice_engine", "piper_voice"):
                self.mark(other)                        # its warning depends on this one
        self.tell()

    def default(self, key):
        self.wrong.pop(key, None)
        self.change(key, self.example[key])
        place = self.page.yview()[0]
        self.show()
        self.root.update_idletasks()
        self.page.yview_moveto(place)

    def mark(self, key):
        if key in self.marks:
            mark, problem = self.marks[key]
            mark.configure(text="changed" if key in self.edits or key in self.wrong else "")
            said = self.wrong[key][1] if key in self.wrong else self.warning(key)
            problem.configure(text=said)
            problem.grid() if said else problem.grid_remove()

    def warning(self, key):
        """Something about this value that may be a surprise; it can be saved all the same."""
        engine = self.value("voice_engine")
        if key == "voice_engine" and engine not in CHOICES[key]:
            return "This voice engine is not known, so the Windows voice is used."
        if engine == "piper" and key in ("voice_engine", "piper_voice"):
            missing = voice.piper_missing(str(self.value("piper_voice") or ""))
            return missing and missing + " The Windows voice is used until it is there. The README says how to add it."
        return ""

    def tell(self, text=None):
        count = len({*self.edits, *self.wrong})
        self.status.configure(text=text or (f"{count} change{'s' * (count > 1)} not saved" if count else "All saved"))
        self.root.title(("* " if count else "") + TITLE)

    def discard(self):
        self.edits, self.wrong = {}, {}
        try:
            self.saved = self.read()
        except ValueError:
            pass
        self.show()

    def save(self):
        """Write the changes. False when that was not possible."""
        if self.wrong:
            key = next(iter(self.wrong))
            messagebox.showerror("Not saved", f"{key.replace('_', ' ').capitalize()}: {self.wrong[key][1]}",
                                 parent=self.root)
            self.search.set(key)
            return False

        if self.edits:
            try:
                write(self.edits)
                self.saved = self.read()
            except (OSError, ValueError) as e:
                messagebox.showerror("Not saved", f"settings.json could not be changed:\n{e}", parent=self.root)
                return False
            self.edits = {}
            for key in self.marks:
                self.mark(key)

        self.tell("Saved. Most changes work after a restart." if running.is_running() else "Saved.")
        return True

    def save_and_restart(self):
        if not self.save():
            return
        if not running.is_running():
            self.tell("Saved. The assistant is not running.")
            return

        # hiraya.py --restart, as a program of its own
        windows.start_apart([sys.executable, os.path.join(settings_file.ROOT, "hiraya.py"), "--restart"], cwd=settings_file.ROOT,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.tell("Saved. Restarting...")

    def close(self):
        if self.edits or self.wrong:
            answer = messagebox.askyesnocancel("Unsaved changes", "Save the changes?", parent=self.root)
            if answer is None or answer and not self.save():
                return
        self.root.destroy()


def main():
    if not windows.claim(MUTEX):
        windows.bring_forward(TITLE)                    # the one that is open
        return 0
    windows_orb.real_pixels()
    root = tkinter.Tk()
    root.withdraw()
    try:
        Window(root)
    except ValueError as e:
        messagebox.showerror("Settings", f"settings.json has a mistake, so it cannot be shown here:\n{e}\n\n"
                             "Correct it in the text editor first.")
        return 1
    except OSError as e:
        messagebox.showerror("Settings", f"The settings could not be read:\n{e}")
        return 1
    root.deiconify()
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
