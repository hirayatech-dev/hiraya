"""The avatar pose editor, for the avatar with movable parts (/hiraya --pose-editor). Drag a part to turn it, choose
hands, eyes and mouth, and save the pose in the poses folder (poses.py says what is in a file).
timeline.py is the strip at the bottom that puts poses one after another.
rig.py draws her here with the same code as on your screen."""
import copy
import math
import os
import sys

import windows

try:
    import tkinter
    from tkinter import filedialog, messagebox, simpledialog, ttk
except ImportError:
    windows.alert(windows.TK_MISSING)
    sys.exit(1)

import animations
import poses
import rig
import settings_editor
import settings_file
import sway
import timeline
import windows_draw
import windows_orb

FRONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatars", "avatar", "front")
GREY = 0xFF5A5A5A
MUTEX = "Local\\HirayaEditor"                # one editor is enough
TITLE = " - Hiraya avatar pose editor"
HAIR = [name for name, *_ in sway.STRANDS]
MIDDLE = (("Whole body (hips)", "hips_front"), ("Belly", "abdomen_front"), ("Chest", "chest_front"),
          ("Head", "head_front"))
SIDES = (("Upper arm", "arm_{}_front"), ("Forearm", "forearm_{}_front"), ("Hand", "hand_{}_down"),
         ("Thigh", "thigh_{}_front"), ("Lower leg", "leg_{}_front"), ("Foot", "foot_{}_front"),
         ("Eyebrow", "brow_{}_front"))
# parts that also move without turning: name -> how far at most, sideways and up or down
MOVABLE = {**{f"iris_{s}_front": (1.1, 0.7) for s in "lr"}, **{f"brow_{s}_front": (1.0, 1.0) for s in "lr"}}
EYES, MOUTHS = ("open", "half", "closed", "happy"), ("smile", "closed", "half", "open", "happy")
HANDS = ("palm_down", "palm_up", "fist", "one", "two", "three", "four", "five", "back_open", "back_closed",
         "back_fist", "half_heart",
         "two_back", "relaxed")
SIDEWAYS = ("front", "side")        # legs and shoes seen from the front or from the side
FILED = {"back_open": "back"}       # names shown here that differ from those of the pictures and poses
SHOWN = {filed: shown for shown, filed in FILED.items()}
# list in the window -> the start of its look names, and the choice that needs no look
PICTURES = (("Right eye", "eye_r_", EYES), ("Left eye", "eye_l_", EYES), ("Mouth", "mouth_", MOUTHS), ("Right hand", "hand_r_", HANDS),
            ("Left hand", "hand_l_", HANDS),
            ("Right lower leg", "leg_r_", SIDEWAYS), ("Left lower leg", "leg_l_", SIDEWAYS),
            ("Right shoe", "foot_r_", SIDEWAYS), ("Left shoe", "foot_l_", SIDEWAYS))
LABELS = {**{name: label for label, name in MIDDLE},
          **{name.format(s): f"{side} {label.lower()}" for label, name in SIDES
             for s, side in (("r", "Right"), ("l", "Left"))},
          "iris_r_front": "Right eye", "iris_l_front": "Left eye"}
HELP = ("Drag a part to turn it. Drag an eye or eyebrow to move it.\n"
        "Shift + drag: move the whole body.   Drag the background: move the view.\n"
        "Wheel: zoom.   Ctrl+Z: undo.   Ctrl+S: save.\n"
        "In a list, Ctrl or Shift + click chooses more.\n"
        "Timeline: drag a pose to move it, double-click to open it. Snap saves the moment at the red line. Wheel: zoom.\nLeft and right are the avatar's, not yours.")


def other_side(name):
    return name.replace("_l_", "_r_") if "_l_" in name else name.replace("_r_", "_l_")


def grabbed(name):
    """The part that a click on the part `name` takes hold of."""
    if name in LABELS or name is None:
        return name
    return name.replace("sclera", "iris") if name.startswith("sclera") else "head_front"


