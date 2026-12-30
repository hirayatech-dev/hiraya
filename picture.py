"""A PNG picture as the avatar: read it (standard library only) and draw it, a little bigger and
with a stronger glow the louder she is. Pictures are lists of (width, height, bytes) where the
bytes are premultiplied BGRA, top row first, as the window wants them."""
import math
import struct
import zlib

LARGEST = 2048                     # pixels a side; bigger takes too long to read
REST, GROW = 0.78, 0.10            # the picture's share of the window, and how much it grows


def read_png(path):
    """(width, height, premultiplied BGRA). Raises ValueError for a PNG it cannot read. A PNG is a row of
    sections, each with a length, a name of four letters and its data."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    at, packed, palette, clear = 8, [], b"", b""
    width = height = 0
    while at + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        at += length + 12
        if kind == b"IHDR":        # the header: size and kind of picture
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or interlace or colour not in (0, 2, 3, 4, 6):
                raise ValueError("save it as an 8-bit PNG without interlacing")
            if not (0 < width <= LARGEST and 0 < height <= LARGEST):
                raise ValueError(f"make it at most {LARGEST} pixels a side")
        elif kind == b"PLTE":        # the palette: its colours, if it has only a few
            palette = body
        elif kind == b"tRNS":        # how see-through each of those colours is
            clear = body
        elif kind == b"IDAT":        # the pixels, compressed; may come in several pieces
            packed.append(body)
    if not width or not packed:
        raise ValueError("the PNG is incomplete")
    step = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour]          # bytes per pixel in the file
    row = width * step
    raw = zlib.decompress(b"".join(packed))
    if len(raw) < (row + 1) * height:
        raise ValueError("the PNG is incomplete")
    above, pixels = bytearray(row), bytearray(width * height * 4)
    for y in range(height):
        start = y * (row + 1)
        kind, line = raw[start], bytearray(raw[start + 1:start + 1 + row])
        for i in range(row):                               # undo the PNG row filter
            left = line[i - step] if i >= step else 0
            up, corner = above[i], above[i - step] if i >= step else 0
            if kind == 1:
                line[i] = (line[i] + left) & 255
            elif kind == 2:
                line[i] = (line[i] + up) & 255
            elif kind == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif kind == 4:
                guess = left + up - corner
                a, b, c = abs(guess - left), abs(guess - up), abs(guess - corner)
                line[i] = (line[i] + (left if a <= b and a <= c else up if b <= c else corner)) & 255
        above = line
        for x in range(width):
            v = line[x * step:x * step + step]
            if colour == 6:
                r, g, b, a = v
            elif colour == 2:
                r, g, b, a = v[0], v[1], v[2], 255
            elif colour == 3:
                r, g, b = palette[v[0] * 3:v[0] * 3 + 3]
                a = clear[v[0]] if v[0] < len(clear) else 255
            else:
                r = g = b = v[0]
                a = v[1] if colour == 4 else 255
            i = (y * width + x) * 4
            pixels[i:i + 4] = (b * a // 255, g * a // 255, r * a // 255, a)
    return width, height, bytes(pixels)


def resize(picture, wide, high):
    """The picture at another size; each new pixel is the average of those it covers."""
    width, height, pixels = picture
    xs = [(x * width // wide, max(x * width // wide + 1, (x + 1) * width // wide))
          for x in range(wide)]
    out = bytearray(wide * high * 4)
    for y in range(high):
        top = y * height // high
        bottom = max(top + 1, (y + 1) * height // high)
        for x, (left, right) in enumerate(xs):
            total = [0, 0, 0, 0]
            for row in range(top, bottom):
                part = pixels[(row * width + left) * 4:(row * width + right) * 4]
                for c in range(4):
                    total[c] += sum(part[c::4])
            count = (bottom - top) * (right - left)
            i = (y * wide + x) * 4
            out[i:i + 4] = bytes(t // count for t in total)
    return wide, high, bytes(out)


def fit(picture, box):
    """The picture as large as fits in a square of box pixels, keeping its shape."""
    width, height, _ = picture
    scale = box / max(width, height)
    return resize(picture, max(1, round(width * scale)), max(1, round(height * scale)))


def still(picture, size):
    """One window picture with no glow: the picture, already fitted to the window, in the middle."""
    width, height, pixels = picture
    out = bytearray(size * size * 4)
    left, top = (size - width) // 2, (size - height) // 2
    for y in range(height):
        o = ((top + y) * size + left) * 4
        out[o:o + width * 4] = pixels[y * width * 4:(y + 1) * width * 4]
    return bytes(out)


def margins(picture, size, share=REST):
    """The empty space (left, top, right, bottom), in window pixels, between the window edge and
    the visible part of picture at rest. picture is already fitted to the window (see fit), and
    is shown at that share of it."""
    width, height, pixels = picture
    alpha = pixels[3::4]
    rows = [y for y in range(height) if any(alpha[y * width:(y + 1) * width])]
    cols = [x for x in range(width) if any(alpha[x::width])]
    if not rows or not cols:
        return (size // 10,) * 4
    shown = (size * share) / max(width, height)           # window pixels for one picture pixel
    over_x, over_y = (size - width * shown) / 2, (size - height * shown) / 2
    return (int(over_x + cols[0] * shown), int(over_y + rows[0] * shown),
            int(over_x + (width - 1 - cols[-1]) * shown),
            int(over_y + (height - 1 - rows[-1]) * shown))


def halo(picture, size):
    """How strong the glow is at each pixel of the window (0 to 1): the picture's outline,
    blurred. Worked out at a quarter of the size, which is enough for something soft."""
    small = max(1, size // 4)
    width, height, pixels = fit(picture, max(1, round(small * (REST + GROW))))
    mask = [0.0] * (small * small)
    left, top = (small - width) // 2, (small - height) // 2
    for y in range(height):
        for x in range(width):
            mask[(top + y) * small + left + x] = pixels[(y * width + x) * 4 + 3] / 255
    reach = max(1, small // 20)
    for _ in range(3):                                   # three box blurs look like a soft one
        for step, line in ((1, small), (small, 1)):      # across, then down
            done = [0.0] * len(mask)
            for n in range(small):
                values = [mask[n * line + i * step] for i in range(small)]
                for i in range(small):
                    done[n * line + i * step] = sum(values[max(0, i - reach):i + reach + 1]) / (
                        2 * reach + 1)
            mask = done
    soft = []
    for y in range(size):
        v = min(small - 1.001, y * small / size)
        for x in range(size):
            u = min(small - 1.001, x * small / size)
            i, fx, fy = int(v) * small + int(u), u % 1, v % 1
            high = mask[i] * (1 - fx) + mask[i + 1] * fx
            low = mask[i + small] * (1 - fx) + mask[i + small + 1] * fx
            soft.append(high * (1 - fy) + low * fy)
    return soft


def frame(picture, soft, size, rgb, glow):
    """One window picture: the glow in the colour rgb with the avatar on top. glow is 0 to 1."""
    width, height, pixels = fit(picture, max(1, round(size * (REST + GROW * glow))))
    strength = 0.25 + 0.75 * glow
    out = bytearray(size * size * 4)
    for n, value in enumerate(soft):
        alpha = min(1.0, value * 1.6) * strength
        if alpha > 0.004:
            out[n * 4:n * 4 + 4] = (int(rgb[2] * alpha), int(rgb[1] * alpha),
                                    int(rgb[0] * alpha), int(255 * alpha))
    left, top = (size - width) // 2, (size - height) // 2
    for y in range(height):
        for x in range(width):
            i = (y * width + x) * 4
            a = pixels[i + 3]
            if not a:
                continue
            o = ((top + y) * size + left + x) * 4
            for c in range(3):
                out[o + c] = min(255, pixels[i + c] + out[o + c] * (255 - a) // 255)
            out[o + 3] = a + out[o + 3] * (255 - a) // 255
    return bytes(out)


def turn(pixels, size, angle):
    """A square window picture turned clockwise by angle (radians) around its middle."""
    source = memoryview(pixels).cast("I")               # one number per pixel: quick enough
    out = bytearray(size * size * 4)
    target = memoryview(out).cast("I")
    c, s, mid = math.cos(angle), math.sin(angle), (size - 1) / 2
    for y in range(size):
        dy = y - mid
        u = mid - mid * c + dy * s + 0.5
        v = mid + mid * s + dy * c + 0.5
        for n in range(y * size, (y + 1) * size):
            if 0 <= u < size and 0 <= v < size:
                target[n] = source[int(v) * size + int(u)]
            u += c
            v -= s
    return bytes(out)
