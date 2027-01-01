"""The avatar's window, the part that only works on Windows: a see-through window with its own
picture, where Claude Code's window and the mouse pointer are, and the screens. orb.py decides
what is shown and when."""
import ctypes
from ctypes import wintypes


class BitmapHeader(ctypes.Structure):
    # the names and order are those of Windows (BITMAPINFOHEADER)
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG),
                ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


class Blend(ctypes.Structure):
    # how Windows must mix the picture with what is behind it (BLENDFUNCTION)
    _fields_ = [("op", ctypes.c_byte), ("flags", ctypes.c_byte), ("alpha", ctypes.c_ubyte),
                ("format", ctypes.c_byte)]


def claude_window(user, pid):
    """The window Claude Code runs in, found through its console, or None. Under Windows
    Terminal the console's own window is a hidden one, owned by the Terminal window."""
    # tell Python which types these Windows functions take and give
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetConsoleWindow.restype = wintypes.HWND
    user.GetAncestor.restype = wintypes.HWND
    user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user.IsWindowVisible.argtypes = [wintypes.HWND]

    # connect to the console of Claude Code, only to ask which window it has, and let go again. Nothing is
    # read or typed here
    kernel.FreeConsole()                              # one console at a time
    if not pid or not kernel.AttachConsole(pid):
        return None
    window = kernel.GetConsoleWindow()
    kernel.FreeConsole()

    window = window and user.GetAncestor(window, 3)   # 3: the owner at the top
    return window if window and user.IsWindowVisible(window) else None


def terminal_centre(pid):
    """The middle of Claude Code's window, or else of the window in front. None if neither
    can be used (no window, or minimised)."""
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.IsIconic.argtypes = [wintypes.HWND]

    # where that window is on the screen: its place only, not what is in it
    window, box = claude_window(user, pid) or user.GetForegroundWindow(), wintypes.RECT()
    if not window or user.IsIconic(window) or not user.GetWindowRect(window, ctypes.byref(box)):
        return None
    return (box.left + box.right) // 2, (box.top + box.bottom) // 2


def beside_pointer(size, empty=(0, 0, 0, 0)):
    """Where to put the window so it is next to the mouse pointer, on the same screen, or None.
    empty: the see-through space at its left, top, right and bottom, which may be off the screen."""
    user = ctypes.WinDLL("user32")
    user.MonitorFromPoint.restype = wintypes.HANDLE
    user.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]

    class Monitor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("free", wintypes.RECT),
                    ("flags", wintypes.DWORD)]

    # where is the pointer, and on which screen? Asked once, not recorded
    pointer, screen = wintypes.POINT(), Monitor(ctypes.sizeof(Monitor))
    if not user.GetCursorPos(ctypes.byref(pointer)):
        return None
    if not user.GetMonitorInfoW(user.MonitorFromPoint(pointer, 2), ctypes.byref(screen)):
        return None

    free = screen.free                              # without the taskbar
    # right of the pointer, or left of it where there is no room, so it never covers the tip
    l, t, r, b = empty
    x = pointer.x + 16 - l
    if x + size - r > free.right:
        x = pointer.x - 16 - size + r
    y = max(free.top - t, min(pointer.y - size // 2, free.bottom - size + b))
    return x, y


def real_pixels():
    """Call before asking for places and sizes, so they are not scaled."""
    ctypes.windll.user32.SetProcessDPIAware()


def all_screens():
    """(left, top, width, height) of all the screens together."""
    return tuple(ctypes.windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))


def windows_calls():
    """user32 and gdi32 with their argument types (needed on 64-bit Windows)."""
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    H, P = wintypes.HANDLE, ctypes.c_void_p

    # the function, what it gives back, and what it takes
    for dll, name, result, args in (
            (user, "GetParent", H, [H]),
            (user, "GetWindowLongW", wintypes.LONG, [H, ctypes.c_int]),
            (user, "SetWindowLongW", wintypes.LONG, [H, ctypes.c_int, wintypes.LONG]),
            (user, "SetWindowPos", wintypes.BOOL, [H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                                   ctypes.c_int, wintypes.UINT]),
            (user, "GetWindowRect", wintypes.BOOL, [H, ctypes.POINTER(wintypes.RECT)]),
            (user, "GetDC", H, [H]),
            (user, "ReleaseDC", ctypes.c_int, [H, H]),
            (user, "UpdateLayeredWindow", wintypes.BOOL, [H, H, P, P, H, P, wintypes.DWORD, P,
                                                          wintypes.DWORD]),
            (gdi, "CreateCompatibleDC", H, [H]),
            (gdi, "SelectObject", H, [H, H]),
            (gdi, "CreateDIBSection", H, [H, P, wintypes.UINT, ctypes.POINTER(P), H,
                                          wintypes.DWORD])):
        function = getattr(dll, name)
        function.restype, function.argtypes = result, args
    return user, gdi


def focused(own=None):
    """(left, top, right, bottom) of the window you are working in, or None: the desktop, the
    taskbar, a minimised window and `own` (her window) do not count."""
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND
    user.IsIconic.argtypes = user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    # which window is in front
    window = user.GetForegroundWindow()
    if not window or window == own or user.IsIconic(window) or not user.IsWindowVisible(window):
        return None

    # the desktop and the taskbar are windows too: they are known by their kind (class name)
    name = ctypes.create_unicode_buffer(64)
    user.GetClassNameW(window, name, 64)
    if name.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return None

    # where it is on the screen
    box = wintypes.RECT()
    try:                                  # what you see of it, without the invisible border
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
                                              wintypes.DWORD]
        found = dwm.DwmGetWindowAttribute(window, 9, ctypes.byref(box), ctypes.sizeof(box)) == 0
    except OSError:
        found = False
    if not found and not user.GetWindowRect(window, ctypes.byref(box)):
        return None
    return box.left, box.top, box.right, box.bottom


