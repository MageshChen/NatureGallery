"""Generate a realistic-looking NatureGallery.ico with layered Pillow painting."""

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 1024
OUT = Path(__file__).resolve().parent / "NatureGallery.ico"
PNG = Path(__file__).resolve().parent / "icon_preview.png"
SIZES = [16, 24, 32, 48, 64, 128, 256]


def lerp(a, b, t):
    return int(a + (b - a) * t)


def make_background():
    """Deep forest-green radial gradient with subtle vignette."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    px = img.load()
    cx, cy = S * 0.42, S * 0.36
    max_r = S * 0.78
    for y in range(S):
        for x in range(S):
            dist = math.hypot(x - cx, y - cy) / max_r
            t = min(1.0, dist)
            r = lerp(34, 9, t)
            g = lerp(82, 30, t)
            b = lerp(50, 21, t)
            # circular alpha edge
            d = math.hypot(x - S / 2, y - S / 2)
            if d <= S / 2 - 12:
                a = 255
            elif d >= S / 2 - 2:
                a = 0
            else:
                a = int(255 * (S / 2 - 2 - d) / 10)
            px[x, y] = (r, g, b, a)
    return img


def leaf_point(t, width=1.0):
    """Parametric leaf outline from stem (t=0) to tip (t=1), in local coords."""
    # Curved central axis from bottom-left to top-right
    cx = 0.10 + 0.80 * t + 0.04 * math.sin(math.pi * t)
    cy = 0.88 - 0.76 * t - 0.03 * math.sin(math.pi * t)
    # Width profile: widest around t=0.42, tapers to both ends
    half_w = width * 0.30 * math.sin(math.pi * t) ** 0.85 * (1.0 - 0.22 * t)
    # Local perpendicular to axis direction
    dx = 0.80 + 0.04 * math.pi * math.cos(math.pi * t)
    dy = -0.76 - 0.03 * math.pi * math.cos(math.pi * t)
    norm = math.hypot(dx, dy)
    nx, ny = -dy / norm, dx / norm
    return (cx + nx * half_w, cy + ny * half_w), (cx - nx * half_w, cy - ny * half_w)


def leaf_polygon(steps=160, width=1.0):
    upper, lower = [], []
    for i in range(steps + 1):
        t = i / steps
        u, l = leaf_point(t, width)
        upper.append((u[0] * S, u[1] * S))
        lower.append((l[0] * S, l[1] * S))
    return upper + list(reversed(lower))


def make_leaf():
    """Layered leaf with gradient sheen, veins, shadow and dew drops."""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.polygon(leaf_polygon(), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(1.2))

    # Soft drop shadow behind the leaf
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.polygon([(x + 14, y + 20) for x, y in leaf_polygon()], fill=(0, 0, 0, 130))
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))

    # Leaf base gradient (sunlit upper edge -> deep shadowed lower edge)
    grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gp = grad.load()
    for y in range(S):
        for x in range(S):
            t = max(0.0, min(1.0, (x * 0.35 + (S - y) * 0.65) / S))
            r = lerp(22, 92, t)
            g = lerp(86, 188, t)
            b = lerp(44, 96, t)
            gp[x, y] = (r, g, b, 255)
    grad.putalpha(mask)

    # Subtle cross-lighting along the upper edge
    sheen = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sheen)
    upper = leaf_polygon()[:161]
    shd.line(upper, fill=(190, 240, 170, 90), width=18)
    sheen = sheen.filter(ImageFilter.GaussianBlur(14))
    sheen.putalpha(Image.composite(sheen.getchannel("A"), Image.new("L", (S, S), 0), mask))

    # Veins: main midrib + branching lateral veins
    veins = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    vd = ImageDraw.Draw(veins)
    midrib = []
    for i in range(121):
        t = i / 120
        u, l = leaf_point(t)
        midrib.append((((u[0] + l[0]) / 2) * S, ((u[1] + l[1]) / 2) * S))
    vd.line(midrib, fill=(188, 232, 150, 170), width=9, joint="curve")

    for k in range(1, 10):
        t = k / 11
        u, l = leaf_point(t)
        mx, my = ((u[0] + l[0]) / 2) * S, ((u[1] + l[1]) / 2) * S
        for edge, alpha in ((u, 130), (l, 95)):
            ex, ey = edge[0] * S, edge[1] * S
            # Curve veins slightly toward the tip
            control = (mx + (ex - mx) * 0.55 + 10, my + (ey - my) * 0.55 - 18)
            pts = []
            for s in range(21):
                f = s / 20
                qx = (1 - f) ** 2 * mx + 2 * (1 - f) * f * control[0] + f ** 2 * ex
                qy = (1 - f) ** 2 * my + 2 * (1 - f) * f * control[1] + f ** 2 * ey
                pts.append((qx, qy))
            vd.line(pts, fill=(165, 220, 135, alpha), width=4)
    veins.putalpha(Image.composite(veins.getchannel("A"), Image.new("L", (S, S), 0), mask))

    # Dew drops: soft highlight + dark rim
    dew = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dew)
    for x, y, r in [(560, 340, 22), (420, 520, 15), (640, 470, 11), (350, 660, 13)]:
        dd.ellipse((x - r - 2, y - r - 2, x + r + 2, y + r + 2), fill=(10, 45, 22, 90))
        dd.ellipse((x - r, y - r, x + r, y + r), fill=(215, 245, 220, 110))
        dd.ellipse((x - r * 0.55, y - r * 0.65, x - r * 0.05, y - r * 0.15),
                   fill=(255, 255, 255, 210))
    dew.putalpha(Image.composite(dew.getchannel("A"), Image.new("L", (S, S), 0), mask))

    layer = Image.alpha_composite(shadow, grad)
    layer = Image.alpha_composite(layer, sheen)
    layer = Image.alpha_composite(layer, veins)
    layer = Image.alpha_composite(layer, dew)
    return layer


def make_play_badge():
    """Subtle frosted play triangle in the center."""
    overlay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx, cy = S * 0.53, S * 0.50
    r = 128
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(8, 26, 16, 165),
              outline=(170, 235, 185, 150), width=5)
    tri = [(cx - 34, cy - 54), (cx - 34, cy + 54), (cx + 58, cy)]
    d.polygon(tri, fill=(244, 255, 246, 245))
    return overlay


def make_rim():
    rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(rim)
    d.ellipse((14, 14, S - 14, S - 14), outline=(74, 166, 102, 220), width=8)
    d.ellipse((26, 26, S - 26, S - 26), outline=(180, 235, 190, 50), width=3)
    return rim


def main():
    base = make_background()
    base = Image.alpha_composite(base, make_leaf())
    base = Image.alpha_composite(base, make_play_badge())
    base = Image.alpha_composite(base, make_rim())
    base.save(PNG)
    icons = [base.resize((size, size), Image.Resampling.LANCZOS) for size in SIZES]
    icons[0].save(OUT, format="ICO", sizes=[(s, s) for s in SIZES])
    print("Wrote", OUT, "and", PNG)


if __name__ == "__main__":
    main()
