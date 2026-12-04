# -*- coding: utf-8 -*-
"""توليد صور بوت سوبارو: افتارات، هيدرات، جداريات، ميمز، مقاطع متحركة (PIL)."""
import io
import random

from PIL import Image, ImageDraw, ImageFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    def _ar(text):
        return get_display(arabic_reshaper.reshape(text))
except Exception:  # pragma: no cover
    def _ar(text):
        return text

GRADIENTS = [
    ((88, 28, 135), (168, 85, 247)),
    ((12, 74, 110), (14, 165, 233)),
    ((69, 10, 10), (239, 68, 68)),
    ((19, 78, 74), (45, 212, 191)),
    ((30, 27, 75), (99, 102, 241)),
    ((120, 53, 15), (245, 158, 11)),
]


def _font(size, bold=True):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _gradient(size, c1, c2):
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        for x in range(w):
            px[x, y] = (r, g, b)
    return img


def _wrap(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if draw.textlength(_ar(trial), font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _draw_centered(img, text, font, y, fill="white"):
    draw = ImageDraw.Draw(img)
    lines = _wrap(draw, text, font, img.width - 80)
    for line in lines:
        w = draw.textlength(_ar(line), font=font)
        draw.text(((img.width - w) / 2, y), _ar(line), font=font, fill=fill)
        y += int(font.size * 1.35)
    return y


def _to_bytes(img, fmt="PNG"):
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    buf.seek(0)
    return buf


def make_avatar(name):
    """افتار شخصي: حرف الاسم على خلفية متدرجة."""
    c1, c2 = random.choice(GRADIENTS)
    img = _gradient((512, 512), c1, c2)
    draw = ImageDraw.Draw(img)
    draw.ellipse((56, 56, 456, 456), outline="white", width=6)
    letter = (name or "س").strip()[0]
    font = _font(220)
    w = draw.textlength(_ar(letter), font=font)
    draw.text(((512 - w) / 2, 110), _ar(letter), font=font, fill="white")
    _draw_centered(img, name, _font(48), 400)
    return _to_bytes(img)


def make_header(text):
    """هيدر 1024×512 بنص مقتبس."""
    c1, c2 = random.choice(GRADIENTS)
    img = _gradient((1024, 512), c1, c2)
    draw = ImageDraw.Draw(img)
    draw.rectangle((30, 30, 994, 482), outline="white", width=4)
    _draw_centered(img, text, _font(56), 150)
    _draw_centered(img, "✦ بوت سوبارو ✦", _font(34), 400, fill="#E9D5FF")
    return _to_bytes(img)


def make_wallpaper(text):
    """جدارية عمودية 1080×1920 بنص مقتبس."""
    c1, c2 = random.choice(GRADIENTS)
    img = _gradient((1080, 1920), c1, c2)
    draw = ImageDraw.Draw(img)
    for cx, cy, r in ((150, 300, 90), (950, 800, 130), (200, 1500, 110), (900, 1700, 80)):
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline="white", width=3)
    _draw_centered(img, text, _font(64), 700)
    _draw_centered(img, "✦ بوت سوبارو ✦", _font(40), 1650, fill="#E9D5FF")
    return _to_bytes(img)


def make_meme(top, bottom):
    """ميم: خلفية بيضاء ونص علوي وسفلي."""
    img = Image.new("RGB", (800, 800), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, 780, 780), outline="black", width=6)
    _draw_centered(img, top, _font(54), 120, fill="black")
    _draw_centered(img, bottom, _font(54), 580, fill="black")
    return _to_bytes(img)


def make_edit_gif(text):
    """مقطع متحرك بسيط: النص يكبر ويتحرك عبر 10 إطارات."""
    frames = []
    c1, c2 = random.choice(GRADIENTS)
    for i in range(10):
        img = _gradient((480, 480), c1, c2)
        draw = ImageDraw.Draw(img)
        size = 44 + i * 3
        font = _font(size)
        w = draw.textlength(_ar(text), font=font)
        y = 200 - i * 4
        draw.text(((480 - w) / 2, y), _ar(text), font=font, fill="white")
        draw.text((180, 420), _ar("بوت سوبارو"), font=_font(28), fill="#E9D5FF")
        frames.append(img)
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:],
                   duration=150, loop=0)
    buf.seek(0)
    return buf