def monitors():
    """(left, top, right, bottom) of each screen, without its taskbar."""
    user = ctypes.windll.user32

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("whole", wintypes.RECT),
                    ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    # Windows calls each() once for every screen
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    def each(monitor, context, rect, data):
        info = Info()
        info.size = ctypes.sizeof(info)
        if user.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info)):
            found.append((info.work.left, info.work.top, info.work.right, info.work.bottom))
        return True

    user.EnumDisplayMonitors(None, None, each, 0)
    return found


class Window:
    """A square window of size pixels that shows its own see-through picture."""

    def __init__(self, widget, size):
        """widget: winfo_id() of a Tk window without a title bar, already sized."""
        # the real window around the Tk one
        self.user, gdi = windows_calls()
        user = self.user
        self.window = user.GetParent(widget)
        # layered (its own see-through picture), not in the taskbar, never takes the keyboard
        user.SetWindowLongW(self.window, -20,
                            user.GetWindowLongW(self.window, -20) | 0x80000 | 0x80 | 0x08000000)

        # a picture in memory of size x size pixels, which show() fills. self.bits is where its pixels are.
        # Windows frees all of it when the avatar closes
        screen = user.GetDC(None)
        self.memory = gdi.CreateCompatibleDC(screen)
        header = BitmapHeader(ctypes.sizeof(BitmapHeader), size, -size, 1, 32)     # -size: top down
        self.bits = ctypes.c_void_p()
        bitmap = gdi.CreateDIBSection(screen, ctypes.byref(header), 0, ctypes.byref(self.bits),
                                      None, 0)
        gdi.SelectObject(self.memory, bitmap)
        user.ReleaseDC(None, screen)

        # used by show() each time
        self.area, self.origin = wintypes.SIZE(size, size), wintypes.POINT(0, 0)
        self.blend = Blend(0, 0, 255, 1)

    def show(self, pixels, place=None):
        """Show a picture: premultiplied BGRA bytes, top row first. place (x, y) puts the window
        there in the same step, so a moving avatar never shows the old picture at the new place."""
        # copy the pixels into the picture, then let Windows show it
        ctypes.memmove(self.bits, pixels, len(pixels))
        to = ctypes.byref(wintypes.POINT(*place)) if place else None
        self.user.UpdateLayeredWindow(self.window, None, to, ctypes.byref(self.area),
                                      self.memory, ctypes.byref(self.origin), 0,
                                      ctypes.byref(self.blend), 2)     # per pixel

    def move(self, x, y, back=False):
        """Put the window at x, y: on top, or behind the other windows. Asked of Windows
        itself: Tk's geometry() ignored the first move after a start."""
        order = 1 if back else -1                               # HWND_BOTTOM, HWND_TOPMOST
        self.user.SetWindowPos(self.window, order, x, y, 0, 0, 0x0001 | 0x0010)  # same size, no focus

    def where(self):
        # also after you dragged it
        box = wintypes.RECT()
        self.user.GetWindowRect(self.window, ctypes.byref(box))
        return box.left, box.top
