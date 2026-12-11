#!/usr/bin/env python3
"""The Fridge at 3 A.M. -- the cut onion makes the whole fridge cry.

One frame, one joke: a huge half-cut onion shrugs innocently on its
plate while every other food on both shelves sobs into tissues.
Pure standard library: a tiny scanline rasteriser renders the scene
at 2x and box-downsamples to a 1024x1024 PNG, so the program runs
anywhere Python 3 does, with no packages to install.
"""
import math
import os
import random
import struct
import zlib

S = 2            # supersample factor
W = H = 1024
INK = (18, 24, 38)


class Canvas:
    """RGB framebuffer with alpha-blended shape stamps (1024 coords)."""

    def __init__(self):
        self.w = self.h = W * S
        self.px = bytearray(self.w * self.h * 3)

    def _blend(self, x, y, col, a):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if a >= 255:
                self.px[i:i + 3] = bytes(col)
            else:
                ia = 255 - a
                self.px[i] = (col[0] * a + self.px[i] * ia) // 255
                self.px[i + 1] = (col[1] * a + self.px[i + 1] * ia) // 255
                self.px[i + 2] = (col[2] * a + self.px[i + 2] * ia) // 255

    def _span(self, x0, x1, y, col, a):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        if a >= 255:
            i = (y * self.w + x0) * 3
            self.px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
        else:
            for x in range(x0, x1 + 1):
                self._blend(x, y, col, a)

    def rect(self, box, col, a=255):
        x0, y0, x1, y1 = [int(v * S) for v in box]
        for y in range(y0, y1 + 1):
            self._span(x0, x1, y, col, a)

    def ellipse(self, box, col, a=255):
        x0, y0, x1, y1 = [v * S for v in box]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(1.0, (x1 - x0) / 2), max(1.0, (y1 - y0) / 2)
        for y in range(int(y0), int(y1) + 1):
            t = (y - cy) / ry
            if abs(t) <= 1:
                dx = rx * math.sqrt(1 - t * t)
                self._span(int(cx - dx), int(cx + dx), y, col, a)

    def polygon(self, pts, col, a=255):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(p)):
                x0, y0 = p[i]
                x1, y1 = p[(i + 1) % len(p)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(int(nodes[i]), int(nodes[i + 1]), y, col, a)

    def disc(self, cx, cy, r, col, a=255):
        self.ellipse([cx - r, cy - r, cx + r, cy + r], col, a)

    def line(self, pts, col, width=4, a=255):
        r = width / 2
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * S / 2))
            for t in range(steps + 1):
                self.disc(x0 + (x1 - x0) * t / steps,
                          y0 + (y1 - y0) * t / steps, r, col, a)

    def arc(self, box, start, end, col, width=5, a=255):
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        sweep = (end - start) % 360 or 360
        steps = max(8, int(sweep * max(rx, ry) / 28))
        pts = []
        for i in range(steps + 1):
            t = math.radians(start + sweep * i / steps)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.line(pts, col, width, a)

    def outline_ellipse(self, box, col, width=5, a=255):
        self.arc(box, 0, 360, col, width, a)

    def pieslice(self, box, start, end, col, a=255):
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        sweep = (end - start) % 360 or 360
        pts = [(cx, cy)]
        for i in range(65):
            t = math.radians(start + sweep * i / 64)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.polygon(pts, col, a)

    def rounded(self, box, r, col, a=255):
        x0, y0, x1, y1 = box
        self.rect([x0 + r, y0, x1 - r, y1], col, a)
        self.rect([x0, y0 + r, x1, y1 - r], col, a)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.disc(cx, cy, r, col, a)

    def rounded_outline(self, box, r, col, width=5):
        x0, y0, x1, y1 = box
        self.line([(x0 + r, y0), (x1 - r, y0)], col, width)
        self.line([(x0 + r, y1), (x1 - r, y1)], col, width)
        self.line([(x0, y0 + r), (x0, y1 - r)], col, width)
        self.line([(x1, y0 + r), (x1, y1 - r)], col, width)
        self.arc([x0, y0, x0 + 2 * r, y0 + 2 * r], 180, 270, col, width)
        self.arc([x1 - 2 * r, y0, x1, y0 + 2 * r], 270, 360, col, width)
        self.arc([x1 - 2 * r, y1 - 2 * r, x1, y1], 0, 90, col, width)
        self.arc([x0, y1 - 2 * r, x0 + 2 * r, y1], 90, 180, col, width)

    def shape(self, pts, col, outline=INK, width=5):
        self.polygon(pts, col)
        self.line(pts + [pts[0]], outline, width)

    def blob(self, box, col, outline=INK, width=5):
        self.ellipse(box, col)
        self.outline_ellipse(box, outline, width)

    def downsample_png(self):
        raw = bytearray()
        src, sw = self.px, self.w
        for y in range(H):
            raw.append(0)
            r0 = (2 * y) * sw * 3
            r1 = (2 * y + 1) * sw * 3
            for x in range(W):
                i = r0 + 6 * x
                j = r1 + 6 * x
                raw += bytes(((src[i] + src[i + 3] + src[j] + src[j + 3]) // 4,
                              (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4]) // 4,
                              (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5]) // 4))

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

        ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


