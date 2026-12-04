#!/usr/bin/env python3
"""World news in one image: Thursday 3 December 2026.

Pure standard library. Draws a 1024x1024 newspaper front page with six
verified stories of 3 December 2026, using glyphs from fonts.bin (a
hand-extracted TrueType pack, see extract_fonts.py) and a self-written
PNG encoder. Writes entry.png to MAKEFUN_OUTPUT_DIR or /output.
"""
import os, struct, sys, zlib

W, H = 1024, 1024
PAPER = (246, 241, 231)
INK   = (27, 27, 27)
CARD  = (255, 253, 246)
RED   = (179, 32, 44)
GREY  = (110, 105, 95)
BLUE  = (31, 58, 95)
TEAL  = (15, 118, 110)
GREEN = (45, 106, 46)
ORANGE= (194, 65, 12)

STORIES = [
    {"num":"01","color":RED,   "tint":(247,222,222),"icon":"court",
     "head":"SENATE PASSES EPSTEIN FILES BILL",
     "deck":"States and victims can now sue for the records. The bill heads to President Trump.",
     "src":"AP"},
    {"num":"02","color":BLUE,  "tint":(219,229,241),"icon":"flags",
     "head":"XI AND KIM PLEDGE DEEPER TIES",
     "deck":"China and North Korea agree to expand cooperation as Kim makes a historic state visit to Beijing.",
     "src":"AFP"},
    {"num":"03","color":TEAL,  "tint":(213,236,233),"icon":"chart",
     "head":"JAPAN SERVICES COOL TO 6-MONTH LOW",
     "deck":"Services PMI eases to 50.9 in November as business confidence falls to its weakest since the pandemic.",
     "src":"REUTERS"},
    {"num":"04","color":GREEN, "tint":(222,238,222),"icon":"bridge",
     "head":"LA OPENS GIANT WILDLIFE CROSSING",
     "deck":"A $114m bridge over the 101 Freeway reconnects mountain lion habitat cut off by traffic.",
     "src":"AFP"},
    {"num":"05","color":ORANGE,"tint":(248,226,214),"icon":"hospital",
     "head":"HAITI'S MAIN HOSPITAL REOPENS",
     "deck":"Port-au-Prince's General Hospital reopens after two years of gang siege that forced it to close.",
     "src":"REUTERS"},
    {"num":"06","color":(88,28,91),"tint":(230,222,232),"icon":"scale",
     "head":"THAKSIN ACQUITTAL UPHELD",
     "deck":"Thailand's appeals court upholds the acquittal of former PM Thaksin in the lèse-majesté case.",
     "src":"AP / REUTERS"},
]

# ---- fonts.bin reader (MFNT0002) ----
def load_fonts(path):
    raw = open(path, 'rb').read()
    magic, nf = struct.unpack_from('>8sH', raw, 0)
    if magic != b'MFNT0002':
        raise SystemExit('bad fonts.bin magic')
    fonts = []
    off = 10  # after magic(8) + num_fonts(2)
    for _ in range(nf):
        upm, ne = struct.unpack_from('>HH', raw, off); off += 4
        entries = {}
        for _ in range(ne):
            code, adv, xmin, ymin, xmax, ymax, nc = struct.unpack_from('>HHhhhhH', raw, off); off += 14
            conts = []
            for _ in range(nc):
                np_ = struct.unpack_from('>H', raw, off)[0]; off += 2
                pts = []
                for _ in range(np_):
                    px, py = struct.unpack_from('>hh', raw, off); off += 4
                    pts.append((px, py))
                conts.append(pts)
            entries[code] = {'adv':adv,'bbox':(xmin,ymin,xmax,ymax),'conts':conts} if nc else None
        fonts.append({'upm':upm,'chars':entries})
    return fonts

# ---- scanline polygon fill ----
def _scanline(contours, x0, y0, w, h, scale, ox, oy):
    """Fill polygons (list of lists of (x,y) font-unit points) into a
    w x h pixel grid starting at (x0,y0) in the image.  scale maps
    font units -> pixels.  (ox,oy) is the pixel origin of the glyph
    cell (top-left of the advance box).  Returns list of row spans."""
    # Build edge list: for each contour, for each segment, if it crosses
    # the scanline, record (x, y1, y2) for the span.
    # Use even-odd rule per scanline.
    spans = []
    for row in range(h):
        sy = (y0 + row) * scale
        xs = []
        for contour in contours:
            n = len(contour)
            for i in range(n):
                ax, ay = contour[i]
                bx, by = contour[(i+1) % n]
                # Convert to pixel coords
                axp = (ax - ox) * scale
                ayp = -(ay - oy) * scale  # flip y
                bxp = (bx - ox) * scale
                byp = -(by - oy) * scale
                # Scanline crossing test
                if (ayp <= row and byp > row) or (byp <= row and ayp > row):
                    t = (row - ayp) / (byp - ayp)
                    xc = axp + t * (bxp - axp)
                    xs.append(xc)
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            x1 = max(x0, int(xs[i]))
            x2 = min(x0 + w - 1, int(xs[i+1]))
            if x1 <= x2:
                spans.append((row, x1 - x0, x2 - x0))
    return spans

