"""The timeline in the avatar pose editor (editor.py): which pose comes at what time. It saves animations in
the animate folder, with a command for each that plays it on your screen (animations.py)."""
import copy
import os
import time
import tkinter
from tkinter import filedialog, messagebox, simpledialog, ttk

import animations
import poses
import share
import windows

STEP = 0.1                          # seconds; a dragged pose stops at these. Typed times may be finer
NEXT = 0.5                          # seconds from one added pose to the next
FRAME = 33                          # milliseconds between pictures while playing
LEFT, LINE = 16, 34                 # the track: where 0 seconds is, and how far down the line is


class Timeline:
    def __init__(self, editor, strip, side):
        """strip: the frame for the track; side: the one for the list of animations."""
        self.editor, self.root = editor, editor.root
        self.frames, self.saved, self.name = [], [], None
        self.line, self.saved_line = ("", 0.0), ("", 0.0)       # what she says, and when
        self.saved_phrases = ""                                 # what you say to see it
        self.saved_command = ""                                 # the file name of its command
        self.said = None                        # the line that is being said while playing
        self.chosen = None                      # the number of the chosen frame
        self.now = 0.0                          # where the playhead is, in seconds
        self.scale = 110.0                      # pixels for a second
        self.began = self.timer = self.drag = None
        self.ready = None                       # the Animation, until something changes
        self.build(strip, side)
        self.show_line(self.line)
        self.show_names()
        self.refresh()

    def build(self, strip, side):
        # the list of saved animations, with its buttons (right side)
        self.list = tkinter.Listbox(side, height=5, width=26, exportselection=False, selectmode="extended")
        self.list.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.list.bind("<Double-Button-1>", lambda e: self.load())
        self.list.bind("<Delete>", lambda e: self.delete())
        for i, (text, action) in enumerate((
                ("Load", self.load),
                ("New", self.new),
                ("Save", self.save),
                ("Save as", self.save_as),
                ("Folder", self.open_folder),
                ("Delete", self.delete),
                ("Export", self.export),
                ("Import", self.take_in))):
            ttk.Button(side, text=text, command=action, width=8).grid(row=1 + i // 3, column=i % 3, pady=1)

        # row 1: play, snap, add and insert; then the time of the chosen pose
        row = ttk.Frame(strip)
        row.pack(fill="x", pady=(4, 2))
        self.play_button = ttk.Button(row, text="Play", command=self.play, width=6)
        self.play_button.pack(side="left")
        ttk.Button(row, text="Snap", command=self.snap, width=6).pack(side="left", padx=(4, 0))
        self.clock = ttk.Label(row, width=13, anchor="center")
        self.clock.pack(side="left", padx=4)
        ttk.Button(row, text="Add pose at", command=self.add).pack(side="left")
        self.when = ttk.Spinbox(row, from_=0, to=3600, increment=STEP, width=6, format="%.2f")
        self.when.set("0.00")
        self.when.pack(side="left", padx=2)
        ttk.Button(row, text="Insert animation", command=self.insert).pack(side="left", padx=(2, 12))
        self.about = ttk.Label(row)
        self.about.pack(side="left")
        self.move_to = ttk.Spinbox(row, from_=0, to=3600, increment=STEP, width=6, format="%.2f",
                                   command=self.typed)
        self.move_to.bind("<Return>", lambda e: self.typed())
        self.move_to.bind("<FocusOut>", lambda e: self.typed())
        self.remover = ttk.Button(row, text="Remove", command=self.remove, width=8)

        # row 2: what is said during the animation, and when
        row = ttk.Frame(strip)
        row.pack(fill="x", pady=(0, 3))
        ttk.Label(row, text="Says").pack(side="left")
        self.words = ttk.Entry(row)
        self.words.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Label(row, text="at").pack(side="left")
        self.words_at = ttk.Spinbox(row, from_=0, to=3600, increment=STEP, width=6, format="%.2f",
                                    command=self.line_typed)
        self.words_at.pack(side="left", padx=2)
        for box in (self.words, self.words_at):
            box.bind("<KeyRelease>", lambda e: self.line_typed())
        ttk.Label(strip, foreground="#666", text="The voice needs a moment to process, so a line at the very start "
                  "may be heard a little late.").pack(anchor="w", pady=(0, 3))

        # the track itself, with a scrollbar
        self.track = tkinter.Canvas(strip, height=96, bg="#2f2f2f", highlightthickness=0)
        self.track.pack(fill="x")
        bar = ttk.Scrollbar(strip, orient="horizontal", command=self.track.xview)
        bar.pack(fill="x")
        self.track.configure(xscrollcommand=bar.set)

        # row 3: the command's file name, and what you say to start it
        row = ttk.Frame(strip)
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Command").pack(side="left")
        self.command = ttk.Entry(row, width=22)
        self.command.pack(side="left", padx=(4, 0))
        self.command.bind("<KeyRelease>", lambda e: self.show_title())
        ttk.Label(row, text=".py").pack(side="left", padx=(0, 12))
        ttk.Label(row, text="You say").pack(side="left")
        self.phrases = ttk.Entry(row)
        self.phrases.pack(side="left", fill="x", expand=True, padx=4)
        self.phrases.bind("<KeyRelease>", lambda e: self.show_title())
        ttk.Label(row, foreground="#666", text="phrases for the command, with commas between").pack(side="left")

        # the mouse and the Delete key on the track
        for event, action in (
                ("<ButtonPress-1>", self.press),
                ("<B1-Motion>", self.dragged),
                ("<ButtonRelease-1>", self.released),
                ("<Double-Button-1>", self.open_pose),
                ("<Delete>", lambda e: self.remove()),
                ("<MouseWheel>", self.wheel),
                ("<Configure>", lambda e: self.paint())):
            self.track.bind(event, action)

    # --- showing it ---

    def refresh(self):
        self.ready = None                       # the poses or times may be different now
        self.paint()

    def paint(self):
        track = self.track

        # Step 1: wipe the track, and work out how long it must be
        track.delete("all")
        end = max([f["time"] for f in self.frames] + [self.now, self.line[1], 4.0]) + 2
        track.configure(scrollregion=(0, 0, max(LEFT + end * self.scale, track.winfo_width()), 96))

        # Step 2: the ruler, with a number every so many seconds
        every = next(s for s in (0.1, 0.5, 1, 5, 10, 60, 600) if s * self.scale >= 45)
        for i in range(int(end / every) + 1):
            x = LEFT + i * every * self.scale
            track.create_line(x, 14, x, LINE, fill="#777")
            track.create_text(x, 7, text=f"{i * every:g}", fill="#bbb", font=("Segoe UI", 8))
        track.create_line(LEFT, LINE, LEFT + end * self.scale, LINE, fill="#777")

        # Step 3: a diamond for each pose, with its name. Red: the pose file is missing
        there = {name.lower() for name in poses.names()}
        for i, frame in enumerate(self.frames):
            x, on = LEFT + frame["time"] * self.scale, i == self.chosen
            missing = frame["pose"].lower() not in there
            colour = "#ff5a4d" if missing else "#ffd60a" if on else "#6db3ff"
            down = LINE + 16 + 14 * (i % 3)                 # names in three rows, so they stay readable
            track.create_line(x, LINE, x, down, fill="#777", tags=("frame", f"n{i}"))
            track.create_polygon(x, LINE - 8, x + 8, LINE, x, LINE + 8, x - 8, LINE, fill=colour,
                                 outline="#000", tags=("frame", f"n{i}"))
            track.create_text(x + 3, down, text=frame["pose"] + (" (missing)" if missing else ""), anchor="w",
                              fill=colour, font=("Segoe UI", 9, "bold" if on else "normal"), tags=("frame", f"n{i}"))

        if self.line[0]:                                    # a green flag where she speaks
            x = LEFT + self.line[1] * self.scale
            track.create_line(x, 14, x, LINE, fill="#7ddc7d", width=2, tags="flag")
            track.create_polygon(x, 14, x + 10, 19, x, 24, fill="#7ddc7d", outline="#000", tags="flag")

        # Step 4: the red line (the playhead)
        self.head = track.create_line(0, 0, 0, 96, fill="#ff3b30", width=2)
        self.move_head()
        self.show_chosen()
        self.show_title()

    def show_title(self):
        title = (self.name or "new animation") + (" *" if self.changed() else "")
        self.editor.strip.configure(text=f"Timeline: {title}")

    def move_head(self):
        x = LEFT + self.now * self.scale
        self.track.coords(self.head, x, 0, x, 96)
        end = self.frames[-1]["time"] if self.frames else 0.0
        self.clock.configure(text=f"{self.now:.2f} / {end:.2f} s")

    def show_chosen(self):
        if self.chosen is None or self.chosen >= len(self.frames):
            self.chosen = None
            self.about.configure(text="")
            self.move_to.pack_forget()
            self.remover.pack_forget()
            return
        frame = self.frames[self.chosen]
        self.about.configure(text=f"{frame['pose'][:18]} at")
        self.move_to.set(f"{frame['time']:.2f}")
        self.move_to.pack(side="left", padx=2)
        self.remover.pack(side="left")

    def changed(self):
        return ((self.frames, self.line, animations.tidy(self.phrases.get()), self.command.get().strip())
                != (self.saved, self.saved_line, self.saved_phrases, self.saved_command))

    def line_typed(self):
        at = self.typed_time(self.words_at)
        line = " ".join(self.words.get().split()), self.line[1] if at is None else at
        if line != self.line:
            self.line = line
            self.paint()

    def show_line(self, line):
        self.line = line
        self.words.delete(0, "end")
        self.words.insert(0, line[0])
        self.words_at.set(f"{line[1]:.2f}")

    def show_phrases(self, name):
        """Show the command's name and phrases as they are on disk, and take them as saved."""
        self.saved_phrases = animations.load_phrases(name) if name else ""
        self.phrases.delete(0, "end")
        self.phrases.insert(0, self.saved_phrases)

        self.saved_command = animations.load_command(name) if name else ""
        self.command.delete(0, "end")
        self.command.insert(0, self.saved_command)

    # --- the poses on the track ---

    def taken(self, moment, but=None):
        return any(abs(f["time"] - moment) < animations.SAME_TIME for i, f in enumerate(self.frames) if i != but)

    def put(self, frames, chosen=None):
        """Use these frames from now on; chosen: the frame, one of them, to choose."""
        self.frames = sorted(frames, key=lambda f: f["time"])
        self.chosen = next((i for i, f in enumerate(self.frames) if f is chosen), None)
        self.refresh()

    def typed_time(self, box):
        try:
            return round(max(0.0, min(3600.0, float(box.get()))), 2)
        except ValueError:
            return None

    def add(self):
        """Add the poses chosen in the list, the first one at the typed time."""
        names = self.editor.chosen_poses()
        moment = self.typed_time(self.when)
        if not names:
            messagebox.showinfo("No pose chosen", "Choose a saved pose in the Poses list first.", parent=self.root)
            return
        if moment is None:
            return

        self.stop()
        self.editor.remember("frames")
        frames, new = list(self.frames), None

        # put them one after another; one that is already at that moment is replaced
        for name in names:
            new = {"time": moment, "pose": name}
            frames = [f for f in frames if abs(f["time"] - moment) >= animations.SAME_TIME] + [new]
            moment = round(moment + NEXT, 2)

        self.when.set(f"{moment:.2f}")
        self.now = new["time"]
        self.put(frames, new)

    def snap(self):
        """Save what you see at the red line as a new pose, put it on the track there and open it."""
        self.stop()
        moment = round(self.now, 2)
        if not self.frames:
            messagebox.showinfo("Nothing to snap", "Add poses to the timeline first.", parent=self.root)
            return
        if self.taken(moment):
            messagebox.showinfo("There is a pose here", "Move the red line between two poses. To change this pose, "
                                "double-click it.", parent=self.root)
            return

        # Step 1: work out the pose at the red line
        try:
            now = self.animation().at(moment)
        except ValueError as e:
            messagebox.showerror("Cannot snap", str(e), parent=self.root)
            return

        if not self.editor.may_leave():                 # the pose you were working on
            return
        pose = {**now, "angles": {part: round(v, 1) for part, v in now["angles"].items()},
                "moves": {part: [round(v, 2) for v in place] for part, place in now["moves"].items()},
                "body": [round(v, 2) for v in now["body"]]}

        # Step 2: ask for a name; an existing pose is replaced only after a yes
        used = {name.lower() for name in poses.names()}
        free = next(f"snap {i}" for i in range(1, 10000) if f"snap {i}" not in used)
        name = simpledialog.askstring("Snap", "Save this moment as a pose called:", parent=self.root,
                                      initialvalue=free)
        if name is None:
            return
        name = name.strip()
        try:
            if os.path.exists(poses.path(name)) and not messagebox.askyesno(
                    "Replace it?", f"There is already a pose called {name}. Replace it?", parent=self.root):
                return
            poses.save(name, pose)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not saved", str(e), parent=self.root)
            return

        # Step 3: put it on the track and open it
        self.editor.remember("frames")
        new = {"time": moment, "pose": name}
        self.put([*self.frames, new], new)
        self.when.set(f"{moment:.2f}")
        self.editor.open(name, poses.load(name))

    def remove(self):
        if self.chosen is not None:
            self.stop()
            self.editor.remember("frames")
            self.put([f for i, f in enumerate(self.frames) if i != self.chosen])

    def typed(self):
        """A time was typed for the chosen pose."""
        moment = self.typed_time(self.move_to)
        if self.chosen is None or moment is None or moment == self.frames[self.chosen]["time"]:
            return
        if self.taken(moment, self.chosen):
            self.show_chosen()                  # one pose at a time: put the old number back
            return
        self.editor.remember("frames")
        moved = {**self.frames[self.chosen], "time": moment}
        self.put([moved if i == self.chosen else f for i, f in enumerate(self.frames)], moved)

    def insert(self):
        """Put a copy of a saved animation in, at the typed time."""
        chosen, moment = self.list.curselection(), self.typed_time(self.when)
        if len(chosen) != 1:
            messagebox.showinfo("No animation chosen", "Choose one saved animation in the Animations list first.",
                                parent=self.root)
            return
        if moment is None:
            return
        name = self.list.get(chosen[0])

        try:
            new = animations.load(name)
            frames = animations.inserted(self.frames, new, moment)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not inserted", f"{name}: {e}", parent=self.root)
            return

        if not new or not messagebox.askyesno(
                "Insert the animation?", f"Insert the {len(new)} poses of {name} at {moment:g} seconds?\n\n"
                "The poses that come after that move to a later time.", parent=self.root):
            return

        self.stop()
        self.editor.remember("frames")
        self.put(frames)

    # --- the mouse ---

    def at_mouse(self, event):
        return max(0.0, (self.track.canvasx(event.x) - LEFT) / self.scale)

    def press(self, event):
        self.track.focus_set()
        self.stop()

        # what is under the mouse? The tags n0, n1, ... are the poses
        x, y = self.track.canvasx(event.x), self.track.canvasy(event.y)
        under = [tag for item in self.track.find_overlapping(x - 2, y - 2, x + 2, y + 2)
                 for tag in self.track.gettags(item)]
        near = [tag for tag in under if tag[0] == "n" and tag[1:].isdigit()]
        self.chosen = int(near[-1][1:]) if near else None

        if near:
            self.drag = {"x": event.x, "from": self.frames[self.chosen]["time"], "moved": False}
            self.go(self.frames[self.chosen]["time"])
        elif "flag" in under:                       # where she speaks
            self.drag = {"x": event.x, "flag": self.line[1], "moved": False}
        else:
            self.drag = {"head": True}
            self.dragged(event)

        self.paint()

    def dragged(self, event):
        if not self.drag:
            return

        # the red line
        if "head" in self.drag:
            self.go(self.at_mouse(event))
            self.when.set(f"{round(self.now / STEP) * STEP:.2f}")
            return

        # a pose or the flag: only after 3 pixels, so that a click is not a drag
        if not self.drag["moved"]:
            if abs(event.x - self.drag["x"]) < 3:
                return
            self.drag["moved"] = True
            if "from" in self.drag:
                self.editor.remember("frames")

        moment = self.drag.get("from", self.drag.get("flag")) + (event.x - self.drag["x"]) / self.scale
        moment = round(max(0.0, round(moment / STEP) * STEP), 2)

        if "flag" in self.drag:
            if moment != self.line[1]:
                self.show_line((self.line[0], moment))
                self.paint()
            return

        if moment != self.frames[self.chosen]["time"] and not self.taken(moment, self.chosen):
            moved = {**self.frames[self.chosen], "time": moment}
            self.put([moved if i == self.chosen else f for i, f in enumerate(self.frames)], moved)
            self.go(moment)

    def released(self, event):
        self.drag = None

    def wheel(self, event):
        """Zoom, keeping the time under the mouse where it is."""
        moment, before = self.at_mouse(event), self.scale
        self.scale = max(8.0, min(600.0, before * 1.15 ** (event.delta / 120)))
        self.paint()
        whole = float(self.track.cget("scrollregion").split()[2])
        self.track.xview_moveto(max(0.0, LEFT + moment * self.scale - event.x) / whole)

    def open_pose(self, event):
        """Double-click on a pose: open it, to change it."""
        self.drag = None
        if self.chosen is not None:
            self.editor.load_pose(self.frames[self.chosen]["pose"])

    # --- playing ---

    def animation(self):
        """What is on the track, ready to play. The pose that is open counts as it is now."""
        if self.ready is None:
            steps = []
            for frame in self.frames:
                if self.editor.name and frame["pose"].lower() == self.editor.name.lower():
                    pose = poses.clean(self.editor.pose)
                else:
                    try:
                        pose = poses.load(frame["pose"])
                    except OSError as e:
                        raise ValueError(f"The pose {frame['pose']} is missing.") from e
                steps.append((frame["time"], pose))
            self.ready = animations.Animation(steps)
        return self.ready

    def go(self, moment):
        """Put the playhead there and show her at that moment."""
        self.now = moment
        self.move_head()
        try:
            self.editor.show(self.animation().at(moment) if self.frames else None)
        except ValueError:
            self.editor.show(None)

    def play(self):
        if self.timer:
            self.stop()
            return
        try:
            self.ready = None                   # a pose file may have been changed by hand
            end = self.animation().length
        except ValueError as e:
            messagebox.showerror("Cannot play", str(e), parent=self.root)
            return

        start = self.now if self.now < end - 0.01 else 0.0          # on from the playhead, or again
        if self.line[1] >= start - 0.01:
            self.said = animations.speak_line(self.line[0], self.line[1] - start)

        self.began = time.perf_counter() - start
        self.play_button.configure(text="Stop")
        self.step()

    def step(self):
        begun = time.perf_counter()
        end = self.animation().length
        self.go(min(end, begun - self.began))
        self.follow()

        if self.now >= end:
            self.said = None                    # let her finish what she is saying
            self.stop()                         # once; press Play to see it again
            return

        self.root.update_idletasks()            # draw now, so the drawing counts in the wait
        self.timer = self.root.after(max(1, round(FRAME - 8 - (time.perf_counter() - begun) * 1000)), self.step)

    def follow(self):
        """Scroll when the playhead leaves the part of the track you see."""
        x, wide = LEFT + self.now * self.scale, self.track.winfo_width()
        left = self.track.canvasx(0)
        if not left <= x <= left + wide:
            whole = float(self.track.cget("scrollregion").split()[2])
            self.track.xview_moveto(max(0.0, x - 40) / whole)

    def stop(self):
        if self.timer:
            self.root.after_cancel(self.timer)
        if self.said:
            animations.hush(self.said)
        self.timer = self.said = None
        self.play_button.configure(text="Play")

    # --- files ---

    def show_names(self):
        self.list.delete(0, "end")
        for name in animations.names():
            self.list.insert("end", name)
            if name == self.name:
                self.list.selection_set("end")
                self.list.see("end")

    def rename_pose(self, old, new):
        """A pose has another name now: the track and what can be undone follow."""
        self.frames = animations.renamed(self.frames, old, new)
        self.saved = animations.renamed(self.saved, old, new)
        self.editor.past = [(what, animations.renamed(before, old, new) if what == "frames" else before)
                            for what, before in self.editor.past]

    def look_again(self):
        if list(self.list.get(0, "end")) != animations.names():
            self.show_names()

    def open(self, name, frames, line=("", 0.0)):
        self.stop()
        self.show_line(line)
        self.saved_line = line
        self.show_phrases(name)
        self.name, self.frames, self.saved = name, copy.deepcopy(frames), copy.deepcopy(frames)
        self.chosen, self.now = None, 0.0
        self.when.set(f"{frames[-1]['time'] + NEXT if frames else 0:.2f}")
        self.editor.forget("frames")
        self.show_names()
        self.refresh()
        self.editor.show(None)

    def may_leave(self):
        if not self.changed():
            return True
        answer = messagebox.askyesnocancel(
            "Unsaved changes", f"Save the changes to the animation {self.name or '(new)'}?", parent=self.root)
        return answer is not None and (not answer or self.save())

    def new(self):
        if self.may_leave():
            self.open(None, [])

    def load(self):
        chosen = self.list.curselection()
        if len(chosen) != 1:
            return
        name = self.list.get(chosen[0])
        if not self.may_leave():
            return
        try:
            self.open(name, animations.load(name), animations.load_line(name))
        except (OSError, ValueError) as e:
            messagebox.showerror("Not loaded", f"{name} could not be read:\n{e}", parent=self.root)

    def save(self):
        return self.write(self.name) if self.name else self.save_as()

    def save_as(self):
        name = simpledialog.askstring("Save the animation", "Name of the animation (also the command that plays it):",
                                      parent=self.root, initialvalue=self.name or "")
        if name is None:
            return False
        name = name.strip()

        try:
            there = os.path.exists(animations.path(name))
            animations.command_word(name)
        except ValueError as e:
            messagebox.showerror("Not saved", str(e), parent=self.root)
            return False

        if there and name != self.name and not messagebox.askyesno(
                "Replace it?", f"There is already an animation called {name}. Replace it?", parent=self.root):
            return False
        return self.write(name)

    def write(self, name):
        if not self.frames:
            messagebox.showinfo("Nothing to save", "Add a pose to the timeline first.", parent=self.root)
            return False

        typed, copied = animations.tidy(self.phrases.get()), name != self.name
        command = self.command.get().strip()
        try:
            # the animation first, then its command, then the phrases in that command
            animations.save(name, self.frames, *self.line)
            self.name, self.saved, self.saved_line = name, copy.deepcopy(self.frames), self.line
            self.write_command(name)
            # a copy under another name does not take the phrases of the first one along
            if typed != self.saved_phrases and animations.command_state(name) == "ours":
                animations.save_phrases(name, typed)

            # a name typed in the Command box renames the file; an empty box leaves it as it is
            if command and command != self.saved_command and animations.command_state(name) == "ours":
                try:
                    animations.rename_command(name, command)
                except (OSError, ValueError) as e:
                    messagebox.showerror("Command not renamed", f"The animation is saved.\n\n{e}", parent=self.root)

            # also shows the file name a new command was given
            self.show_phrases(name)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not saved", str(e), parent=self.root)
            return False
        finally:
            self.show_names()
            self.paint()
        return True

    def write_command(self, name):
        """The command that plays it. One that is there already keeps what you changed in it."""
        state = animations.command_state(name)

        # something else is in that file: ask first; the old one goes to the Recycle Bin
        if state == "other":
            file = os.path.basename(animations.command_path(name))
            if not messagebox.askyesno(
                    "Replace the command?", f"The animation is saved. There is already a command {file} that does "
                    "something else.\n\nReplace it, so that it plays this animation? The old file goes to the "
                    "Recycle Bin.\n\n" + windows.NO_BIN, default="no", parent=self.root):
                return
            windows.recycle([animations.command_path(name)])

        # "ours" means it plays this animation already: then it is left as it is
        if state != "ours":
            animations.save_command(name)

    def delete(self):
        """Move the animations chosen in the list, and their commands, to the Recycle Bin."""
        # Step 1: which ones, and ask
        names = [self.list.get(i) for i in self.list.curselection()]
        if not names:
            return
        what = "this animation" if len(names) == 1 else f"these {len(names)} animations"
        if not messagebox.askyesno("Delete?", f"Move {what} and the commands that play them to the Recycle Bin? "
                                   "The poses stay.\n\n" + self.editor.few(names) + "\n\n" + windows.NO_BIN, icon="warning", default="no",
                                   parent=self.root):
            return

        # Step 2: the files of these animations, and the commands that play them
        files = [animations.path(name) for name in names]
        for name in names:
            try:
                if animations.command_state(name) == "ours":
                    files.append(animations.command_path(name))
            except ValueError:
                pass                                # its name cannot be a command: there is none

        # Step 3: to the Recycle Bin, so they can be put back
        try:
            windows.recycle(files)
        except OSError as e:
            messagebox.showerror("Not deleted", str(e), parent=self.root)

        if self.name and self.name not in animations.names():
            self.name, self.saved, self.saved_line = None, [], ("", 0.0)     # still on the track, as a new animation
            self.saved_phrases = self.saved_command = ""

        self.show_names()
        self.refresh()

    # --- to and from other people (share.py) ---

    def export(self):
        """Write the animation chosen in the list to one file, with its poses, to give to someone."""
        # Step 1: which one? What is open and not saved yet: offer to save it first
        chosen = self.list.curselection()
        if len(chosen) != 1:
            messagebox.showinfo("Export", "Choose one saved animation in the Animations list first.", parent=self.root)
            return
        name = self.list.get(chosen[0])
        if name == self.name and not self.may_leave():
            return

        try:
            data = share.pack(name)
            if self.editor.name in data["poses"] and not self.editor.may_leave():
                return

            # Step 2: where to, and write it. Windows asks before a file is replaced
            target = filedialog.asksaveasfilename(parent=self.root, title="Export the animation", defaultextension=".json",
                                                  initialfile=f"{name} (shared).json", filetypes=[("Animation", "*.json")])
            if not target:
                return
            share.export(name, target)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not exported", f"{name}: {e}", parent=self.root)
            return
        messagebox.showinfo("Exported", f"{name} is in this file, with its {len(data['poses'])} poses:\n\n{target}",
                            parent=self.root)

    def take_in(self):
        """Add an animation that someone exported."""
        # Step 1: which file? share.read() checks it; nothing is saved yet
        source = filedialog.askopenfilename(parent=self.root, title="Import an animation",
                                            filetypes=[("Animation", "*.json")])
        if not source:
            return
        try:
            data = share.read(source)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not imported", f"This file cannot be used: {e}", parent=self.root)
            return

        # Step 2: show what is in it, and ask
        if not messagebox.askyesno(
                "Import this animation?", f"Name: {data['name']}\nPoses: {len(data['poses'])}\n"
                f"Length: {data['frames'][-1]['time']:g} seconds\nSays: {data['say'] or '(nothing)'}\n"
                f"You say: {data['phrases'] or data['name']}\n\nNothing you have is replaced.", parent=self.root):
            return

        # Step 3: a name that is not used yet
        try:
            name = data["name"]
            while share.taken(name):
                name = simpledialog.askstring("This name is taken", f"There is already an animation or command called "
                                              f"{name}. Name for the new one:", parent=self.root,
                                              initialvalue=share.free(name, share.taken))
                if name is None:
                    return
                name = name.strip()

            # Step 4: save it, and open it when that does not close unsaved work
            share.add(data, name)
            if not self.changed():
                self.open(name, animations.load(name), animations.load_line(name))
        except (OSError, ValueError) as e:
            messagebox.showerror("Not imported", str(e), parent=self.root)
            return
        finally:
            self.show_names()
            self.editor.show_names()
        messagebox.showinfo("Imported", f"{name} is in the list now, with a command that plays it.", parent=self.root)

    def open_folder(self):
        self.editor.open_folder(animations.FOLDER)
