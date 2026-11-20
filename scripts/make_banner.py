"""Compose README banner + framed screenshots from assets/readme/*.png (run make_marketing.py first)."""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
R = os.path.join(ROOT, "assets", "readme")
F = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
font = lambda name, size: ImageFont.truetype(os.path.join(F, name), size)


def rounded(im, r):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, *im.size), r, fill=255)
    out = im.convert("RGBA")
    out.putalpha(m)
    return out


def framed(src, width, pad=48, bg=((24, 25, 30), (14, 15, 18)), radius=14):
    shot = Image.open(src).convert("RGB")
    s = width / shot.width
    shot = rounded(shot.resize((width, int(shot.height * s)), Image.LANCZOS), radius)
    W, H = width + pad * 2, shot.height + pad * 2
    canvas = gradient(W, H, *bg)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((pad, pad + 14, pad + shot.width, pad + shot.height + 14), radius,
                                             fill=(0, 0, 0, 170))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(22)))
    border = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle((pad - 1, pad - 1, pad + shot.width, pad + shot.height), radius + 1,
                                             outline=(70, 74, 84, 255), width=1)
    canvas.alpha_composite(shot, (pad, pad))
    canvas.alpha_composite(border)
    return canvas


def gradient(w, h, a, b):
    g = Image.new("RGBA", (w, h))
    px = g.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)) + (255,)
        for x in range(w):
            px[x, y] = c
    return g


# ---------------- banner
W, H = 1600, 1040
ban = gradient(W, H, (30, 33, 42), (13, 14, 17))
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse((W // 2 - 520, 120, W // 2 + 520, 760), fill=(108, 140, 255, 60))
ban.alpha_composite(glow.filter(ImageFilter.GaussianBlur(140)))
icon = Image.open(os.path.join(ROOT, "assets", "icon.png")).convert("RGBA").resize((96, 96), Image.LANCZOS)
d = ImageDraw.Draw(ban)
title, tag = "Nox PDF", "The PDF editor you actually wanted. Fast, dark, and nothing you don't need."
ft, fs = font("segoeuib.ttf", 64), font("segoeui.ttf", 26)
tw = d.textlength(title, font=ft)
x = (W - (96 + 22 + tw)) // 2
ban.alpha_composite(icon, (int(x), 62))
d.text((x + 118, 66), title, font=ft, fill=(240, 242, 246))
d.text(((W - d.textlength(tag, font=fs)) // 2, 178), tag, font=fs, fill=(160, 166, 178))
shot = Image.open(os.path.join(R, "hero.png")).convert("RGB")
s = 1340 / shot.width
shot = rounded(shot.resize((1340, int(shot.height * s)), Image.LANCZOS), 16)
sx, sy = (W - shot.width) // 2, 250
sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(sh).rounded_rectangle((sx, sy + 20, sx + shot.width, sy + shot.height + 20), 16, fill=(0, 0, 0, 200))
ban.alpha_composite(sh.filter(ImageFilter.GaussianBlur(30)))
ban.alpha_composite(shot, (sx, sy))
ImageDraw.Draw(ban).rounded_rectangle((sx - 1, sy - 1, sx + shot.width, sy + shot.height), 17, outline=(78, 82, 94), width=1)
fade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
fp = fade.load()
for y in range(H - 260, H):
    a = int(255 * ((y - (H - 260)) / 260) ** 1.6)
    for xx in range(W):
        fp[xx, y] = (13, 14, 17, a)
ban.alpha_composite(fade)
ban.convert("RGB").save(os.path.join(R, "banner.png"), optimize=True)

for name in ("edit-text", "home"):
    framed(os.path.join(R, f"{name}.png"), 1100, pad=36).convert("RGB").save(os.path.join(R, f"{name}-framed.png"), optimize=True)
print("banner done")
