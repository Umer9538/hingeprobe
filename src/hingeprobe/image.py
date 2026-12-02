"""Screenshot handling without third-party libraries.

`adb exec-out screencap` (no -p) prints a small header and raw RGBA pixels.
Reading that avoids a PNG decoder; the picture is then shrunk by taking
every Nth pixel and written back out as a small PNG with zlib.
"""

import struct
import zlib
from typing import Dict, List, Optional, Tuple


class Image:
    """RGB image as a list of row bytes (3 bytes per pixel)."""

    def __init__(self, width: int, height: int, rows: List[bytes]):
        self.width = width
        self.height = height
        self.rows = rows

    def pixel(self, x: int, y: int) -> Tuple[int, int, int]:
        r = self.rows[y]
        return r[3 * x], r[3 * x + 1], r[3 * x + 2]


def parse_raw_screencap(data: bytes) -> Optional[Tuple[int, int, bytes]]:
    """Raw screencap bytes -> (width, height, rgba). None if not recognised.

    The header is width, height, pixel format as little-endian uint32, and
    on newer releases a fourth uint32 for the colour space."""
    if len(data) < 16:
        return None
    w, h, fmt = struct.unpack_from("<III", data, 0)
    if not (0 < w <= 20000 and 0 < h <= 20000) or fmt != 1:
        return None
    for header in (16, 12):
        if len(data) == header + w * h * 4:
            return w, h, data[header:]
    return None


def downsample(width: int, height: int, rgba: bytes, factor: int) -> Image:
    """Nearest-neighbour shrink by an integer factor, dropping alpha."""
    step = 4 * factor
    rows = []
    out_w = len(range(0, width, factor))
    for y in range(0, height, factor):
        row = rgba[y * width * 4:(y + 1) * width * 4]
        buf = bytearray(out_w * 3)
        buf[0::3] = row[0::step]
        buf[1::3] = row[1::step]
        buf[2::3] = row[2::step]
        rows.append(bytes(buf))
    return Image(out_w, len(rows), rows)


def write_png(img: Image, path: str) -> None:
    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + r for r in img.rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", img.width, img.height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def read_png(path: str) -> Image:
    """Reads back PNGs written by write_png (8-bit RGB, filter 0 only)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    off, idat, width, height = 8, b"", 0, 0
    while off < len(data):
        n, tag = struct.unpack_from(">I4s", data, off)
        body = data[off + 8:off + 8 + n]
        if tag == b"IHDR":
            width, height, depth, ctype = struct.unpack_from(">IIBB", body, 0)
            if depth != 8 or ctype != 2:
                raise ValueError("only 8-bit RGB PNGs are supported")
        elif tag == b"IDAT":
            idat += body
        off += 12 + n
    raw = zlib.decompress(idat)
    stride = width * 3 + 1
    rows = []
    for y in range(height):
        line = raw[y * stride:(y + 1) * stride]
        if line[0] != 0:
            raise ValueError("only filter type 0 is supported")
        rows.append(line[1:])
    return Image(width, height, rows)


def _uniform(values: bytes, tolerance: int) -> Optional[Tuple[int, int, int]]:
    """If all RGB triples in `values` are within `tolerance` of the first
    one, return that colour, else None."""
    r0, g0, b0 = values[0], values[1], values[2]
    rs, gs, bs = values[0::3], values[1::3], values[2::3]
    if (max(rs) - min(rs) > tolerance or max(gs) - min(gs) > tolerance
            or max(bs) - min(bs) > tolerance):
        return None
    return r0, g0, b0


def _close(a, b, tolerance: int) -> bool:
    return all(abs(x - y) <= tolerance for x, y in zip(a, b))


# Smallest bar, as a fraction of the picture, that is reported. Ordinary page
# padding stays below this: the default React Native screen has 8% plain
# margins on the unfolded display. The system pillarbox seen in the test runs
# was 13.8%.
BAR_MIN = 0.12


def detect_bars(img: Image, margin: float = 0.08, tolerance: int = 6) -> Dict:
    """Measure uniform single-colour bands at the four edges.

    A column counts as part of a side bar when every pixel in it (ignoring
    the top and bottom `margin`, where system bars are drawn) has the same
    colour as the first column. Rows work the same way for top and bottom
    bars. Returns the bar sizes as fractions of the image and their colour.
    """
    w, h = img.width, img.height
    y0, y1 = int(h * margin), max(int(h * (1 - margin)), int(h * margin) + 1)
    x0, x1 = int(w * margin), max(int(w * (1 - margin)), int(w * margin) + 1)

    def column(x: int) -> bytes:
        return b"".join(img.rows[y][3 * x:3 * x + 3] for y in range(y0, y1))

    def row(y: int) -> bytes:
        return img.rows[y][3 * x0:3 * x1]

    def run(indices, getter):
        colour, n = None, 0
        for i in indices:
            c = _uniform(getter(i), tolerance)
            if c is None or (colour is not None and not _close(c, colour, tolerance)):
                break
            colour = colour or c
            n += 1
        return n, colour

    left, lc = run(range(w), column)
    right, rc = run(range(w - 1, -1, -1), column)
    top, tc = run(range(y0, h), row)
    bottom, bc = run(range(y1 - 1, -1, -1), row)
    blank = left >= w  # whole picture is one colour
    res = {
        "blank": blank,
        "left": 0.0 if blank else round(left / w, 4),
        "right": 0.0 if blank else round(right / w, 4),
        "top": 0.0 if (blank or not top) else round((y0 + top) / h, 4),
        "bottom": 0.0 if (blank or not bottom) else round((h - y1 + bottom) / h, 4),
        "left_colour": list(lc) if lc else None,
        "right_colour": list(rc) if rc else None,
        "top_colour": list(tc) if tc else None,
        "bottom_colour": list(bc) if bc else None,
    }
    res["nearly_blank"] = bool(not blank and (res["left"] + res["right"] >= 0.9
                                              or (top + bottom) / max(1, y1 - y0) >= 0.9))
    side = (not blank and res["left"] >= BAR_MIN and res["right"] >= BAR_MIN
            and lc is not None and rc is not None and _close(lc, rc, tolerance))
    res["pillarbox_suspected"] = bool(side)
    # top/bottom runs start below/above the system-bar margin, which is
    # counted as part of the bar when the run is non-empty.
    vert = (not blank and res["top"] >= margin + BAR_MIN and res["bottom"] >= margin + BAR_MIN
            and tc is not None and bc is not None and _close(tc, bc, tolerance))
    res["letterbox_suspected"] = bool(vert)
    return res