# ---------------------------------------------------------------- scene

def fridge(d):
    for y in range(H):
        t = y / H
        d.rect([0, y, W, y + 1],
               (int(12 + 16 * t), int(26 + 24 * t), int(48 + 34 * t)))
    # bulb glow, cold light pooling from the top (soft stepped falloff)
    for i in range(10):
        t = i / 9
        d.ellipse([150 + 270 * t, -340 + 240 * t,
                   874 - 270 * t, 520 - 300 * t], (195, 225, 255), 13)
    d.rounded_outline([28, 28, 996, 996], 36, (150, 190, 225), 9)
    d.rounded_outline([54, 54, 970, 970], 28, (70, 105, 145), 5)
    d.rounded([392, 62, 632, 96], 17, (240, 248, 255))
    d.rounded_outline([392, 62, 632, 96], 17, (170, 205, 235), 4)
    for y in (392, 928):                       # two glass shelves
        d.rounded([64, y, 960, y + 22], 10, (92, 128, 168))
        d.rounded_outline([64, y, 960, y + 22], 10, (165, 200, 232), 4)
        d.line([(86, y + 7), (938, y + 7)], (205, 228, 250), 4)
    rng = random.Random(42)                    # condensation texture
    for _ in range(80):
        d.disc(rng.randint(80, 944), rng.randint(80, 944),
               rng.randint(2, 5), (200, 225, 255), 42)
    # clock: hands say 3, tiny label agrees
    cx, cy, r = 150, 168, 62
    d.blob([cx - r, cy - r, cx + r, cy + r], (245, 248, 252), INK, 7)
    d.line([(cx, cy), (cx, cy - 42)], INK, 9)
    d.line([(cx, cy), (cx + 42, cy)], (210, 60, 70), 9)
    d.disc(cx, cy, 8, INK)
    glyphs = {"3": ["111", "001", "011", "001", "111"],
              ":": ["0", "1", "0", "1", "0"],
              "0": ["111", "101", "101", "101", "111"]}
    x = cx - 34
    for ch in "3:00":
        g = glyphs[ch]
        for row, line in enumerate(g):
            for col, bit in enumerate(line):
                if bit == "1":
                    d.rect([x + col * 7, cy + 84 + row * 7,
                            x + col * 7 + 6, cy + 90 + row * 7],
                           (220, 238, 255))
        x += (len(g[0]) + 1) * 7


def eyes(d, cx, cy, gap=38, red=True):
    for s in (-1, 1):
        x = cx + s * gap // 2
        if red:
            d.blob([x - 16, cy - 16, x + 16, cy + 16],
                   (255, 205, 205), (235, 120, 130), 3)
        d.disc(x, cy, 11, INK)
        d.disc(x - 3, cy - 4, 4, (255, 255, 255))