def draw_text(img, x, y, text, font_idx, size, color, scale, bold):
    chars = fonts[font_idx]['chars']
    upm = fonts[font_idx]['upm']
    sx = scale
    pen = []
    for ch in text:
        code = ord(ch)
        e = chars.get(code)
        if e is None:
            pen.append((code, 0, 0, [], 0))
            continue
        adv = e['adv']
        xmin, ymin, xmax, ymax = e['bbox']
        gw = int((xmax - xmin) * sx)
        gh = int((ymax - ymin) * sx)
        # Convert contour points to local pixel coords (origin at bbox top-left)
        px_contours = []
        for c in e['conts']:
            pc = []
            for pxu, pyu in c:
                lx = int((pxu - xmin) * sx + 0.5)
                ly = int((ymax - pyu) * sx + 0.5)  # flip y: top of glyph = 0
                pc.append((lx, ly))
            px_contours.append(pc)
        pen.append((code, gw, gh, px_contours, int(adv * sx)))
    for code, gw, gh, pconts, adv_px in pen:
        if not pconts or gw <= 0 or gh <= 0:
            continue
        # Rasterize into a small buffer
        buf = [[0]*gw for _ in range(gh)]
        for contour in pconts:
            n = len(contour)
            for row in range(gh):
                sy = row
                xs = []
                for i in range(n):
                    ax, ay = contour[i]
                    bx, by = contour[(i+1) % n]
                    if (ay <= sy and by > sy) or (by <= sy and ay > sy):
                        t = (sy - ay) / (by - ay)
                        xc = ax + t * (bx - ax)
                        xs.append(xc)
                xs.sort()
                for i in range(0, len(xs)-1, 2):
                    x1 = max(0, int(xs[i]))
                    x2 = min(gw-1, int(xs[i+1]))
                    for cx in range(x1, x2+1):
                        buf[row][cx] = 1
        # Blit to image
        for ry in range(gh):
            py = int(y) + ry
            if py < 0 or py >= H: continue
            for rx in range(gw):
                px = int(x) + rx
                if px < 0 or px >= W: continue
                if buf[ry][rx]:
                    img[py][px] = color
        x += adv_px

fonts = []  # set by main()

