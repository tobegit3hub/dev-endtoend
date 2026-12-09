#!/usr/bin/env python3
"""Render the dev-endtoend intro video.

Every frame is a pure function of time, drawn with Pillow and piped as raw
RGB into ffmpeg. No PNG sequence touches the disk, and re-running with the
same font stack reproduces the same video.

    python3 videos/make_intro.py \
        --out videos/dev-endtoend-intro.mp4 \
        --poster videos/poster.png

    # inspect a few frames without encoding
    python3 videos/make_intro.py --at 2.9,6.5,14 --frames-dir /tmp/frames

Requires: Pillow, ffmpeg. No audio track is generated.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------- geometry --
W, H = 1920, 1080
FPS = 30
# Scene timing is authored against a 38s "design timeline"; the shipped cut is
# shorter, which scales the whole timeline (faster, nothing dropped).
DESIGN_TOTAL = 38.0
DURATION = 28.5

# ------------------------------------------------------------------ palette --
BG_TOP = (10, 14, 29)
BG_BOT = (17, 26, 47)
TEXT = (233, 238, 247)
MUTED = (150, 166, 190)
DIM = (104, 120, 146)
BLUE = (79, 142, 247)
BLUE_SOFT = (96, 165, 250)
GREEN = (52, 211, 153)
AMBER = (251, 191, 36)
CARD = (17, 24, 39)
BORDER = (46, 60, 84)
TERM_BG = (13, 20, 36)

# ------------------------------------------------------------------- fonts --
CJK_TTC = "/System/Library/Fonts/PingFang.ttc"
MONO_TTC = "/System/Library/Fonts/Menlo.ttc"
# PingFang.ttc face order: HK/TC/SC for Regular, Medium, Semibold, Light.
CJK_FACE = {"regular": 2, "medium": 5, "semibold": 8, "light": 11}

_font_cache: dict[tuple, ImageFont.FreeTypeFont] = {}


def font(size: int, weight: str = "regular", mono: bool = False):
    key = (size, weight, mono)
    if key not in _font_cache:
        if mono:
            path, index = MONO_TTC, 1 if weight == "bold" else 0
        else:
            path, index = CJK_TTC, CJK_FACE[weight]
        _font_cache[key] = ImageFont.truetype(path, size, index=index)
    return _font_cache[key]


# ------------------------------------------------------------------- easing --
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


def smoothstep(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x: float) -> float:
    x = clamp(x)
    return 1 - (1 - x) ** 3


def seg(t: float, start: float, end: float) -> float:
    if end <= start:
        return 1.0 if t >= end else 0.0
    return clamp((t - start) / (end - start))


def fade(t: float, start: float, dur: float = 0.4) -> float:
    return smoothstep(seg(t, start, start + dur))


def lerp_rgb(a, b, k):
    return tuple(int(round(a[i] + (b[i] - a[i]) * k)) for i in range(3))


# -------------------------------------------------------------------- text --
def text_width(s: str, f, tracking: float = 0.0) -> float:
    if not s:
        return 0.0
    return sum(f.getlength(c) for c in s) + tracking * (len(s) - 1)


def draw_text(canvas, xy, s, f, rgb, alpha=1.0, anchor="la", tracking=0.0, spacing=10):
    """Blend text onto the RGBA canvas. Supports letter-spacing."""
    if alpha <= 0.004 or not s:
        return
    col = rgb + (int(round(255 * clamp(alpha))),)
    d = ImageDraw.Draw(canvas, "RGBA")
    if tracking:
        x, y = xy
        total = text_width(s, f, tracking)
        if anchor[0] == "m":
            x -= total / 2
        elif anchor[0] == "r":
            x -= total
        asc, desc = f.getmetrics()
        if anchor[1] == "m":
            y -= (asc + desc) / 2
        elif anchor[1] == "s":
            y -= asc
        for ch in s:
            d.text((x, y), ch, font=f, fill=col)
            x += f.getlength(ch) + tracking
    else:
        align = "center" if anchor[0] == "m" else "left"
        d.multiline_text(xy, s, font=f, fill=col, anchor=anchor, spacing=spacing, align=align)


def is_wide(ch: str) -> bool:
    """True for CJK / full-width characters that Menlo cannot draw."""
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF or 0x3000 <= o <= 0x303F
            or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFFEF)


def mixed_width(s: str, size: int) -> float:
    return sum((font(size) if is_wide(c) else font(size, "regular", mono=True)).getlength(c)
               for c in s)


def draw_mixed(canvas, xy, s, size, rgb, alpha=1.0, anchor="lm"):
    """Monospace latin with CJK fallback, so Chinese never renders as tofu."""
    if alpha <= 0.004 or not s:
        return
    f_mono, f_cjk = font(size, "regular", mono=True), font(size)
    widths = [(f_cjk if is_wide(c) else f_mono).getlength(c) for c in s]
    asc, desc = f_mono.getmetrics()
    x, y = xy
    if anchor[0] == "m":
        x -= sum(widths) / 2
    elif anchor[0] == "r":
        x -= sum(widths)
    baseline = y + (asc - desc) / 2 if anchor[1] == "m" else y + asc
    col = rgb + (int(round(255 * clamp(alpha))),)
    d = ImageDraw.Draw(canvas, "RGBA")
    for c, w in zip(s, widths):
        d.text((x, baseline), c, font=(f_cjk if is_wide(c) else f_mono), fill=col, anchor="ls")
        x += w


def chip(canvas, cx, cy, w, h, radius=18, fill=None, outline=None, width=2, alpha=1.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    a = int(round(255 * clamp(alpha)))
    box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
    d.rounded_rectangle(
        box,
        radius=radius,
        fill=(fill + (a,)) if fill else None,
        outline=(outline + (a,)) if outline else None,
        width=width,
    )


# --------------------------------------------------------------- background --
def make_background() -> Image.Image:
    grad = Image.new("RGB", (1, H))
    for y in range(H):
        grad.putpixel((0, y), lerp_rgb(BG_TOP, BG_BOT, y / (H - 1)))
    bg = grad.resize((W, H), Image.BILINEAR).convert("RGBA")

    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W + 1, 64):
        for y in range(0, H + 1, 64):
            gd.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(120, 140, 180, 26))
    bg.alpha_composite(grid)
    return bg


def make_glow(size: int, rgb, strength: int = 110) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    steps = 80
    for i in range(steps, 0, -1):
        r = size / 2 * i / steps
        v = int(strength * (1 - i / steps) ** 2.2)
        md.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], fill=v)
    mask = mask.filter(ImageFilter.GaussianBlur(size // 16))
    sprite = Image.new("RGBA", (size, size), rgb + (255,))
    sprite.putalpha(mask)
    return sprite


BG = make_background()
GLOW_BLUE = make_glow(1100, (60, 110, 230), 120)
GLOW_TEAL = make_glow(760, (30, 140, 140), 80)


def draw_backdrop(canvas, t: float):
    drift = 26 * __import__("math").sin(t * 0.5)
    canvas.alpha_composite(GLOW_BLUE, (int(-380 + drift), int(-420)))
    canvas.alpha_composite(GLOW_TEAL, (int(W - 420 - drift), int(H - 380)))


# ------------------------------------------------------------------ scenes --
def scene_title(canvas, t: float, a: float):
    """0.0 - 3.5s: name, one-liner, what it is."""
    if a <= 0.004:
        return
    pill_a = a * fade(t, 0.15)
    pill_w = text_width("GitHub · Agent Skills", font(28, "medium"), 2) + 86
    chip(canvas, W / 2, 318, pill_w, 62, radius=31, outline=BLUE, alpha=0.55 * pill_a)
    draw_text(canvas, (W / 2, 318), "GitHub · Agent Skills", font(28, "medium"),
              BLUE_SOFT, pill_a, anchor="mm", tracking=2)

    title_a = a * fade(t, 0.3, 0.6)
    draw_text(canvas, (W / 2 + 4, 470), "dev-endtoend", font(150, "semibold"),
              TEXT, title_a, anchor="mm", tracking=5)

    line_half = 190 * ease_out(seg(t, 0.7, 1.6))
    if line_half > 2:
        d = ImageDraw.Draw(canvas, "RGBA")
        d.line([W / 2 - line_half, 578, W / 2 + line_half, 578],
               fill=BLUE + (int(255 * 0.85 * a),), width=4)

    draw_text(canvas, (W / 2, 652), "把一句需求，变成可 review 的 PR",
              font(52, "regular"), MUTED, a * fade(t, 1.1), anchor="mm")
    draw_text(canvas, (W / 2, 730), "方案 → 编码 → PR → review，全程留痕",
              font(30, "light"), DIM, a * fade(t, 1.5), anchor="mm")


def icon_issue(d, cx, cy, col):
    d.rounded_rectangle([cx - 42, cy - 46, cx + 42, cy + 46], radius=10, outline=col, width=3)
    for i, dy in enumerate((-18, 2)):
        d.line([cx - 24, cy + dy, cx + 24, cy + dy], fill=col, width=3)
    d.line([cx - 6, cy + 24, cx + 24, cy + 24], fill=col, width=3)


def icon_terminal(d, cx, cy, col):
    d.rounded_rectangle([cx - 46, cy - 38, cx + 46, cy + 38], radius=9, outline=col, width=3)
    d.line([cx - 46, cy - 16, cx + 46, cy - 16], fill=col, width=2)
    d.line([cx - 26, cy + 2, cx - 10, cy + 14], fill=col, width=3)
    d.line([cx - 10, cy + 14, cx - 26, cy + 26], fill=col, width=3)
    d.line([cx + 2, cy + 26, cx + 24, cy + 26], fill=col, width=3)


def icon_pr(d, cx, cy, col):
    d.ellipse([cx - 34, cy - 40, cx - 14, cy - 20], outline=col, width=3)
    d.ellipse([cx - 34, cy + 20, cx - 14, cy + 40], outline=col, width=3)
    d.line([cx - 24, cy - 20, cx - 24, cy + 20], fill=col, width=3)
    d.ellipse([cx + 14, cy - 10, cx + 34, cy + 10], outline=col, width=3)
    d.line([cx + 24, cy - 10, cx + 24, cy - 26], fill=col, width=3)
    d.line([cx + 24, cy + 10, cx + 24, cy + 26], fill=col, width=3)


def scene_pain(canvas, t: float, a: float):
    """3.5 - 9.0s: what is broken today."""
    if a <= 0.004:
        return
    draw_text(canvas, (W / 2, 236), "需求、实现、评审，散落在三个地方",
              font(44, "medium"), TEXT, a * fade(t, 0.1), anchor="mm")

    cards = [
        (440, icon_issue, "需求 · Issue", "方案留在脑子里"),
        (960, icon_terminal, "改动 · 终端", "只在本地跑通"),
        (1480, icon_pr, "评审 · PR", "结论散在评论"),
    ]
    for i, (cx, icon, title, sub) in enumerate(cards):
        ca = a * fade(t, 0.3 + i * 0.18, 0.5)
        if ca <= 0.004:
            continue
        lift = 14 * (1 - ease_out(seg(t, 0.3 + i * 0.18, 1.0 + i * 0.18)))
        cy = 465 + lift
        chip(canvas, cx, cy, 360, 252, radius=26, fill=CARD, outline=BORDER, width=2, alpha=0.95 * ca)
        icon(ImageDraw.Draw(canvas, "RGBA"), cx, cy - 46, MUTED + (int(255 * ca),))
        draw_text(canvas, (cx, cy + 44), title, font(34, "medium"), TEXT, ca, anchor="mm")
        draw_text(canvas, (cx, cy + 96), sub, font(26, "light"), MUTED, ca, anchor="mm")

    draw_text(canvas, (W / 2, 800), "三步之间，全靠人手搬运",
              font(40, "medium"), AMBER, a * fade(t, 2.6, 0.6), anchor="mm")


def check(d, x, y, s, col, width=4):
    d.line([x - s * 0.55, y, x - s * 0.1, y + s * 0.45], fill=col, width=width)
    d.line([x - s * 0.1, y + s * 0.45, x + s * 0.6, y - s * 0.5], fill=col, width=width)


def arrow(d, x, y, col, width=3, size=13):
    d.line([x - 26, y, x + 20, y], fill=col, width=width)
    d.line([x + 20, y, x + 6, y - size], fill=col, width=width)
    d.line([x + 20, y, x + 6, y + size], fill=col, width=width)


def scene_pipeline(canvas, t: float, a: float):
    """9.0 - 26.0s: the three steps, their artifacts, and the gates."""
    if a <= 0.004:
        return
    d = ImageDraw.Draw(canvas, "RGBA")

    # header
    draw_text(canvas, (W / 2, 118), "dev-endtoend", font(46, "semibold"),
              BLUE_SOFT, a * fade(t, 0.05, 0.5), anchor="mm", tracking=2)
    rail_a = a * fade(t, 0.3, 0.7)
    if rail_a > 0.004:
        d.line([400, 178, 1520, 178], fill=BORDER + (int(235 * rail_a),), width=3)
        d.line([400, 178, 400, 300], fill=BORDER + (int(235 * rail_a),), width=3)
        d.line([960, 178, 960, 300], fill=BORDER + (int(235 * rail_a),), width=3)
        d.line([1520, 178, 1520, 300], fill=BORDER + (int(235 * rail_a),), width=3)

    steps = [
        (180, "01", "dev-plan", "方案设计", 1.0, "<!-- dev-plan -->", "方案评论到 Issue"),
        (740, "02", "dev-code", "编码自测", 4.0, "dev/issue-1", "实现报告评论"),
        (1300, "03", "dev-pr", "提交评审", 7.4, "PR #2", "review 报告评论"),
    ]
    CW, CH, TOP = 440, 250, 300

    for i, (x0, idx, name, sub, t_on, tag1, tag2) in enumerate(steps):
        appear = fade(t, 0.15 + i * 0.14, 0.5)
        if appear <= 0.004:
            continue
        active = seg(t, t_on, t_on + 0.35)
        done = seg(t, t_on + 2.0, t_on + 2.4)
        ca = a * appear
        lift = 16 * (1 - ease_out(appear))

        border = lerp_rgb(BORDER, BLUE, active)
        border = lerp_rgb(border, GREEN, done * 0.9)
        fill = lerp_rgb(CARD, (20, 32, 58), active * 0.55)

        if active > 0.01 and done < 0.99:
            for k in range(2):
                pad = 12 + k * 14
                d.rounded_rectangle([x0 - pad, TOP + lift - pad, x0 + CW + pad, TOP + lift + CH + pad],
                                    radius=26 + pad, outline=border + (int(20 * active * ca),), width=2)
        d.rounded_rectangle([x0, TOP + lift, x0 + CW, TOP + lift + CH], radius=24,
                            fill=fill + (int(245 * ca),), outline=border + (int(255 * ca),), width=3)

        draw_text(canvas, (x0 + 34, TOP + lift + 34), idx, font(26, "medium"), DIM, ca)
        draw_text(canvas, (x0 + 34, TOP + lift + 92), name, font(54, "semibold"), TEXT, ca)
        draw_text(canvas, (x0 + 34, TOP + lift + 172), sub, font(30, "light"), MUTED, ca)

        # status dot → check
        cxk, cyk = x0 + CW - 44, TOP + lift + 46
        if done > 0.02:
            d.ellipse([cxk - 15, cyk - 15, cxk + 15, cyk + 15],
                      fill=GREEN + (int(235 * done * ca),))
            check(d, cxk, cyk, 13, (8, 20, 14) + (int(255 * done * ca),), 4)
        elif active > 0.02:
            d.ellipse([cxk - 13, cyk - 13, cxk + 13, cyk + 13],
                      outline=BLUE + (int(240 * active * ca),), width=3)
            d.ellipse([cxk - 5, cyk - 5, cxk + 5, cyk + 5], fill=BLUE + (int(240 * active * ca),))

        # artifact tag
        ta = a * fade(t, t_on + 0.5, 0.5)
        if ta > 0.004:
            ty = 600 + 12 * (1 - ease_out(seg(t, t_on + 0.5, t_on + 1.0)))
            d.rounded_rectangle([x0, ty, x0 + CW, ty + 104], radius=16,
                                fill=(15, 23, 42) + (int(230 * ta),),
                                outline=BORDER + (int(255 * ta),), width=2)
            draw_text(canvas, (x0 + CW / 2, ty + 34), tag1, font(26, "regular", mono=True),
                      BLUE_SOFT if i < 2 else GREEN, ta, anchor="mm")
            draw_text(canvas, (x0 + CW / 2, ty + 72), tag2, font(24, "light"), MUTED, ta, anchor="mm")

    # arrows between cards
    for i, x in enumerate((690, 1250)):
        aa = a * fade(t, 0.9 + i * 0.35, 0.5)
        if aa > 0.004:
            arrow(d, x, TOP + 125, DIM + (int(210 * aa),))

    # human-in-the-loop gates sitting on the rail
    for i, x in enumerate((680, 1240)):
        ga = a * fade(t, 2.4 + i * 3.4, 0.5)
        if ga > 0.004:
            w = text_width("人工确认", font(22, "medium")) + 96
            chip(canvas, x, 178, w, 50, radius=25, fill=(26, 22, 10), outline=AMBER, width=2, alpha=ga)
            gx = x - w / 2 + 34
            d.line([gx, 165, gx, 191], fill=AMBER + (int(255 * ga),), width=3)
            d.line([gx + 8, 165, gx + 8, 191], fill=AMBER + (int(255 * ga),), width=3)
            draw_text(canvas, (x + 18, 178), "人工确认", font(22, "medium"), AMBER, ga, anchor="mm")

    # captions
    draw_text(canvas, (W / 2, 800), "三段产物全部落盘到 Issue 与 PR · 幂等、可追溯",
              font(34, "regular"), TEXT, a * fade(t, 9.7, 0.6) * (1 - fade(t, 12.6, 0.4)),
              anchor="mm")
    draw_text(canvas, (W / 2, 800), "每步都能停下来确认，也可以一句话全自动",
              font(34, "regular"), AMBER, a * fade(t, 13.0, 0.6), anchor="mm")


def typed(s: str, t: float, t0: float, dur: float) -> str:
    return s[: int(len(s) * seg(t, t0, t0 + dur) + 0.5)]


def scene_terminal(canvas, t: float, a: float):
    """26.0 - 33.0s: what it looks like to actually use it."""
    if a <= 0.004:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    x0, y0, x1, y1 = 300, 236, 1620, 872
    d.rounded_rectangle([x0, y0, x1, y1], radius=26, fill=TERM_BG + (int(240 * a),),
                        outline=BORDER + (int(255 * a),), width=2)
    d.line([x0, y0 + 66, x1, y0 + 66], fill=BORDER + (int(255 * a),), width=2)
    for i, col in enumerate(((248, 113, 113), (251, 191, 36), (52, 211, 153))):
        d.ellipse([x0 + 34 + i * 40, y0 + 26, x0 + 50 + i * 40, y0 + 42],
                  fill=col + (int(200 * a),))
    draw_text(canvas, (x0 + 170, y0 + 34), "dev-endtoend — zsh", font(24, "regular", mono=True),
              DIM, a, anchor="lm")

    lx, ly, lh = x0 + 52, y0 + 120, 82
    prompt = "$ "
    pw = mixed_width(prompt, 32)
    cmd1 = "用 dev-endtoend 完成 #12"
    shown1 = typed(cmd1, t, 0.35, 1.4)
    draw_mixed(canvas, (lx, ly), prompt, 32, GREEN, a)
    draw_mixed(canvas, (lx + pw, ly), shown1, 32, TEXT, a)
    cur = (lx + pw + mixed_width(shown1, 32), ly)

    rows = [
        (2.0, "→ 方案已评论到 Issue #12，等待你确认", MUTED),
        (2.9, "> 确认", BLUE_SOFT),
        (3.4, "✓ 已推送 dev/issue-12 · 实现报告已评论", GREEN),
        (4.2, "✓ PR #13 已创建 · review 结论：通过", GREEN),
    ]
    for i, (t0, s, col) in enumerate(rows):
        shown = typed(s, t, t0, 0.55)
        if not shown:
            break
        yy = ly + lh * (i + 1)
        draw_mixed(canvas, (lx + pw, yy), shown, 30, col, a)
        cur = (lx + pw + mixed_width(shown, 30), yy)

    shown2 = typed("全自动：用 dev-endtoend 完成 #14", t, 4.9, 1.2)
    if t >= 4.6:
        ly2 = ly + lh * 5
        draw_mixed(canvas, (lx, ly2), prompt, 32, GREEN, a)
        draw_mixed(canvas, (lx + pw, ly2), shown2, 32, TEXT, a)
        cur = (lx + pw + mixed_width(shown2, 32), ly2)

    # blinking cursor
    if t > 0.35 and int(t * 2) % 2 == 0:
        d.rectangle([cur[0] + 4, cur[1] - 16, cur[0] + 15, cur[1] + 16],
                    fill=TEXT + (int(230 * a),))


def scene_outro(canvas, t: float, a: float):
    """33.0 - 38.0s: recall + where to find it."""
    if a <= 0.004:
        return
    draw_text(canvas, (W / 2, 352), "dev-endtoend", font(104, "semibold"),
              TEXT, a * fade(t, 0.05, 0.5), anchor="mm", tracking=3)
    draw_text(canvas, (W / 2, 448), "把研发流程，做成可确认、可复现的流水线",
              font(34, "light"), MUTED, a * fade(t, 0.35, 0.5), anchor="mm")

    feats = ["幂等评论", "人工确认关卡", "全自动模式"]
    for i, s in enumerate(feats):
        ca = a * fade(t, 0.8 + i * 0.16, 0.45)
        if ca <= 0.004:
            continue
        w = text_width(s, font(28, "medium")) + 72
        chip(canvas, W / 2 + (i - 1) * 340, 556, w, 72, radius=36,
             fill=(16, 26, 48), outline=BLUE, width=2, alpha=0.9 * ca)
        draw_text(canvas, (W / 2 + (i - 1) * 340, 556), s, font(28, "medium"),
                  BLUE_SOFT, ca, anchor="mm")

    draw_text(canvas, (W / 2, 700), "github.com/tobegit3hub/dev-endtoend",
              font(32, "regular", mono=True), GREEN, a * fade(t, 1.7, 0.5), anchor="mm")
    draw_text(canvas, (W / 2, 772), "安装 skills，然后在仓库里说话就行",
              font(28, "light"), DIM, a * fade(t, 2.0, 0.5), anchor="mm")


SCENES = [
    (0.0, 3.5, scene_title),
    (3.5, 9.0, scene_pain),
    (9.0, 26.0, scene_pipeline),
    (26.0, 33.0, scene_terminal),
    (33.0, DESIGN_TOTAL, scene_outro),
]


def scale_timeline(total: float):
    """Map the design timeline onto [0, total].

    Every scene keeps its share of the runtime, so a shorter total plays the
    same content faster instead of dropping scenes. Returns the rescaled
    windows plus the local-time speed factor (design seconds per real second).
    """
    k = total / DESIGN_TOTAL
    return [(s * k, e * k) for s, e, _ in SCENES], 1.0 / k


def scene_alpha(t: float, start: float, end: float, total: float = DURATION) -> float:
    if not (start <= t < end):
        return 0.0
    fin = 0.45 if start > 0 else 0.01
    fout = 0.45 if end < total - 0.01 else 0.01
    return min(smoothstep(seg(t, start, start + fin)), 1 - smoothstep(seg(t, end - fout, end)))


def render_frame(t: float, total: float = DURATION) -> Image.Image:
    canvas = BG.copy()
    draw_backdrop(canvas, t)
    windows, speed = scale_timeline(total)
    for (_, _, fn), (start, end) in zip(SCENES, windows):
        a = scene_alpha(t, start, end, total)
        if a > 0.004:
            fn(canvas, (t - start) * speed, a)

    if t < 0.6:  # fade up from black
        canvas = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), canvas, smoothstep(seg(t, 0, 0.6)))
    if t > total - 0.7:  # fade out
        k = smoothstep(seg(t, total - 0.7, total))
        canvas = Image.blend(canvas, Image.new("RGBA", (W, H), (0, 0, 0, 255)), k)
    return canvas.convert("RGB")


# ------------------------------------------------------------------- render --
def encode(out: Path, fps: int, crf: int, duration: float):
    total = int(round(duration * fps))
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-tune", "animation",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.0",
        "-movflags", "+faststart",
        str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(total):
            frame = render_frame(i / fps, duration)
            proc.stdin.write(frame.tobytes())
            if i % 60 == 0:
                print(f"  frame {i}/{total}", file=sys.stderr, flush=True)
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0:
        raise SystemExit(f"ffmpeg failed with exit code {code}")
    print(f"  wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {duration:.1f}s, {total} frames)",
          file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="Render the dev-endtoend intro video")
    ap.add_argument("--out", type=Path, default=Path(__file__).with_name("dev-endtoend-intro.mp4"))
    ap.add_argument("--poster", type=Path, default=Path(__file__).with_name("poster.png"))
    ap.add_argument("--poster-time", type=float, default=2.2,
                    help="seconds into the rendered video")
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--crf", type=int, default=24)
    ap.add_argument("--duration", type=float, default=DURATION,
                    help="total seconds; the design timeline is rescaled to fit")
    ap.add_argument("--at", default=None, help="comma separated timestamps to dump as PNG stills")
    ap.add_argument("--frames-dir", type=Path, default=Path("/tmp/dev-endtoend-frames"))
    ap.add_argument("--skip-video", action="store_true")
    args = ap.parse_args()

    if args.at:
        args.frames_dir.mkdir(parents=True, exist_ok=True)
        for raw in args.at.split(","):
            t = float(raw)
            render_frame(t, args.duration).save(args.frames_dir / f"frame-{t:06.2f}.png")
            print(f"  still t={t}s -> {args.frames_dir}", file=sys.stderr)
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if not args.skip_video:
        encode(args.out, args.fps, args.crf, args.duration)
    if args.poster:
        render_frame(args.poster_time, args.duration).resize((1600, 900), Image.LANCZOS).save(
            args.poster, optimize=True)
        print(f"  wrote {args.poster} ({args.poster.stat().st_size / 1e3:.0f} kB)", file=sys.stderr)


if __name__ == "__main__":
    main()
