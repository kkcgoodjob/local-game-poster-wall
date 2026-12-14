# -*- coding: utf-8 -*-
"""生成 NOCTURNE 海报墙的 Windows 图标与网页 favicon。

视觉：暖黑圆角砖 + 金色海报 + 深色播放三角。
只依赖 Pillow；运行后输出：
  media/nocturne-icon.png
  media/nocturne.ico
  static/favicon.svg
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

BASE = Path(__file__).resolve().parents[1]
MEDIA = BASE / "media"
STATIC = BASE / "static"
S = 1024


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vertical_gradient(size, top, bottom):
    img = Image.new("RGB", (size, size), top)
    px = img.load()
    for y in range(size):
        c = lerp(top, bottom, y / (size - 1))
        for x in range(size):
            px[x, y] = c
    return img


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return m


def draw_icon():
    MEDIA.mkdir(exist_ok=True)
    STATIC.mkdir(exist_ok=True)

    # 暖黑底砖
    bg = vertical_gradient(S, (23, 21, 26), (7, 7, 9)).convert("RGBA")
    mask = rounded_mask(S, 214)
    bg.putalpha(mask)

    # 顶部暖金光晕
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((150, -260, 874, 430), fill=(201, 164, 106, 72))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    bg.alpha_composite(glow)

    # 细金边
    edge = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ed = ImageDraw.Draw(edge)
    ed.rounded_rectangle((10, 10, S - 11, S - 11), radius=204,
                         outline=(230, 197, 141, 118), width=5)
    ed.rounded_rectangle((24, 24, S - 25, S - 25), radius=190,
                         outline=(255, 255, 255, 18), width=2)
    bg.alpha_composite(edge)

    # 海报投影
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((326, 214, 726, 842), radius=76, fill=(0, 0, 0, 190))
    shadow = shadow.filter(ImageFilter.GaussianBlur(34))
    bg.alpha_composite(shadow)

    # 金色海报主体
    poster_w, poster_h = 400, 656
    px0, py0 = (S - poster_w) // 2, 184
    px1, py1 = px0 + poster_w, py0 + poster_h
    poster_mask = Image.new("L", (S, S), 0)
    pmd = ImageDraw.Draw(poster_mask)
    pmd.rounded_rectangle((px0, py0, px1, py1), radius=72, fill=255)

    gold = vertical_gradient(S, (242, 214, 158), (178, 133, 73)).convert("RGBA")
    gold.putalpha(poster_mask)
    bg.alpha_composite(gold)

    poster_line = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    pld = ImageDraw.Draw(poster_line)
    pld.rounded_rectangle((px0 + 5, py0 + 5, px1 - 6, py1 - 6), radius=67,
                          outline=(255, 248, 230, 92), width=4)
    pld.rounded_rectangle((px0 + 13, py0 + 13, px1 - 14, py1 - 14), radius=60,
                          outline=(91, 61, 28, 42), width=3)
    bg.alpha_composite(poster_line)

    # 播放三角：视觉中心略向右修正
    play = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    pd = ImageDraw.Draw(play)
    pd.polygon([(455, 386), (455, 638), (652, 512)], fill=(13, 11, 9, 255))
    bg.alpha_composite(play)

    master = bg.resize((256, 256), Image.LANCZOS)
    png_path = MEDIA / "nocturne-icon.png"
    ico_path = MEDIA / "nocturne.ico"
    master.save(png_path)

    sizes = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40),
             (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(ico_path, format="ICO", sizes=sizes)

    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#17151a"/>
      <stop offset="1" stop-color="#070709"/>
    </linearGradient>
    <radialGradient id="glow" cx=".5" cy=".12" r=".72">
      <stop offset="0" stop-color="#c9a46a" stop-opacity=".28"/>
      <stop offset="1" stop-color="#c9a46a" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#f2d69e"/>
      <stop offset="1" stop-color="#b28549"/>
    </linearGradient>
  </defs>
  <rect x="2" y="2" width="60" height="60" rx="13.4" fill="url(#bg)"/>
  <rect x="2" y="2" width="60" height="60" rx="13.4" fill="url(#glow)"/>
  <rect x="2.7" y="2.7" width="58.6" height="58.6" rx="12.8" fill="none"
        stroke="#e6c58d" stroke-opacity=".46" stroke-width=".7"/>
  <rect x="19.5" y="11.5" width="25" height="41" rx="4.5" fill="#000" opacity=".32"/>
  <rect x="19.5" y="11.5" width="25" height="41" rx="4.5" fill="url(#gold)"/>
  <path d="M28.45 24.15v15.7l12.3-7.85z" fill="#0d0b09"/>
</svg>
"""
    (STATIC / "favicon.svg").write_text(svg, encoding="utf-8")
    print(png_path)
    print(ico_path)
    print(STATIC / "favicon.svg")


if __name__ == "__main__":
    draw_icon()