def wail(d, cx, cy):
    d.blob([cx - 17, cy - 8, cx + 17, cy + 30], (120, 40, 55), INK, 5)
    d.ellipse([cx - 10, cy + 10, cx + 10, cy + 27], (245, 130, 150))


def tears(d, cx, cy, gap=38, length=100):
    for s in (-1, 1):
        x = cx + s * gap // 2
        for off, wdt, col, a in ((-13, 9, (90, 180, 245), 205),
                                 (0, 12, (130, 205, 255), 230),
                                 (13, 8, (90, 180, 245), 195)):
            pts = [(x + off + 9 * math.sin(yy / 38 + s), cy + yy)
                   for yy in range(8, length, 13)]
            d.line(pts, col, wdt, a)
        for yy in (length + 8, length + 38):   # falling droplets
            d.polygon([(x, cy + yy - 16), (x - 13, cy + yy + 12),
                       (x + 13, cy + yy + 12)], (140, 210, 255), 230)
            d.ellipse([x - 13, cy + yy, x + 13, cy + yy + 24],
                      (140, 210, 255), 230)


def tissue(d, x, y, flip=1):
    d.shape([(x, y), (x + flip * 58, y - 34), (x + flip * 74, y + 22),
             (x + flip * 18, y + 38)], (250, 252, 255), (170, 195, 220), 4)
    d.line([(x + flip * 10, y + 4), (x + flip * 52, y - 12)],
           (200, 220, 240), 4)


def cry_face(d, cx, cy, gap=38, length=100):
    tears(d, cx, cy, gap, length)
    eyes(d, cx, cy, gap)
    wail(d, cx, cy + 34)


def milk(d, cx, base):
    d.shape([(cx - 62, base), (cx - 62, base - 190), (cx - 30, base - 248),
             (cx + 30, base - 248), (cx + 62, base - 190), (cx + 62, base)],
            (245, 248, 252), INK, 6)
    d.rect([cx - 30, base - 272, cx + 30, base - 246], (205, 60, 72))
    d.line([(cx - 30, base - 272), (cx + 30, base - 272),
            (cx + 30, base - 246), (cx - 30, base - 246),
            (cx - 30, base - 272)], INK, 5)
    d.rect([cx - 62, base - 190, cx + 62, base - 150], (90, 170, 235))
    d.blob([cx - 30, base - 92, cx + 30, base - 34], (255, 205, 90), INK, 4)
    cry_face(d, cx, base - 128, 40, 102)
    tissue(d, cx + 58, base - 70, 1)


def cheese(d, cx, base):
    d.shape([(cx - 105, base), (cx + 105, base - 58), (cx + 105, base)],
            (255, 196, 64), INK, 6)
    d.shape([(cx - 105, base), (cx + 105, base - 58), (cx + 72, base - 118),
             (cx - 72, base - 58)], (255, 220, 110), INK, 6)
    for x, y, r in ((cx - 38, base - 34, 17), (cx + 42, base - 28, 13),
                    (cx + 8, base - 72, 11)):
        d.blob([x - r, y - r, x + r, y + r], (232, 158, 38), (190, 120, 25), 4)
    cry_face(d, cx + 8, base - 88, 38, 88)
    tissue(d, cx - 72, base - 46, -1)


def egg(d, cx, base):
    d.blob([cx - 52, base - 142, cx + 52, base], (255, 246, 228), INK, 6)
    cry_face(d, cx, base - 84, 36, 74)


def carrot(d, cx, base):
    for dx in (-52, 0, 52):
        d.line([(cx, base - 196), (cx + dx, base - 262)], (70, 190, 95), 15)
    d.shape([(cx - 48, base - 205), (cx + 48, base - 205), (cx, base)],
            (250, 138, 55), INK, 6)
    for yy in (-168, -128, -88):
        d.line([(cx - 30, base + yy), (cx + 8, base + yy + 8)],
               (205, 95, 35), 6)
    cry_face(d, cx, base - 150, 36, 92)
    tissue(d, cx + 44, base - 104, 1)


