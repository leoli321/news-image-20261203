#!/usr/bin/env python3
"""World news in one image: Thursday 3 December 2026.

Pure standard library. Draws a 1024x1024 newspaper front page with six
verified stories of 3 December 2026, using glyphs from fonts.bin (a
hand-extracted TrueType pack, see extract_fonts.py) and a self-written
PNG encoder. Writes entry.png to MAKEFUN_OUTPUT_DIR or /output.
"""
import os
import struct
import sys
import zlib

W, H = 1024, 1024
PAPER = (246, 241, 231)
INK = (27, 27, 27)
CARD = (255, 253, 246)
RED = (179, 32, 44)
GREY = (110, 105, 95)

STORIES = [
    {
        "num": "01", "color": (179, 32, 44), "tint": (247, 222, 222),
        "icon": "court",
        "head": "SENATE PASSES EPSTEIN FILES BILL",
        "deck": "States and victims can now sue for the records. "
                "The bill heads to President Trump.",
        "src": "AP",
    },
    {
        "num": "02", "color": (31, 58, 95), "tint": (219, 229, 241),
        "icon": "flags",
        "head": "XI AND KIM PLEDGE DEEPER TIES",
        "deck": "China and North Korea agree to expand cooperation "
                "as Kim makes a historic state visit to Beijing.",
        "src": "AFP",
    },
    {
        "num": "03", "color": (15, 118, 110), "tint": (213, 236, 233),
        "icon": "chart",
        "head": "JAPAN SERVICES COOL TO 6-MONTH LOW",
        "deck": "Services PMI eases to 50.9 in November as business "
                "confidence falls to its weakest since the pandemic.",
        "src": "REUTERS",
    },
    {
        "num": "04", "color": (45, 106, 46), "tint": (222, 238, 222),
        "icon": "bridge",
        "head": "LA OPENS GIANT WILDLIFE CROSSING",
        "deck": "A $114m bridge over the 101 Freeway reconnects "
                "mountain lion habitat cut off by traffic.",
        "src": "AFP",
    },
    {
        "num": "05", "color": (194, 65, 12), "tint": (248, 226, 214),
        "icon": "hospital",
        "head": "HAITI'S MAIN HOSPITAL REOPENS",
        "deck": "Port-au-Prince's General Hospital sees patients "
                "again after two years shuttered by gang violence.",
        "src": "REUTERS",
    },
    {
        "num": "06", "color": (91, 33, 182), "tint": (231, 222, 247),
        "icon": "scales",
        "head": "THAKSIN ACQUITTAL UPHELD",
        "deck": "A Thai appeal court clears the ex-PM in a royal "
                "insult case over remarks he made in 2015.",
        "src": "AP",
    },
]


# ---------------- fonts ----------------

class Fonts:
    def __init__(self, path):
        data = open(path, "rb").read()
        if data[:4] != b"FNT1":
            raise ValueError("bad fonts.bin")
        (n,) = struct.unpack_from(">H", data, 4)
        p = 6
        self.g = {}
        for _ in range(n):
            cp, wt, sz, adv, bx, by, w, h, dl = struct.unpack_from(
                ">IBHhhhHHI", data, p)
            p += 21
            self.g[(wt, sz, cp)] = (adv, bx, by, w, h, data[p:p + dl])
            p += dl

    def glyph(self, weight, size, ch):
        g = self.g.get((weight, size, ord(ch)))
        if g is None:
            g = self.g.get((weight, size, ord("?")))
        return g

    def width(self, text, weight, size):
        total = 0
        for ch in text:
            g = self.glyph(weight, size, ch)
            total += g[0]
        return total


# ---------------- canvas ----------------

