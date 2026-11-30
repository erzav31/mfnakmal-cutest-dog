# main.py — Cutest Dog Picture Showdown (u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d)
#
# Draws one original flat-illustration portrait of a dachshund puppy in an
# oversized mustard knitted sweater, one ear folded over its forehead, with
# a small red yarn ball at its paw. Pure Python stdlib: the rasterizer and
# the PNG encoder (zlib + struct) are written here, no third-party code,
# no network, no randomness. Rendered at 2x and box-downsampled for smooth
# edges. Fully deterministic: every run writes identical bytes.
#
# Title: "Seven Rows of Wool and One Floppy Ear" — the sweater really has
# 7 rows of knit stitches, and exactly one ear is folded.
import hashlib
import math
import os
import struct
import sys
import zlib

OUT = "/output/entry.png"
W, H = 1024, 1024
SS = 2  # supersample factor
CW, CH = W * SS, H * SS


def hx(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


CREAM_TOP = hx("FDF0D5")
CREAM_BOT = hx("F6D9A8")
GLOW = hx("FFF8DC")
BOKEH = hx("FFEFC0")
RUG = hx("E07856")
RUG_IN = hx("E88D6A")
RUG_DARK = hx("C85F45")
SHADOW = hx("B0502F")
SWEATER = hx("E9A13B")
KNIT = hx("C9832A")
KNIT_LT = hx("F2B95C")
STRIPE_CREAM = hx("FAEED2")
STRIPE_RED = hx("C64832")
FUR = hx("C98A4B")
FUR_DK = hx("A96F35")
MUZZLE = hx("E0AA6B")
EAR = hx("7A4A26")
EAR_DK = hx("5F3719")
INNER_EAR = hx("E8A48C")
NOSE = hx("2B1A12")
TONGUE = hx("F08282")
BLUSH = hx("F2A594")
YARN = hx("C64832")
YARN_DK = hx("9E3524")
PAW = hx("C98A4B")
WHITE = (255, 255, 255)
SPARK = hx("FFE9A8")


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def span(self, y, x0, x1, rgb):
        """Opaque horizontal span fill (clipped)."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w, int(x1))
        if x1 <= x0:
            return
        r, g, b = rgb
        row = y * self.w * 3
        self.px[row + x0 * 3: row + x1 * 3] = bytes((r, g, b)) * (x1 - x0)

    def ellipse(self, cx, cy, rx, ry, rgb):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0 = max(0, int(cy - ry))
        y1 = min(self.h, int(cy + ry) + 1)
        for y in range(y0, y1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(y, cx - dx, cx + dx, rgb)

    def ellipse_band(self, cx, cy, rx, ry, y_top, y_bot, rgb):
        """Fill only rows y_top..y_bot of an ellipse (logical coords)."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0 = max(0, int(y_top * SS))
        y1 = min(self.h, int(y_bot * SS) + 1)
        for y in range(y0, y1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(y, cx - dx, cx + dx, rgb)

    def circle(self, cx, cy, r, rgb):
        self.ellipse(cx, cy, r, r, rgb)

    def poly(self, pts, rgb):
        """Scanline polygon fill. pts in logical coords."""
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0 = max(0, int(min(ys)))
        y1 = min(self.h, int(max(ys)) + 1)
        n = len(pts)
        for y in range(y0, y1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], rgb)

    def rot_ellipse(self, cx, cy, rx, ry, deg, rgb):
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        pts = []
        for i in range(40):
            a = 2 * math.pi * i / 40
            x = rx * math.cos(a)
            y = ry * math.sin(a)
            pts.append((cx + x * c - y * s, cy + x * s + y * c))
        self.poly(pts, rgb)

    def tube(self, pts, r0, r1, rgb):
        """Tapered tube along a polyline of points (logical coords)."""
        n = len(pts)
        for i in range(n - 1):
            t = i / max(1, n - 2)
            r = r0 + (r1 - r0) * t
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / 6))
            for k in range(steps + 1):
                tt = k / steps
                self.circle(x0 + (x1 - x0) * tt, y0 + (y1 - y0) * tt, r, rgb)

    def thick_line(self, x0, y0, x1, y1, w, rgb):
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L * w / 2, dx / L * w / 2
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], rgb)
        self.circle(x0, y0, w / 2, rgb)
        self.circle(x1, y1, w / 2, rgb)

    def arc(self, cx, cy, r, a0, a1, w, rgb):
        n = max(4, int(abs(a1 - a0) * r / 8))
        prev = None
        for i in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * i / n)
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev is not None:
                self.thick_line(prev[0], prev[1], p[0], p[1], w, rgb)
            prev = p

    def star4(self, cx, cy, r, rgb):
        self.poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
                   (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
                   (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
                   (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], rgb)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def build():
    cv = Canvas(CW, CH)
    # Background: warm vertical gradient, one row at a time.
    for y in range(CH):
        t = y / CH
        cv.span(y, 0, CW, lerp(CREAM_TOP, CREAM_BOT, t))
    # Sun glow, top-left, layered pale ellipses.
    cv.ellipse(300, 170, 300, 240, GLOW)
    cv.ellipse(300, 170, 210, 165, (255, 250, 228))
    # Soft bokeh dots.
    for (x, y, r) in [(140, 300, 26), (880, 210, 34), (920, 420, 20),
                      (110, 560, 18), (830, 120, 16), (210, 130, 14)]:
        cv.circle(x, y, r, BOKEH)
    # Sparkles.
    cv.star4(255, 250, 16, SPARK)
    cv.star4(770, 300, 12, SPARK)
    cv.star4(700, 150, 9, SPARK)

    # Rug.
    cv.ellipse(512, 890, 430, 135, RUG)
    cv.ellipse(512, 890, 380, 112, RUG_IN)
    cv.ellipse(512, 890, 330, 92, RUG)
    # Rug stitch dashes around the ring.
    for i in range(28):
        a = 2 * math.pi * i / 28
        cv.circle(512 + 405 * math.cos(a), 890 + 123 * math.sin(a), 5, STRIPE_CREAM)
    # Soft shadow under the puppy.
    cv.ellipse(512, 872, 265, 52, SHADOW)

    # ---- Body / oversized sweater ----
    cv.ellipse(512, 745, 248, 195, SWEATER)
    # Cream + red stripes across the sweater.
    cv.ellipse_band(512, 745, 248, 195, 700, 726, STRIPE_CREAM)
    cv.ellipse_band(512, 745, 248, 195, 726, 736, STRIPE_RED)
    cv.ellipse_band(512, 745, 248, 195, 800, 824, STRIPE_CREAM)
    cv.ellipse_band(512, 745, 248, 195, 824, 833, STRIPE_RED)
    # Ribbed hem at the bottom of the sweater.
    cv.ellipse_band(512, 745, 248, 195, 895, 940, KNIT)
    for x in range(300, 725, 22):
        cv.thick_line(x, 900, x, 936, 5, KNIT_LT)
    # 7 rows of knit "V" stitches on the sweater front.
    stitch_rows = [648, 676, 770, 798, 848, 876, 660]
    # rows chosen to sit on the mustard (not on stripes): recompute below.
    stitch_rows = [640, 664, 688, 748, 772, 844, 868]
    for y in stitch_rows:
        for x in range(320, 706, 34):
            # keep stitches inside the body ellipse
            if ((x - 512) / 248) ** 2 + ((y - 745) / 195) ** 2 > 0.92:
                continue
            cv.thick_line(x - 9, y - 7, x, y + 6, 5, KNIT)
            cv.thick_line(x, y + 6, x + 9, y - 7, 5, KNIT)
    # Sleeve cuffs peeking at the sides, with knit stitches and a cream cuff.
    cv.ellipse(292, 800, 52, 66, SWEATER)
    cv.ellipse(732, 800, 52, 66, SWEATER)
    for (sx, sy) in [(292, 780), (292, 806), (732, 780), (732, 806)]:
        cv.thick_line(sx - 9, sy - 7, sx, sy + 6, 5, KNIT)
        cv.thick_line(sx, sy + 6, sx + 9, sy - 7, 5, KNIT)
    cv.ellipse_band(292, 800, 52, 66, 830, 848, STRIPE_CREAM)
    cv.ellipse_band(732, 800, 52, 66, 830, 848, STRIPE_CREAM)

    # Front paws in tan, poking out under the hem.
    cv.ellipse(425, 905, 58, 42, PAW)
    cv.ellipse(600, 905, 58, 42, PAW)
    for x in (408, 425, 442):
        cv.thick_line(x, 895, x, 922, 4, FUR_DK)
    for x in (583, 600, 617):
        cv.thick_line(x, 895, x, 922, 4, FUR_DK)

    # ---- Collar (ribbed, cream) at the neck ----
    cv.ellipse(512, 588, 125, 38, STRIPE_CREAM)

    # ---- Head ----
    cv.ellipse(512, 400, 198, 178, FUR)
    # Forehead highlight.
    cv.ellipse(470, 320, 90, 55, (214, 154, 92))
    # Long left ear: floppy, hanging down beside the cheek.
    cv.tube([(375, 295), (325, 370), (315, 460), (330, 545)],
            50, 36, EAR)
    cv.tube([(375, 295), (325, 370), (315, 460), (330, 545)],
            40, 28, EAR_DK)
    # Right ear: FOLDED over the forehead (the one floppy ear).
    cv.rot_ellipse(640, 315, 105, 58, -28, EAR)
    cv.rot_ellipse(640, 315, 105, 58, -28, EAR)
    cv.rot_ellipse(628, 330, 78, 38, -28, INNER_EAR)
    # Fold crease line across the folded ear.
    cv.thick_line(585, 300, 690, 345, 5, EAR_DK)

    # ---- Face ----
    # Muzzle.
    cv.ellipse(512, 478, 118, 88, MUZZLE)
    cv.ellipse(512, 500, 92, 58, (228, 178, 116))
    # Blush cheeks.
    cv.ellipse(392, 468, 30, 19, BLUSH)
    cv.ellipse(632, 468, 30, 19, BLUSH)
    # Big glossy eyes.
    for ex in (435, 590):
        cv.circle(ex, 388, 37, NOSE)
        cv.circle(ex - 11, 376, 12, WHITE)
        cv.circle(ex + 10, 400, 5, WHITE)
        # catchlight arc under the eye
        cv.arc(ex, 392, 30, 20, 160, 4, (120, 80, 50))
    # Eyebrows: two light arcs.
    cv.arc(435, 372, 46, 200, 340, 7, (228, 178, 116))
    cv.arc(590, 372, 46, 200, 340, 7, (228, 178, 116))
    # Nose.
    cv.poly([(466, 470), (558, 470), (548, 512), (512, 528), (476, 512)], NOSE)
    cv.ellipse(492, 484, 12, 7, (120, 90, 80))
    # Philtrum + smile.
    cv.thick_line(512, 528, 512, 548, 5, NOSE)
    cv.arc(488, 540, 26, 15, 165, 5, NOSE)
    cv.arc(536, 540, 26, 15, 165, 5, NOSE)
    # Little pink tongue peeking out.
    cv.ellipse(512, 566, 30, 26, TONGUE)
    cv.thick_line(512, 548, 512, 580, 4, (198, 72, 72))

    # ---- Yarn ball at the right paw ----
    cv.circle(792, 852, 48, YARN)
    cv.arc(792, 852, 48, 200, 340, 5, YARN_DK)
    cv.arc(792, 852, 34, 30, 170, 5, YARN_DK)
    cv.arc(792, 852, 20, 210, 350, 5, YARN_DK)

    return cv


def downsample(cv):
    """Box-average 2x2 blocks from the 2x canvas to 1024x1024 RGB bytes."""
    out = bytearray(W * H * 3)
    src = cv.px
    sw = CW * 3
    for oy in range(H):
        sy = oy * 2
        r0 = sy * sw
        r1 = r0 + sw
        do = oy * W * 3
        for ox in range(W):
            sx = ox * 6
            o = do + ox * 3
            out[o] = (src[r0 + sx] + src[r0 + sx + 3] +
                      src[r1 + sx] + src[r1 + sx + 3] + 2) // 4
            out[o + 1] = (src[r0 + sx + 1] + src[r0 + sx + 4] +
                          src[r1 + sx + 1] + src[r1 + sx + 4] + 2) // 4
            out[o + 2] = (src[r0 + sx + 2] + src[r0 + sx + 5] +
                          src[r1 + sx + 2] + src[r1 + sx + 5] + 2) // 4
    return bytes(out)


def png_bytes(rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    cv = build()
    data = png_bytes(downsample(cv))
    os.makedirs("/output", exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(data)
    print(f"wrote {OUT}: {len(data)} bytes, "
          f"sha256={hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