def tomato(d, cx, base):
    d.blob([cx - 66, base - 126, cx + 66, base], (238, 72, 66), INK, 6)
    d.shape([(cx, base - 142), (cx - 14, base - 112), (cx - 48, base - 126),
             (cx - 24, base - 102), (cx + 24, base - 102),
             (cx + 48, base - 126), (cx + 14, base - 112)],
            (70, 185, 90), INK, 4)
    d.ellipse([cx - 46, base - 104, cx - 22, base - 72], (255, 150, 140))
    cry_face(d, cx, base - 72, 38, 42)


def onion(d):
    # vapor wisps rising off the cut face
    for x0 in (470, 540, 610):
        pts = [(x0 + 22 * math.sin(t / 2.6), 500 - t * 9) for t in range(16)]
        d.line(pts, (220, 185, 255), 9, 165)
    # plate and the cut wedge resting on it
    d.blob([292, 838, 732, 928], (235, 242, 250), INK, 6)
    d.ellipse([332, 852, 692, 912], (195, 215, 235))
    d.pieslice([612, 796, 756, 940], 200, 340, (255, 248, 252))
    d.arc([612, 796, 756, 940], 200, 340, INK, 6)
    for r in (52, 34):
        d.arc([684 - r, 868 - r, 684 + r, 868 + r], 200, 340,
              (205, 140, 205), 7)
    # bulb: skin half on the left, cut rings on the right
    d.pieslice([342, 470, 682, 880], 90, 270, (250, 238, 248))
    d.pieslice([342, 470, 682, 880], 270, 90, (255, 248, 252))
    d.outline_ellipse([342, 470, 682, 880], INK, 7)
    d.line([(512, 470), (512, 880)], INK, 6)
    for r in (150, 118, 86, 54):
        d.arc([512 - r, 675 - r, 512 + r, 675 + r], 270, 90,
              (205, 140, 205), 9)
    for dx in (-118, -76, -36):
        d.arc([512 + dx - 70, 500, 512 + dx + 70, 850], 95, 265,
              (225, 170, 220), 7)
    for dx in (-34, 0, 34):                    # sprout
        d.line([(512 + dx // 2, 486), (512 + dx, 420)], (80, 200, 105), 11)
    for dx in (-50, -18, 18, 50):              # roots
        d.line([(512 + dx, 872), (512 + dx * 2, 902)], (235, 220, 200), 6)
    # the innocent face: dry eyes, smug smile, shrug
    for s in (-1, 1):
        x = 438 + s * 21
        d.disc(x, 640, 11, INK)
        d.disc(x + 3, 636, 4, (255, 255, 255))
    d.arc([414, 664, 462, 700], 20, 150, INK, 7)
    d.ellipse([382, 668, 416, 692], (255, 180, 200), 170)
    d.line([(372, 730), (306, 682)], INK, 13)
    d.blob([288, 664, 322, 698], (250, 238, 248), INK, 5)
    d.line([(640, 730), (706, 682)], INK, 13)
    d.blob([690, 664, 724, 698], (250, 238, 248), INK, 5)


def render():
    d = Canvas()
    fridge(d)
    milk(d, 330, 392)                          # top shelf, sobbing
    cheese(d, 650, 392)
    egg(d, 862, 392)
    onion(d)                                   # the culprit, centre stage
    carrot(d, 185, 928)                        # bottom shelf, sobbing
    tomato(d, 838, 928)
    d.ellipse([96, 900, 928, 958], (95, 180, 245), 110)   # tear puddle
    for x in (180, 330, 650, 838):
        d.ellipse([x - 70, 912, x + 70, 944], (140, 210, 255), 140)
    return d.downsample_png()


def main():
    os.umask(0o022)
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        out_dir = "."
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(render())
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