class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)
        self.fill_rect(0, 0, w, h, bg)

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def fill_rect(self, x, y, w, h, c):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            row = bytes(c) * (x1 - x0)
            self.px[i:i + (x1 - x0) * 3] = row

    def rect(self, x, y, w, h, c, t=1):
        self.fill_rect(x, y, w, t, c)
        self.fill_rect(x, y + h - t, w, t, c)
        self.fill_rect(x, y, t, h, c)
        self.fill_rect(x + w - t, y, t, h, c)

    def line(self, x0, y0, x1, y1, c, t=1):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            for a in range(t):
                for b in range(t):
                    self.set(x0 + a, y0 + b, c)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, c):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                    self.set(xx, yy, c)

    def poly(self, pts, c):
        """Filled polygon, even-odd scanline fill."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                if (ay <= y < by) or (by <= y < ay):
                    t = (y - ay) / (by - ay)
                    xs.append(ax + t * (bx - ax))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                a = max(0, int(xs[k] + 0.5))
                b = min(self.w, int(xs[k + 1] + 0.5))
                for x in range(a, b):
                    self.set(x, y, c)

    def triangle(self, x0, y0, x1, y1, x2, y2, c):
        self.poly([(x0, y0), (x1, y1), (x2, y2)], c)

    # ---- text ----
    def text(self, fonts, x, baseline, s, weight, size, c, track=0):
        pen = x
        for ch in s:
            adv, bx, by, w, h, data = fonts.glyph(weight, size, ch)
            rb = (w + 7) // 8
            for py in range(h):
                for px in range(w):
                    if (data[py * rb + px // 8] >> (7 - px % 8)) & 1:
                        self.set(pen + bx + px, baseline - by + py, c)
            pen += adv + track
        return pen

    def text_w(self, fonts, s, weight, size, track=0):
        return fonts.width(s, weight, size) + track * max(0, len(s) - 1)

    def text_c(self, fonts, cx, baseline, s, weight, size, c, track=0):
        w = self.text_w(fonts, s, weight, size, track)
        return self.text(fonts, cx - w // 2, baseline, s, weight, size, c,
                         track)

    def text_r(self, fonts, x, baseline, s, weight, size, c):
        w = fonts.width(s, weight, size)
        return self.text(fonts, x - w, baseline, s, weight, size, c)


def wrap(fonts, text, weight, size, maxw):
    """Greedy word wrap; returns lines, each fitting maxw."""
    lines = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for word in words:
            trial = word if not cur else cur + " " + word
            if fonts.width(trial, weight, size) <= maxw:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines


# ---------------- pictograms (84x84 box) ----------------

def icon_court(cv, x, y, c):
    cv.triangle(x + 8, y + 26, x + 76, y + 26, x + 42, y + 6, c)
    for cx in (16, 34, 52, 70):
        cv.fill_rect(x + cx - 4, y + 30, 8, 34, c)
    cv.fill_rect(x + 8, y + 64, 68, 6, c)
    cv.fill_rect(x + 4, y + 70, 76, 5, c)


def icon_flags(cv, x, y, c):
    # two small flags, kept inside the 84px box: poles at +14 and +48
    cv.fill_rect(x + 14, y + 10, 4, 58, c)
    cv.fill_rect(x + 48, y + 10, 4, 58, c)
    cv.fill_rect(x + 18, y + 12, 24, 18, (179, 32, 44))
    cv.fill_rect(x + 52, y + 12, 24, 18, (31, 58, 95))
    cv.circle(x + 26, y + 21, 3, (255, 255, 255))
    cv.circle(x + 60, y + 21, 3, (255, 255, 255))
    cv.fill_rect(x + 8, y + 68, 68, 5, c)


def icon_chart(cv, x, y, c):
    cv.fill_rect(x + 12, y + 20, 14, 48, c)
    cv.fill_rect(x + 34, y + 34, 14, 34, c)
    cv.fill_rect(x + 56, y + 48, 14, 20, c)
    cv.line(x + 8, y + 12, x + 74, y + 44, (179, 32, 44), 3)
    cv.triangle(x + 74, y + 44, x + 62, y + 40, x + 66, y + 52, (179, 32, 44))


def icon_bridge(cv, x, y, c):
    cv.fill_rect(x + 6, y + 58, 72, 10, (90, 90, 90))
    pts = []
    for i in range(25):
        t = i / 24.0
        px = x + 8 + int(t * 68)
        py = y + 56 - int(26 * (1 - (2 * t - 1) ** 2))
        pts.append((px, py))
    for i in range(len(pts) - 1):
        cv.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], c, 4)
    cv.triangle(x + 12, y + 22, x + 20, y + 22, x + 16, y + 8, c)
    cv.triangle(x + 64, y + 22, x + 72, y + 22, x + 68, y + 8, c)
    cv.circle(x + 42, y + 48, 4, (179, 32, 44))


def icon_hospital(cv, x, y, c):
    cv.fill_rect(x + 14, y + 18, 56, 50, (255, 255, 255))
    cv.rect(x + 14, y + 18, 56, 50, c, 2)
    cv.fill_rect(x + 36, y + 26, 12, 34, (179, 32, 44))
    cv.fill_rect(x + 25, y + 37, 34, 12, (179, 32, 44))
    cv.fill_rect(x + 20, y + 68, 44, 4, c)


def icon_scales(cv, x, y, c):
    cv.fill_rect(x + 40, y + 8, 4, 56, c)
    cv.fill_rect(x + 12, y + 12, 60, 4, c)
    cv.fill_rect(x + 30, y + 64, 24, 5, c)
    cv.triangle(x + 8, y + 16, x + 24, y + 16, x + 16, y + 40, c)
    cv.triangle(x + 60, y + 16, x + 76, y + 16, x + 68, y + 40, c)
    cv.circle(x + 42, y + 8, 5, c)


ICONS = {
    "court": icon_court, "flags": icon_flags, "chart": icon_chart,
    "bridge": icon_bridge, "hospital": icon_hospital, "scales": icon_scales,
}


# ---------------- page ----------------

def draw_page(fonts):
    cv = Canvas(W, H, PAPER)
    # masthead
    cv.fill_rect(28, 22, 968, 4, RED)
    cv.text_c(fonts, 512, 96, "WORLD NEWS", 1, 64, INK)
    cv.fill_rect(28, 108, 968, 2, INK)
    cv.text_c(fonts, 512, 140, "THURSDAY 3 DECEMBER 2026", 0, 20, INK, track=4)
    cv.fill_rect(28, 152, 968, 4, RED)
    cv.text_c(fonts, 512, 176, "SIX STORIES THAT DEFINED THE DAY", 1, 13,
              GREY, track=2)
    # grid of cards
    gx, gy = 28, 190
    cw, ch, gap = 476, 228, 16
    for i, st in enumerate(STORIES):
        cx = gx + (i % 2) * (cw + gap)
        cy = gy + (i // 2) * (ch + gap)
        color = st["color"]
        cv.fill_rect(cx, cy, cw, ch, CARD)
        cv.rect(cx, cy, cw, ch, INK, 2)
        cv.fill_rect(cx, cy, cw, 8, color)
        # story number, accent colour, top right clear of the headline
        cv.text_r(fonts, cx + cw - 12, cy + 26, st["num"], 1, 13, color)
        # pictogram box
        px, py = cx + 14, cy + 22
        cv.fill_rect(px, py, 84, 84, st["tint"])
        cv.rect(px, py, 84, 84, color, 2)
        ICONS[st["icon"]](cv, px, py, color)
        # headline, 2 lines max
        hw = cw - 112 - 14
        lines = wrap(fonts, st["head"], 1, 26, hw)
        if len(lines) > 2:
            raise SystemExit("headline too long: %r -> %r" % (st["head"], lines))
        for j, ln in enumerate(lines):
            cv.text(fonts, cx + 112, cy + 50 + j * 30, ln, 1, 26, INK)
        # deck, 3 lines max
        dw = cw - 28
        dlines = wrap(fonts, st["deck"], 0, 16, dw)
        if len(dlines) > 3:
            raise SystemExit("deck too long: %r -> %r" % (st["deck"], dlines))
        for j, ln in enumerate(dlines):
            cv.text(fonts, cx + 14, cy + 140 + j * 21, ln, 0, 16, INK)
        # source tag
        cv.text_r(fonts, cx + cw - 14, cy + ch - 12, "SOURCE: " + st["src"],
                  1, 13, color)
    # footer
    fy = 912
    cv.fill_rect(28, fy, 968, 2, INK)
    cv.text(fonts, 28, fy + 26, "Sources: AP · AFP · Reuters", 0, 13, GREY)
    cv.text_r(fonts, 996, fy + 26, "Compiled 3 December 2026", 0, 13, GREY)
    cv.text_c(fonts, 512, fy + 52, "THE DAY IN SIX STORIES", 1, 13, GREY,
              track=2)
    return cv


# ---------------- PNG encoder ----------------

def png_bytes(cv):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)
        raw += cv.px[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    fonts = Fonts(os.path.join(here, "fonts.bin"))
    cv = draw_page(fonts)
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outdir, exist_ok=True)
    data = png_bytes(cv)
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print("wrote %s: %d bytes, %dx%d" % (path, len(data), cv.w, cv.h))


if __name__ == "__main__":
    main()
