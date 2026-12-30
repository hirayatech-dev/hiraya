"""Drawing pictures quickly, the part that only works on Windows: it uses GDI+, which comes with
Windows. rig.py decides what is drawn and where."""
import ctypes
from ctypes import c_float, c_int, c_uint, c_void_p, c_wchar_p

BGRA = 0xE200B                      # premultiplied, 32 bits a pixel: what the window wants
SMOOTH, FINE = 3, 7                 # how pixels are mixed: quick, or best for shrinking


class Startup(ctypes.Structure):
    """What GDI+ wants to be told when it is started: only the version, 1, matters here."""
    _fields_ = [("version", c_uint), ("callback", c_void_p), ("a", c_int), ("b", c_int)]


class Guid(ctypes.Structure):
    """A long number that Windows uses to name one thing, laid out in memory as Windows wants it."""
    _fields_ = [("a", c_uint), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort),
                ("d", ctypes.c_ubyte * 8)]


# Microsoft's fixed number for "write it as a PNG" (the PNG encoder of GDI+), used by save().
# It is the same on every PC: {557CF406-1A04-11D3-9A73-0000F81EF32E}
PNG = Guid(0x557CF406, 0x1A04, 0x11D3, (ctypes.c_ubyte * 8)(0x9A, 0x73, 0, 0, 0xF8, 0x1E, 0xF3, 0x2E))
_gdi = None
_shades = {}


def call(name, *values):
    """Run one GDI+ function; it answers 0 when all went well."""
    global _gdi
    if _gdi is None:                                    # started once, when first needed
        _gdi = ctypes.WinDLL("gdiplus")
        _gdi.GdiplusStartup(ctypes.byref(c_void_p()), ctypes.byref(Startup(1)), None)
    code = getattr(_gdi, name)(*values)
    if code:
        raise OSError(f"{name} failed ({code})")


def shade(opacity=1.0, light=0.0):
    """A way to draw a picture: see-through (opacity below 1) or lighter (light above 0)."""
    key = round(opacity, 2), round(light, 2)
    if key not in _shades:
        rows = [[float(i == j) for j in range(5)] for i in range(5)]        # no change
        rows[3][3] = key[0]
        rows[4][:3] = [key[1]] * 3
        matrix = (c_float * 25)(*(v for row in rows for v in row))
        made = c_void_p()
        call("GdipCreateImageAttributes", ctypes.byref(made))
        call("GdipSetImageAttributesColorMatrix", made, 0, 1, matrix, None, 0)
        _shades[key] = made
    return _shades[key]


class Picture:
    """A picture in memory that can be drawn, and drawn on."""

    def __init__(self, wide, high, mix=SMOOTH):
        self.wide, self.high = wide, high
        self.pixels = (ctypes.c_ubyte * (wide * high * 4))()
        self.image, self.pen = c_void_p(), c_void_p()
        call("GdipCreateBitmapFromScan0", wide, high, wide * 4, BGRA, self.pixels,
             ctypes.byref(self.image))
        call("GdipGetImageGraphicsContext", self.image, ctypes.byref(self.pen))
        call("GdipSetInterpolationMode", self.pen, mix)
        call("GdipSetPixelOffsetMode", self.pen, 4)     # pixels counted from their corner

    def __del__(self):
        if _gdi and self.pen:
            _gdi.GdipDeleteGraphics(self.pen)
        if _gdi and self.image:
            _gdi.GdipDisposeImage(self.image)

    def clear(self, colour=0):
        """Empty it, or fill it with a colour: 0xFFrrggbb."""
        call("GdipGraphicsClear", self.pen, c_uint(colour))

    def move(self, change):
        """Everything drawn from now on is moved by change: (a, b, c, d, e, f)."""
        matrix = c_void_p()
        call("GdipCreateMatrix2", *(c_float(v) for v in change), ctypes.byref(matrix))
        call("GdipSetWorldTransform", self.pen, matrix)
        call("GdipDeleteMatrix", matrix)

    def draw(self, image, to, part, how=None):
        """Draw a part of an image; to and part are (x, y, width, height). how: see shade()."""
        call("GdipDrawImageRectRect", self.pen, image, *(c_float(v) for v in (*to, *part)),
             2, how, None, None)                        # 2: counted in pixels

    def only_inside(self, points=None):
        """Until this is called again, draw only inside the shape with these corners (moved like
        everything else); no points: draw everywhere."""
        if not points:
            call("GdipResetClip", self.pen)
            return
        path = c_void_p()
        corners = (c_float * (len(points) * 2))(*(v for point in points for v in point))
        call("GdipCreatePath", 1, ctypes.byref(path))
        call("GdipAddPathPolygon", path, corners, len(points))
        call("GdipSetClipPath", self.pen, path, 0)
        call("GdipDeletePath", path)

    def outline(self):
        """The corners of the shape on this picture, which must be in one piece."""
        left, right = [], []
        for y in range(self.high):
            alpha = bytes(self.pixels[y * self.wide * 4 + 3:(y + 1) * self.wide * 4:4])
            seen = [x for x, a in enumerate(alpha) if a > 127]
            if seen:
                left += [(seen[0], y), (seen[0], y + 1)]
                right += [(seen[-1] + 1, y), (seen[-1] + 1, y + 1)]
        return left + right[::-1]

    def data(self):
        """The pixels as bytes, top row first."""
        call("GdipFlush", self.pen, 1)
        return bytes(self.pixels)

    def ppm(self):
        """The pixels as a PPM picture, which Tk can read. Has no see-through parts."""
        data = self.data()
        rgb = bytearray(self.wide * self.high * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = data[2::4], data[1::4], data[0::4]
        return b"P6 %d %d 255\n" % (self.wide, self.high) + bytes(rgb)

    def save(self, path):
        call("GdipFlush", self.pen, 1)
        call("GdipSaveImageToFile", self.image, c_wchar_p(path), ctypes.byref(PNG), None)


def read(path, scale=1.0, box=None, most=None):
    """The PNG at path as a Picture, shrunk or enlarged by scale; box (x, y, width, height)
    takes only that part of it; most: shrink it further so no side is longer."""
    source, wide, high = c_void_p(), c_uint(), c_uint()
    call("GdipCreateBitmapFromFile", c_wchar_p(path), ctypes.byref(source))
    try:
        if box is None:
            call("GdipGetImageWidth", source, ctypes.byref(wide))
            call("GdipGetImageHeight", source, ctypes.byref(high))
            box = 0, 0, wide.value, high.value
        if most:
            scale = min(scale, most / max(box[2:]))
        out = Picture(max(1, round(box[2] * scale)), max(1, round(box[3] * scale)), FINE)
        out.draw(source, (0, 0, out.wide, out.high), box)
        call("GdipFlush", out.pen, 1)
        return out
    finally:
        _gdi.GdipDisposeImage(source)