class Editor:
    def __init__(self, root):
        self.root = root
        self.pose, self.saved, self.name = poses.blank(), poses.blank(), None
        self.past = []                          # ("pose" or "frames", how it was) before each change
        self.preview = None                     # a moment of the timeline, shown instead of the pose
        self.selected = self.hover = self.drag = None
        self.zoom, self.left, self.top = 1.0, 0.0, 0.0      # the view: her square's place in it
        self.rig = self.shot = None
        self.waiting = self.sharpen = None      # work put off until the window is idle
        self.over = None                        # the overlay: {"picture", "x", "y", "wide"}
        self.boxes = {}                         # number box -> how to read its value from the pose
        self.filling = False
        self.timeline = None
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-z>", lambda e: self.undo())
        root.bind("<Control-s>", lambda e: self.save())
        root.bind("<FocusIn>", lambda e: self.look_again() if e.widget is root else None)
        self.refresh()

    # --- the window ---

    def build(self):
        # three columns: left, the view with the timeline under it, and right
        left = ttk.Frame(self.root, padding=8)
        left.pack(side="left", fill="y")
        right = ttk.Frame(self.root, padding=8)
        right.pack(side="right", fill="y")
        middle = ttk.Frame(self.root)
        middle.pack(side="left", fill="both", expand=True)
        self.strip = ttk.LabelFrame(middle, text="Timeline", padding=(6, 0, 6, 4))
        self.strip.pack(side="bottom", fill="x", padx=4, pady=4)

        # the view, where the avatar is drawn, and what the mouse does in it
        self.view = tkinter.Canvas(middle, width=800, height=680, highlightthickness=0, bg="#5a5a5a")
        self.view.pack(fill="both", expand=True)
        self.image = self.view.create_image(0, 0, anchor="nw")
        self.dot = self.view.create_oval(0, 0, 0, 0, fill="#ff3b30", outline="#000", state="hidden")
        self.tag = self.view.create_text(12, 12, anchor="nw", fill="#fff", font=("Segoe UI", 13, "bold"))
        for event, action in (
                ("<Configure>", self.resized),
                ("<Motion>", self.moved_over),
                ("<Leave>", lambda e: self.light(None)),
                ("<ButtonPress-1>", self.press),
                ("<B1-Motion>", self.dragged),
                ("<ButtonRelease-1>", self.released),
                ("<MouseWheel>", self.wheel)):
            self.view.bind(event, action)

        # left: the saved poses, with a search box and buttons
        box = ttk.LabelFrame(left, text="Poses", padding=6)
        box.pack(fill="x")
        find = ttk.Frame(box)
        find.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 3))
        ttk.Label(find, text="Search").pack(side="left")
        self.wanted = tkinter.StringVar()
        search = ttk.Entry(find, textvariable=self.wanted, width=10)
        search.pack(side="left", fill="x", expand=True, padx=(4, 0))
        search.bind("<Escape>", lambda e: self.wanted.set(""))
        self.wanted.trace_add("write", lambda *_: self.show_names())
        self.list = tkinter.Listbox(box, height=9, width=26, exportselection=False,
                                    selectmode="extended")
        self.list.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.list.bind("<Double-Button-1>", lambda e: self.load())
        self.list.bind("<Delete>", lambda e: self.delete())
        self.list.bind("<F2>", lambda e: self.rename())
        for i, (text, action) in enumerate((
                ("Load", self.load),
                ("New", self.new),
                ("Save", self.save),
                ("Save as", self.save_as),
                ("Rename", self.rename),
                ("Folder", self.open_folder),
                ("Delete", self.delete))):
            ttk.Button(box, text=text, command=action, width=8).grid(row=2 + i // 3, column=i % 3, pady=1)

        # left: the animations; timeline.py fills this box
        animated = ttk.LabelFrame(left, text="Animations", padding=6)
        animated.pack(fill="x", pady=(8, 0))

        # left: a picture of your own to draw after, behind or in front of the avatar
        box = ttk.LabelFrame(left, text="Overlay picture", padding=6)
        box.pack(fill="x", pady=8)
        ttk.Button(box, text="Choose...", command=self.choose_overlay).grid(row=0, column=0, sticky="ew")
        ttk.Button(box, text="Remove", command=self.remove_overlay).grid(row=0, column=1, sticky="ew")
        self.moving = tkinter.BooleanVar()
        self.front = tkinter.BooleanVar()
        ttk.Checkbutton(box, text="Move it (drag, wheel to resize)", variable=self.moving).grid(
            row=1, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(box, text="In front of the avatar", variable=self.front, command=self.later).grid(
            row=2, column=0, columnspan=2, sticky="w")
        ttk.Label(box, text="Visible").grid(row=3, column=0, sticky="w")
        self.opacity = tkinter.DoubleVar(value=0.5)
        ttk.Scale(box, from_=0.05, to=1, variable=self.opacity, command=self.later).grid(
            row=3, column=1, sticky="ew")

        # left: the view buttons and the help text
        box = ttk.LabelFrame(left, text="View", padding=6)
        box.pack(fill="x")
        ttk.Button(box, text="Whole body", command=self.whole).pack(side="left", expand=True, fill="x")
        ttk.Button(box, text="Face", command=self.face).pack(side="left", expand=True, fill="x")
        ttk.Label(left, text=HELP, wraplength=230, justify="left").pack(fill="x", pady=8)

        # right: hands, eyes and mouth
        box = ttk.LabelFrame(right, text="Pictures", padding=6)
        box.pack(fill="x")
        self.choices = {}
        for row, (label, start, options) in enumerate(PICTURES):
            ttk.Label(box, text=label, width=15).grid(row=row, column=0, sticky="w")
            choice = ttk.Combobox(box, values=options, state="readonly", width=14)
            choice.grid(row=row, column=1, sticky="ew", pady=1)
            choice.bind("<<ComboboxSelected>>", lambda e, s=start: self.pick_look(s))
            self.choices[start] = choice

        # right: which arm and leg is on top
        box = ttk.LabelFrame(right, text="When crossed, on top", padding=6)
        box.pack(fill="x", pady=8)
        self.crossed = {key: tkinter.StringVar(value="r") for key in ("top", "leg")}
        for row, (key, label) in enumerate((("top", "Arm"), ("leg", "Leg"))):
            ttk.Label(box, text=label, width=8).grid(row=row, column=0, sticky="w")
            for column, (s, side) in enumerate((("r", "Right"), ("l", "Left"))):
                ttk.Radiobutton(box, text=side, value=s, variable=self.crossed[key], command=self.layers).grid(
                    row=row, column=1 + column, padx=4)

        # right: the angle of each part
        box = ttk.LabelFrame(right, text="Angles (degrees, clockwise)", padding=6)
        box.pack(fill="x")
        row = 0
        for label, name in MIDDLE:
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w")
            self.number(box, row, 2, ("angles", name))
            row += 1
        ttk.Label(box, text="Right").grid(row=row, column=2)
        ttk.Label(box, text="Left").grid(row=row, column=4)
        self.fronts = {}                        # arm part -> its tick: over her body
        for label, name in SIDES:
            row += 1
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w")
            for column, s in ((1, "r"), (3, "l")):
                part = name.format(s)
                if rig.limb(part)[0]:
                    self.fronts[part] = tkinter.BooleanVar()
                    ttk.Checkbutton(box, variable=self.fronts[part], command=self.layers).grid(
                        row=row, column=column, padx=(6, 0))
                self.number(box, row, column + 1, ("angles", part))
        ttk.Label(box, text="Ticked: on top of the body").grid(row=row + 1, column=0, columnspan=5, sticky="w")

        # right: where the eyes and eyebrows are
        box = ttk.LabelFrame(right, text="Eyes and eyebrows: position", padding=6)
        box.pack(fill="x", pady=8)
        ttk.Label(box, text="Right").grid(row=0, column=1)
        ttk.Label(box, text="Left").grid(row=0, column=2)
        row = 0
        for label, name in (("Eye", "iris_{}_front"), ("Eyebrow", "brow_{}_front")):
            for axis, way in enumerate(("sideways", "up, down")):
                row += 1
                ttk.Label(box, text=f"{label} {way}").grid(row=row, column=0, sticky="w")
                for column, s in ((1, "r"), (2, "l")):
                    self.number(box, row, column, ("moves", name.format(s), axis), 0.1)
        self.together = tkinter.BooleanVar(value=True)
        ttk.Checkbutton(box, text="Both sides together", variable=self.together).grid(
            row=row + 1, column=0, columnspan=3, sticky="w")

        # right: where the whole body is
        box = ttk.LabelFrame(right, text="Whole body: position (in body heights)", padding=6)
        box.pack(fill="x")
        for row, label in enumerate(("Sideways", "Up, down")):
            ttk.Label(box, text=label, width=16).grid(row=row, column=0, sticky="w")
            self.number(box, row, 1, ("body", row), 0.05)

        row = ttk.Frame(right)
        row.pack(fill="x", pady=8)
        ttk.Button(row, text="Reset this part", command=self.reset_part).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Undo", command=self.undo).pack(side="left", expand=True, fill="x")
        self.timeline = timeline.Timeline(self, self.strip, animated)

    def number(self, parent, row, column, where, step=1.0):
        """A box with a number of the pose in it. where: how to get to that number."""
        box = ttk.Spinbox(parent, from_=-9999, to=9999, increment=step, width=7,
                          command=lambda: self.typed(box))
        box.grid(row=row, column=column, padx=2, pady=1)
        box.bind("<KeyRelease>", lambda e: self.typed(box))
        box.bind("<MouseWheel>", lambda e: "break")          # scrolling past must not change it
        box.bind("<FocusOut>", lambda e: self.fill())
        if where[0] != "body":
            box.bind("<FocusIn>", lambda e: self.select(where[1]))
        self.boxes[box] = where

    # --- the pose and its number boxes ---

    def value(self, where):
        kind, key = where[:2]
        if kind == "angles":
            return self.pose["angles"].get(key, 0.0)
        return self.pose["body"][key] if kind == "body" else self.pose["moves"].get(key, (0, 0))[where[2]]

    def fill(self):
        """Show the pose in the boxes and lists. The box you are typing in is left alone."""
        self.filling = True
        busy = self.root.focus_get()

        # the number boxes
        for box, where in self.boxes.items():
            try:
                same = float(box.get()) == round(self.value(where), 2)
            except ValueError:
                same = False
            if not same and not (box is busy and self.drag is None and box.get().strip() in ("", "-", ".", "-.")):
                box.set(f"{round(self.value(where), 2):g}")

        # the lists, ticks and round buttons
        for label, start, options in PICTURES:
            chosen = self.picked(start, options)
            self.choices[start].set(SHOWN.get(chosen, chosen))
        for part, tick in self.fronts.items():
            tick.set(part in self.pose["front"])
        for key, choice in self.crossed.items():
            choice.set(self.pose[key])

        self.filling = False

    def picked(self, start, options):
        """The picture the pose has in this list. A pose may name both eyes at once (eyes_happy)."""
        starts = (start, "eyes_") if start.startswith("eye_") else (start,)
        return next((look[len(s):] for s in starts for look in self.pose["looks"] if look.startswith(s)), options[0])

    def refresh(self):
        self.fill()
        title = (self.name or "new pose") + (" *" if self.changed() else "")
        self.root.title(title + TITLE)
        if self.timeline:
            self.timeline.ready = None          # it may use this pose
        self.later()

    def show(self, pose):
        """Show a moment of the timeline; None: the pose you are working on."""
        self.preview = pose
        self.later()

    def changed(self):
        return poses.clean(self.pose) != poses.clean(self.saved)

    def remember(self, what="pose"):
        """Call before a change to the pose, or to the "frames" of the timeline, so that it can be
        undone."""
        before = what, copy.deepcopy(self.pose if what == "pose" else self.timeline.frames)
        if not self.past or self.past[-1] != before:
            self.past.append(before)
            del self.past[:-200]
        if what == "pose":
            self.timeline.stop()
            self.preview = None                 # you are changing the pose: show that one

    def forget(self, what):
        """Another file was opened: its earlier changes cannot be undone any more."""
        self.past = [step for step in self.past if step[0] != what]

    def undo(self):
        while self.past:
            what, before = self.past.pop()
            if what == "pose" and before != self.pose:
                self.pose, self.preview = before, None
                break
            if what == "frames" and before != self.timeline.frames:
                self.timeline.put(before)
                break
        self.refresh()

    def typed(self, box):
        try:
            value = float(box.get())
        except ValueError:
            return                                  # half typed, such as "-"
        where = self.boxes[box]
        if self.filling or not math.isfinite(value) or value == round(self.value(where), 2):
            return
        self.remember()
        if where[0] == "angles":
            self.turn(where[1], value)
        elif where[0] == "body":
            self.pose["body"][where[1]] = max(-10.0, min(10.0, value))
        else:
            place = list(self.pose["moves"].get(where[1], (0.0, 0.0)))
            place[where[2]] = value
            self.shift(where[1], *place)
        self.refresh()

    def turn(self, name, degrees):
        self.pose["angles"][name] = degrees
        if name.startswith("brow") and self.together.get():
            self.pose["angles"][other_side(name)] = -degrees

    def shift(self, name, x, y):
        """Move an eye or eyebrow, as far as it may go."""
        most_x, most_y = MOVABLE[name]
        x, y = max(-most_x, min(most_x, x)), max(-most_y, min(most_y, y))
        self.pose["moves"][name] = [round(x, 2), round(y, 2)]
        if self.together.get():                     # eyes look the same way, eyebrows mirror
            mirrored = -x if name.startswith("brow") else x
            self.pose["moves"][other_side(name)] = [round(mirrored, 2), round(y, 2)]

    def pick_look(self, start):
        self.remember()
        options = next(o for _, s, o in PICTURES if s == start)
        chosen = self.choices[start].get()
        if start.startswith("eye_"):
            eyes = {side: self.picked(side, options) for side in ("eye_r_", "eye_l_")}
            eyes[start] = chosen
            self.pose["looks"] = [v for v in self.pose["looks"] if not v.startswith(("eyes_", "eye_"))]
            if eyes["eye_r_"] == eyes["eye_l_"]:            # the same: one name for both
                if chosen != options[0]:
                    self.pose["looks"].append("eyes_" + chosen)
            else:
                self.pose["looks"] += [side + eye for side, eye in eyes.items() if eye != options[0]]
        else:
            self.pose["looks"] = [v for v in self.pose["looks"] if not v.startswith(start)]
            if chosen != options[0]:
                self.pose["looks"].append(start + FILED.get(chosen, chosen))
        self.refresh()

    def layers(self):
        """Which parts are in front was changed."""
        self.remember()
        self.pose["front"] = sorted(part for part, tick in self.fronts.items() if tick.get())
        for key, choice in self.crossed.items():
            self.pose[key] = choice.get()
        self.refresh()

    def reset_part(self):
        if self.selected:
            self.remember()
            self.turn(self.selected, 0.0)
            if self.selected in MOVABLE:
                self.shift(self.selected, 0.0, 0.0)
            self.refresh()

    # --- files ---

    def show_names(self):
        self.list.delete(0, "end")
        for name in self.found():
            self.list.insert("end", name)
            if name == self.name:
                self.list.selection_set("end")
                self.list.see("end")
        if self.timeline:
            self.timeline.paint()               # a pose it uses may be there now, or gone

    def found(self):
        """The names of the poses that have all the words typed in Search."""
        words = self.wanted.get().lower().split()
        return [name for name in poses.names() if all(word in name.lower() for word in words)]

    def look_again(self):
        """Back in this window: show files that were added or removed in the folder."""
        if list(self.list.get(0, "end")) != self.found():
            self.show_names()
        self.timeline.look_again()

    def open_folder(self, folder=None):
        folder = folder or poses.FOLDER
        try:
            os.makedirs(folder, exist_ok=True)
            windows.open_folder(folder)
        except OSError as e:
            messagebox.showerror("Not opened", str(e), parent=self.root)

    def chosen_poses(self):
        return [self.list.get(i) for i in self.list.curselection()]

    def few(self, names):
        """Names under each other, not more than fit in a message."""
        return "\n".join(names[:12]) + (f"\nand {len(names) - 12} more" if len(names) > 12 else "")

    def delete(self):
        """Move the poses chosen in the list to the Recycle Bin, after asking."""
        names = self.chosen_poses()
        if not names:
            return

        # Step 1: which animations need these poses? Say so in the question
        shown = self.few(names)
        used = sorted({user for name in names for user in animations.users(name)})
        if used:
            shown += "\n\nThese animations use them and will not play without:\n" + self.few(used)

        # Step 2: ask
        what = "this pose" if len(names) == 1 else f"these {len(names)} poses"
        if not messagebox.askyesno("Delete?", f"Move {what} to the Recycle Bin?\n\n{shown}\n\n{windows.NO_BIN}", icon="warning",
                                   default="no", parent=self.root):
            return

        # Step 3: to the Recycle Bin, so they can be put back
        try:
            windows.recycle([poses.path(name) for name in names])
        except (OSError, ValueError) as e:
            messagebox.showerror("Not deleted", str(e), parent=self.root)

        if self.name and self.name not in poses.names():
            self.name, self.saved = None, poses.blank()     # still in the window, as a new pose
        self.show_names()
        self.refresh()

    def may_leave(self):
        """False when there are changes and you want to keep them, or saving them failed."""
        if not self.changed():
            return True
        answer = messagebox.askyesnocancel("Unsaved changes", f"Save the changes to {self.name or 'the new pose'}?",
                                           parent=self.root)
        return answer is not None and (not answer or self.save())

    def open(self, name, pose):
        self.name, self.pose, self.saved = name, copy.deepcopy(pose), copy.deepcopy(pose)
        self.preview = None
        self.forget("pose")
        self.show_names()
        self.refresh()

    def new(self):
        if self.may_leave():
            self.open(None, poses.blank())

    def load(self):
        chosen = self.list.curselection()
        if len(chosen) != 1:
            return                                  # one at a time
        self.load_pose(self.list.get(chosen[0]))

    def load_pose(self, name):
        if not self.may_leave():
            return
        try:
            self.open(name, poses.load(name))
        except (OSError, ValueError) as e:
            messagebox.showerror("Not loaded", f"{name} could not be read:\n{e}", parent=self.root)

    def save(self):
        return self.write(self.name) if self.name else self.save_as()

    def save_as(self):
        name = simpledialog.askstring("Save the pose", "Name of the pose:", parent=self.root,
                                      initialvalue=self.name or "")
        if name is None:
            return False
        name = name.strip()
        try:
            there = os.path.exists(poses.path(name))
        except ValueError as e:
            messagebox.showerror("Not saved", str(e), parent=self.root)
            return False
        if there and name != self.name and not messagebox.askyesno(
                "Replace it?", f"There is already a pose called {name}. Replace it?", parent=self.root):
            return False
        return self.write(name)

    def write(self, name):
        try:
            poses.save(name, self.pose)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not saved", str(e), parent=self.root)
            return False
        self.name, self.saved = name, copy.deepcopy(self.pose)
        self.show_names()
        self.refresh()
        return True

    def rename(self):
        """Another name for the pose chosen in the list; animations that use it follow."""
        chosen = self.chosen_poses()
        if len(chosen) != 1:
            messagebox.showinfo("Rename", "Choose one pose in the list first.", parent=self.root)
            return

        # Step 1: ask for the new name
        old = chosen[0]
        new = simpledialog.askstring("Rename the pose", f"New name for {old}:", parent=self.root, initialvalue=old)
        new = (new or "").strip()
        if not new or new == old:
            return

        # Step 2: rename the file, and the name in every saved animation that uses it
        try:
            animations.rename_pose(old, new)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not renamed", str(e), parent=self.root)
            return

        # Step 3: the same in what is open now, and in the settings
        if self.name and self.name.lower() == old.lower():
            self.name = new                                 # changes not saved yet stay
        self.timeline.rename_pose(old, new)
        self.follow_setting(old, new)
        self.show_names()
        self.refresh()

    def follow_setting(self, old, new):
        """The pose the avatar stands in is named in the settings."""
        if str(settings_file.load().get("default_pose", "standing")).lower() != old.lower():
            return
        if messagebox.askyesno("Default pose", f"{old} is the default pose in your settings. Use the new name "
                               "there too?", parent=self.root):
            try:
                settings_editor.write({"default_pose": new})
            except (OSError, ValueError) as e:
                messagebox.showerror("Settings not changed", str(e), parent=self.root)

    def close(self):
        if self.may_leave() and self.timeline.may_leave():
            self.timeline.stop()
            self.root.destroy()

    # --- the view ---

    def square(self):
        """The side, in view pixels, of the square she stands in."""
        return max(200, min(self.view.winfo_width(), self.view.winfo_height())) * 1.3 * self.zoom

    def resized(self, event):
        self.rig = None                             # drawn on a picture as big as the view
        self.whole() if self.shot is None else self.later()

    def whole(self):
        self.zoom = 1.0
        side = self.square()
        self.left, self.top = (self.view.winfo_width() - side) / 2, (self.view.winfo_height() - side) / 2
        self.zoomed()

    def face(self):
        """Close to her head, wherever this pose has it."""
        self.zoom = 5.0
        if not self.rig:
            return
        x, y = self.joint("head_front")
        side = self.square()
        self.left = self.view.winfo_width() / 2 - (x - self.left) * side / self.shown_side
        self.top = self.view.winfo_height() * 0.72 - (y - self.top) * side / self.shown_side
        self.zoomed()

    def zoomed(self):
        """Draw at the new size at once, and again with sharper parts when the wheel rests."""
        self.later()
        if self.sharpen:
            self.root.after_cancel(self.sharpen)
        self.sharpen = self.root.after(180, self.reload)

    def reload(self):
        self.sharpen = None
        if not self.rig or abs(self.rig.size - self.square()) > 2:
            self.rig = None
            self.later()

    def later(self, *_):
        """Draw soon; many changes at once are drawn once."""
        if not self.waiting:
            self.waiting = self.root.after_idle(self.draw)

    def draw(self):
        self.waiting = None
        wide, high = self.view.winfo_width(), self.view.winfo_height()
        if wide < 10 or high < 10:
            return

        # Step 1: the avatar's parts, read again when the size has changed
        side = self.square()
        if not self.rig:
            self.rig = rig.load(FRONT, round(side), windows_draw.Picture(wide, high))
        her, out, k = self.rig, self.rig.out, side / self.rig.size
        self.shown_side = side

        # Step 2: where the avatar stands, on an empty picture
        pose = self.preview or self.pose
        x, y = (v * her.figure * k for v in pose["body"])
        her.base = (k, 0.0, 0.0, k, self.left + x, self.top + y)
        out.move(rig.STILL)
        out.clear(GREY)
        if not self.front.get():
            self.draw_overlay(out, side)

        # Step 3: the hair hangs down; the part under the mouse lights up
        angles = dict(pose["angles"])
        fall = sway.wrap(-her.angle(sway.HEAD, angles))             # her hair, once it hangs still
        angles.update({name: fall for name in HAIR})
        part = None if self.preview else self.selected if self.drag else self.hover or self.selected
        lit = part if self.drag or self.hover else None     # the chosen part only keeps its dot
        light = [p["name"] for p in her.parts if p["name"] == lit
                 or lit == "head_front" and p["parent"] == lit]     # the head with all of the face

        # Step 4: draw, and show the picture in the window
        her.draw(angles, pose["looks"], pose["moves"], pose["front"], pose["top"], pose["leg"], light)
        if self.front.get():
            self.draw_overlay(out, side)
        self.shot = tkinter.PhotoImage(data=out.ppm(), format="ppm")
        self.view.itemconfigure(self.image, image=self.shot)
        self.view.itemconfigure(self.tag, text=LABELS.get(part, "Timeline (click here to go back to the pose)" if self.preview else ""))

        # Step 5: a red dot at the joint of that part
        if part:
            x, y = self.joint(part)
            self.view.coords(self.dot, x - 5, y - 5, x + 5, y + 5)
        self.view.itemconfigure(self.dot, state="normal" if part else "hidden")

    def joint(self, name):
        """Where the joint of a part is in the view."""
        a, b, c, d, e, f = self.rig.changes(self.pose["angles"], self.pose["moves"])[name]
        x, y = self.rig.by_name[name]["pivot"]
        return a * x + c * y + e, b * x + d * y + f

    # --- the mouse ---

    def light(self, name):
        if name != self.hover:
            self.hover = name
            self.later()

    def select(self, name):
        if name != self.selected:
            self.selected = name
            self.later()

    def under(self, event):
        return grabbed(self.rig.at(event.x, event.y)) if self.rig else None

    def moved_over(self, event):
        self.light(None if self.moving.get() and self.over else self.under(event))

    def press(self, event):
        self.view.focus_set()                       # out of the number boxes
        if not self.rig:
            return
        if self.preview:                            # back to the pose you are working on
            self.timeline.stop()
            self.show(None)
            return

        # what did you take hold of?
        part = self.under(event)
        if self.moving.get() and self.over:
            kind = "overlay"
        elif part is None:
            kind = "view"
        elif event.state & 1:                       # Shift
            kind = "body"
        else:
            kind = "move" if part in MOVABLE else "turn"
        if kind in ("turn", "move"):
            self.select(part)
        self.drag = {"kind": kind, "x": event.x, "y": event.y, "begun": False}

    def dragged(self, event):
        drag = self.drag
        if not drag:
            return

        if not drag["begun"]:
            if math.hypot(event.x - drag["x"], event.y - drag["y"]) < 3:
                return                              # a click, not a drag
            drag["begun"] = True
            if drag["kind"] in ("turn", "move", "body"):
                self.remember()

        # how far the mouse went since the last time
        x, y, drag["x"], drag["y"] = drag["x"], drag["y"], event.x, event.y
        dx, dy = event.x - x, event.y - y
        height = self.rig.figure * self.shown_side / self.rig.size      # hers, in view pixels

        # then move what you hold: the view, the overlay, the whole body, an eye or eyebrow, or turn a part
        if drag["kind"] == "view":
            self.left, self.top = self.left + dx, self.top + dy
            return self.later()
        if drag["kind"] == "overlay":
            self.over["x"] += dx / self.shown_side
            self.over["y"] += dy / self.shown_side
            return self.later()
        if drag["kind"] == "body":
            body = drag.setdefault("exact", list(self.pose["body"]))
            body[0], body[1] = body[0] + dx / height, body[1] + dy / height
            self.pose["body"] = [round(v, 2) for v in body]
        elif drag["kind"] == "move":
            a, b, c, d, _, _ = self.rig.changes(self.pose["angles"])["head_front"]
            along = rig.back((a, b, c, d, 0, 0), dx, dy)                # as her head is turned
            scale = 100 / self.rig.figure
            place = drag.setdefault("exact", list(self.pose["moves"].get(self.selected, (0.0, 0.0))))
            place[0], place[1] = place[0] + along[0] * scale, place[1] + along[1] * scale
            self.shift(self.selected, *place)
        else:
            px, py = self.joint(self.selected)
            step = math.degrees(math.atan2(event.y - py, event.x - px) - math.atan2(y - py, x - px))
            exact = drag.get("exact", self.pose["angles"].get(self.selected, 0.0)) + sway.wrap(step)
            drag["exact"] = exact
            self.turn(self.selected, float(round(exact)))

        self.refresh()

    def released(self, event):
        self.drag = None
        self.refresh()

    def wheel(self, event):
        factor = 1.15 ** (event.delta / 120)
        side = self.square()
        if self.moving.get() and self.over:
            over = self.over
            factor = max(0.05, min(8.0, over["wide"] * factor)) / over["wide"]
            x, y = (event.x - self.left) / side, (event.y - self.top) / side    # stays under the mouse
            over["x"], over["y"] = x - (x - over["x"]) * factor, y - (y - over["y"]) * factor
            over["wide"] *= factor
            return self.later()
        before, self.zoom = self.zoom, max(0.4, min(8.0, self.zoom * factor))
        factor = self.zoom / before
        self.left, self.top = event.x - (event.x - self.left) * factor, event.y - (event.y - self.top) * factor
        self.zoomed()

    # --- the overlay picture ---

    def choose_overlay(self):
        path = filedialog.askopenfilename(parent=self.root, title="Overlay picture", filetypes=[
            ("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif"), ("All files", "*.*")])
        if path:
            self.set_overlay(path)

    def set_overlay(self, path):
        try:
            picture = windows_draw.read(os.path.normpath(path), most=1600)
        except OSError:
            messagebox.showerror("Not opened", "That picture could not be read. Try a PNG or JPG.", parent=self.root)
            return
        wide = 0.68 * min(1.0, picture.wide / picture.high)         # about as tall as she is
        tall = wide * picture.high / picture.wide
        self.over = {"picture": picture, "x": 0.5 - wide / 2, "y": 0.5 - tall / 2, "wide": wide}
        self.later()

    def remove_overlay(self):
        self.over = None
        self.moving.set(False)
        self.later()

    def draw_overlay(self, out, side):
        if self.over:
            p, wide = self.over["picture"], self.over["wide"] * side
            out.draw(p.image, (self.left + self.over["x"] * side, self.top + self.over["y"] * side, wide,
                               wide * p.high / p.wide), (0, 0, p.wide, p.high),
                     windows_draw.shade(opacity=self.opacity.get()))


def main():
    if not windows.claim(MUTEX):
        windows.bring_forward(TITLE)            # the one that is open
        return 0
    windows_orb.real_pixels()
    root = tkinter.Tk()
    try:
        rig.read(FRONT)
        editor = Editor(root)
        editor.show_names()
    except (OSError, ValueError, KeyError) as e:
        messagebox.showerror("Hiraya avatar pose editor", f"The avatar's parts could not be read:\n{e}")
        return 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