def main():
    global fonts
    # Load fonts
    fpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts.bin')
    if not os.path.exists(fpath):
        fpath = '/bot/fonts.bin'
    fonts = load_fonts(fpath)
    REG, BLD = 0, 1

    # Create image
    img = [[(PAPER[0],PAPER[1],PAPER[2]) for _ in range(W)] for _ in range(H)]

    def fill_rect(x0, y0, x1, y1, color):
        for y in range(max(0,y0), min(H,y1+1)):
            for x in range(max(0,x0), min(W,x1+1)):
                img[y][x] = color

    def stroke_rect(x0, y0, x1, y1, color, thick=1):
        fill_rect(x0, y0, x1, y0+thick-1, color)
        fill_rect(x0, y1-thick+1, x1, y1, color)
        fill_rect(x0, y0, x0+thick-1, y1, color)
        fill_rect(x1-thick+1, y0, x1, y1, color)

    # --- Header ---
    fill_rect(0, 0, W-1, 72, INK)
    # Masthead
    draw_text(img, 40, 10, 'THE WORLD BRIEF', BLD, 40, (255,255,255), 40/2048.0, True)
    draw_text(img, 40, 52, 'THURSDAY 3 DECEMBER 2026', REG, 14, (180,180,180), 14/2048.0, False)
    # Right side date box
    fill_rect(W-200, 8, W-16, 64, (40,40,40))
    draw_text(img, W-188, 14, 'WORLD', BLD, 22, (255,255,255), 22/2048.0, True)
    draw_text(img, W-188, 40, 'NEWS', BLD, 22, (255,255,255), 22/2048.0, True)

    # --- Cards: 2 columns x 3 rows ---
    M = 24  # margin
    GAP = 16
    CW = (W - 2*M - GAP) // 2
    CH = (H - 80 - 40 - 2*GAP) // 3  # top header 80, bottom 40
    TOP = 80

    for i, s in enumerate(STORIES):
        col = i % 2
        row = i // 2
        cx = M + col * (CW + GAP)
        cy = TOP + row * (CH + GAP)

        # Card background
        fill_rect(cx, cy, cx+CW-1, cy+CH-1, CARD)
        stroke_rect(cx, cy, cx+CW-1, cy+CH-1, (200,195,185), 1)

        # Accent bar
        fill_rect(cx, cy, cx+3, cy+CH-1, s['color'])

        # Number badge (top right)
        draw_text(img, cx+CW-48, cy+8, s['num'], BLD, 18, s['color'], 18/2048.0, True)

        # Icon (simple geometric shape in a tinted box)
        ix = cx + 16
        iy = cy + 12
        isz = 44
        fill_rect(ix, iy, ix+isz-1, iy+isz-1, s['tint'])
        stroke_rect(ix, iy, ix+isz-1, iy+isz-1, s['color'], 1)
        # Draw icon shape
        if s['icon'] == 'court':
            # Scales
            cx2 = ix + isz//2
            cy2 = iy + isz//2
            fill_rect(cx2-1, cy2-14, cx2+1, cy2+10, s['color'])  # pole
            fill_rect(cx2-12, cy2-4, cx2+12, cy2-2, s['color'])  # crossbar
            fill_rect(cx2-14, cy2-2, cx2-8, cy2+6, s['color'])  # left pan
            fill_rect(cx2+8, cy2-2, cx2+14, cy2+6, s['color'])  # right pan
        elif s['icon'] == 'flags':
            # Two flags
            fill_rect(ix+10, iy+8, ix+12, iy+36, s['color'])
            fill_rect(ix+12, iy+8, ix+26, iy+18, s['color'])
            fill_rect(ix+28, iy+12, ix+30, iy+36, s['color'])
            fill_rect(ix+30, iy+12, ix+40, iy+22, (120,120,120))
        elif s['icon'] == 'chart':
            # Bar chart
            for j, bh in enumerate([12, 24, 18, 32]):
                bx = ix + 6 + j*10
                by = iy + isz - 4 - bh
                fill_rect(bx, by, bx+7, iy+isz-4, s['color'])
            fill_rect(ix+4, iy+isz-4, ix+isz-4, iy+isz-3, s['color'])
        elif s['icon'] == 'bridge':
            # Arch bridge
            fill_rect(ix+4, iy+30, ix+4, iy+40, s['color'])
            fill_rect(ix+38, iy+30, ix+38, iy+40, s['color'])
            fill_rect(ix+4, iy+28, ix+38, iy+32, s['color'])
            fill_rect(ix+14, iy+18, ix+28, iy+28, s['color'])
        elif s['icon'] == 'hospital':
            # Cross
            fill_rect(ix+16, iy+8, ix+26, iy+36, s['color'])
            fill_rect(ix+8, iy+16, ix+34, iy+26, s['color'])
        elif s['icon'] == 'scale':
            # Gavel
            fill_rect(ix+10, iy+28, ix+34, iy+34, s['color'])
            fill_rect(ix+14, iy+10, ix+20, iy+28, s['color'])

        # Headline (bold, 2 lines max)
        hx = cx + 72
        hy = cy + 14
        head_lines = []
        words = s['head'].split()
        cur = ''
        for w in words:
            if len(cur) + len(w) + 1 > 22:
                head_lines.append(cur)
                cur = w
            else:
                cur = (cur + ' ' + w).strip()
        if cur:
            head_lines.append(cur)
        if len(head_lines) > 2:
            raise SystemExit('headline exceeds 2 lines: %s' % s['head'])
        for ln in head_lines:
            draw_text(img, hx, hy, ln, BLD, 15, INK, 15/2048.0, True)
            hy += 18

        # Deck (regular, 2 lines max)
        dy = hy + 4
        deck_lines = []
        words = s['deck'].split()
        cur = ''
        for w in words:
            if len(cur) + len(w) + 1 > 42:
                deck_lines.append(cur)
                cur = w
            else:
                cur = (cur + ' ' + w).strip()
        if cur:
            deck_lines.append(cur)
        if len(deck_lines) > 2:
            # Merge last two
            if len(deck_lines) > 2:
                deck_lines = deck_lines[:-2] + [' '.join(deck_lines[-2:])]
            if len(deck_lines) > 3:
                raise SystemExit('deck exceeds 3 lines: %s' % s['deck'])
        for ln in deck_lines:
            draw_text(img, hx, dy, ln, REG, 12, GREY, 12/2048.0, False)
            dy += 14

        # Source
        sy2 = cy + CH - 20
        fill_rect(cx, sy2-2, cx+CW-1, cy+CH-1, s['tint'])
        draw_text(img, cx+12, sy2, s['src'], BLD, 10, s['color'], 10/2048.0, True)

    # --- Footer ---
    fy = H - 36
    fill_rect(0, fy, W-1, H-1, (40,38,34))
    foot = 'AP  ·  AFP  ·  REUTERS  ·  WORLD BRIEF  ·  3 DECEMBER 2026'
    draw_text(img, M, fy+8, foot, REG, 11, (180,175,165), 11/2048.0, False)

    # Write PNG
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'entry.png')

    # Build raw scanlines: each row: filter byte 0 + RGB pixels
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r, g, b = img[y][x]
            raw.extend((r, g, b))

    # PNG chunks
    def chunk(ctype, data):
        c = ctype + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)

    ihdr = struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)
    png = bytearray()
    png += b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', ihdr)
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    png += chunk(b'IEND', b'')

    with open(path, 'wb') as f:
        f.write(png)
    print('wrote %s (%d bytes)' % (path, len(png)))

if __name__ == '__main__':
    main()
