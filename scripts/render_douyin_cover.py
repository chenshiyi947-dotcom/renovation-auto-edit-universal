#!/usr/bin/env python3
r"""Universal 3:4 (1080x1440) Douyin Cover Typography Renderer (reference-image-free).

Works with ANY base portrait extracted from the video (via extract_cover_frames.py)
or AI-refined from the video's subject frames. Zero personal reference assets required.

Features:
- Exact 3:4 (1080x1440) smart crop preserving upper headroom (--crop-y controls vertical framing bias)
- Champagne-gold / amber / dark-espresso editorial palette with zero garbled Chinese characters
- Supports `*highlight*` markup inside --line1 / --line2 for oversized warm amber-gold focal words/numbers
- Two bottom layouts:
    --mode bar     : Frosted espresso bar with warm gold left badge + concise description
    --mode gallery : 4-card rounded real-photo comparison strip (`path|label` x 4)
- Saves directly to current user's Desktop (`~/Desktop/<name>_抖音封面_3x4.jpg`) by default
"""
import argparse
import os
import re
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1440
DEFAULT_DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")


def find_font_pair():
    bold_cands = [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
    reg_cands = [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf"]
    fb = next((p for p in bold_cands if os.path.exists(p)), None)
    fr = next((p for p in reg_cands if os.path.exists(p)), fb)
    if not fb:
        raise FileNotFoundError("No usable Chinese bold font found in C:\\Windows\\Fonts")
    return fb, fr


def smart_crop_resize(im, tw, th, crop_y=0.22):
    """Crop to exact target aspect ratio. For taller 9:16 video frames, crop_y=0.22 biases upward to keep head & headroom."""
    iw, ih = im.size
    tr = tw / th
    ir = iw / ih
    if ir > tr:
        nw = int(round(ih * tr))
        x0 = (iw - nw) // 2
        im = im.crop((x0, 0, x0 + nw, ih))
    else:
        nh = int(round(iw / tr))
        max_y = max(0, ih - nh)
        y0 = int(round(max_y * max(0.0, min(1.0, crop_y))))
        im = im.crop((0, y0, iw, y0 + nh))
    return im.resize((tw, th), Image.Resampling.LANCZOS)


def round_corners(im, rad):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width, im.height], radius=rad, fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask)
    return out


def parse_spans(txt):
    parts = re.split(r"(\*[^*]+\*)", txt)
    spans = []
    for p in parts:
        if not p:
            continue
        if p.startswith("*") and p.endswith("*") and len(p) > 2:
            spans.append((p[1:-1], True))
        else:
            spans.append((p, False))
    return spans


def draw_rich_line(td, shd, text_str, y_base, f_norm, f_hi, gap=8):
    spans = parse_spans(text_str)
    items = []
    tot_w = 0
    for seg, is_hi in spans:
        font = f_hi if is_hi else f_norm
        bb = td.textbbox((0, 0), seg, font=font)
        sw, sh = bb[2] - bb[0], bb[3] - bb[1]
        items.append((seg, is_hi, font, sw, sh, bb[1]))
        tot_w += sw
    if len(items) > 1:
        tot_w += gap * (len(items) - 1)

    x = (W - tot_w) // 2
    max_norm_h = max((it[4] for it in items if not it[1]), default=items[0][4])
    for seg, is_hi, font, sw, sh, _ in items:
        if is_hi:
            y = y_base - int((sh - max_norm_h) * 0.65)
            fill = (255, 208, 92, 255)
            st_w, st_col = 7, (36, 24, 14, 245)
        else:
            y = y_base
            fill = (255, 251, 244, 255)
            st_w, st_col = 5, (28, 22, 18, 240)
        shd.text((x, y + 6), seg, font=font, fill=(14, 10, 8, 175), stroke_width=st_w + 3, stroke_fill=(14, 10, 8, 145))
        td.text((x, y), seg, font=font, fill=fill, stroke_width=st_w, stroke_fill=st_col)
        x += sw + gap


def main():
    ap = argparse.ArgumentParser(description="Universal 3:4 Douyin cover typography renderer (video-extracted subject)")
    ap.add_argument("--base", required=True, help="Input 3:4 AI-refined cover base or extracted video keyframe")
    ap.add_argument("--pill", required=True, help="Top pill badge text (8-14 chars)")
    ap.add_argument("--line1", required=True, help="Hero headline line 1 (supports *highlight*)")
    ap.add_argument("--line2", required=True, help="Hero headline line 2 (supports *highlight*)")
    ap.add_argument("--mode", choices=["bar", "gallery", "none"], default="bar")
    ap.add_argument("--badge", default="避坑必看", help="Left warm-gold badge text for --mode bar")
    ap.add_argument("--desc", default="", help="Right description text for --mode bar")
    ap.add_argument("--cards", nargs="*", default=[], help="4 items `img_path|label` for --mode gallery")
    ap.add_argument("--crop-y", type=float, default=0.22, help="Vertical crop bias 0.0(top)-1.0(bottom) when cropping 9:16 frames (default 0.22)")
    ap.add_argument("--name", default="抖音封面", help="Output base filename on Desktop (ignored if --out set)")
    ap.add_argument("--out", default=None, help="Explicit output path (defaults to ~/Desktop)")
    ap.add_argument("--shift-y", type=int, default=0, help="Vertical nudge for top title block in px")
    args = ap.parse_args()

    if not os.path.exists(args.base):
        raise FileNotFoundError(f"Base image not found: {args.base}")

    font_bold, font_reg = find_font_pair()
    out_path = args.out or os.path.join(DEFAULT_DESKTOP, f"{args.name}_抖音封面_3x4.jpg")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    im = smart_crop_resize(Image.open(args.base).convert("RGBA"), W, H, crop_y=args.crop_y)

    # Subtle editorial scrims for top/bottom legibility
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(0, 390):
        t = 1.0 - y / 390.0
        sd.line([(0, y), (W, y)], fill=(22, 18, 15, int(130 * (t ** 1.4))))
    bot_start = 1060 if args.mode == "gallery" else 1140
    bot_max = 210 if args.mode == "gallery" else 155
    for y in range(bot_start, H):
        t = (y - bot_start) / (H - bot_start)
        sd.line([(0, y), (W, y)], fill=(18, 14, 12, int(bot_max * (t ** 1.25))))
    im = Image.alpha_composite(im, scrim)

    plain1, plain2 = args.line1.replace("*", ""), args.line2.replace("*", "")
    sz1 = min(76, max(54, int(900 / max(1, len(plain1)))))
    sz2 = min(92, max(64, int(860 / max(1, len(plain2)))))
    sz2_hi = int(sz2 * 1.22)

    f_pill = ImageFont.truetype(font_bold, 32)
    f_l1 = ImageFont.truetype(font_bold, sz1)
    f_l1_hi = ImageFont.truetype(font_bold, int(sz1 * 1.15))
    f_l2 = ImageFont.truetype(font_bold, sz2)
    f_l2_hi = ImageFont.truetype(font_bold, sz2_hi)
    f_foot_b = ImageFont.truetype(font_bold, 34)
    f_foot_s = ImageFont.truetype(font_reg, 30)
    f_tag = ImageFont.truetype(font_bold, 24)

    sh_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sh_layer)
    tx_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(tx_layer)

    # 1. Top Pill
    pb = td.textbbox((0, 0), args.pill, font=f_pill)
    pw, ph = pb[2] - pb[0], pb[3] - pb[1]
    px, py = (W - pw) // 2, 52 + args.shift_y
    td.rounded_rectangle(
        [px - 32, py - 12, px + pw + 32, py + ph + 16],
        radius=30, fill=(30, 24, 20, 224), outline=(242, 194, 106, 238), width=2,
    )
    td.text((px, py - 2), args.pill, font=f_pill, fill=(252, 220, 148, 255))

    # 2. Hero Lines 1 & 2
    draw_rich_line(td, shd, args.line1, 120 + args.shift_y, f_l1, f_l1_hi, gap=10)
    draw_rich_line(td, shd, args.line2, 214 + args.shift_y, f_l2, f_l2_hi, gap=12)

    # 3. Bottom Bar or 4-Card Gallery
    if args.mode == "bar" and args.desc:
        bl = td.textbbox((0, 0), args.badge, font=f_foot_b)
        br = td.textbbox((0, 0), args.desc, font=f_foot_s)
        wl, hl = bl[2] - bl[0], bl[3] - bl[1]
        wr, hr = br[2] - br[0], br[3] - br[1]
        bar_w = min(W - 60, wl + wr + 108)
        bar_h = 84
        bx0, by0 = (W - bar_w) // 2, 1292
        td.rounded_rectangle(
            [bx0, by0, bx0 + bar_w, by0 + bar_h],
            radius=22, fill=(22, 18, 15, 220), outline=(235, 190, 108, 220), width=2,
        )
        tag_x0, tag_y0 = bx0 + 14, by0 + 14
        tag_w, tag_h = wl + 36, bar_h - 28
        td.rounded_rectangle([tag_x0, tag_y0, tag_x0 + tag_w, tag_y0 + tag_h], radius=14, fill=(242, 182, 72, 255))
        td.text((tag_x0 + 18, tag_y0 + (tag_h - hl) // 2 - 4), args.badge, font=f_foot_b, fill=(28, 20, 14, 255))
        td.text((tag_x0 + tag_w + 22, by0 + (bar_h - hr) // 2 - 3), args.desc, font=f_foot_s, fill=(250, 244, 232, 255))
    elif args.mode == "gallery" and args.cards:
        n = min(4, len(args.cards))
        card_w, card_h, gap = 232, 224, 18
        total_w = card_w * n + gap * (n - 1)
        x_start, y_top = (W - total_w) // 2, 1172
        for i, spec in enumerate(args.cards[:n]):
            img_p, lbl = spec.split("|", 1)
            cx = x_start + i * (card_w + gap)
            shd.rounded_rectangle([cx, y_top + 6, cx + card_w, y_top + card_h + 6], radius=16, fill=(0, 0, 0, 175))
            thumb = smart_crop_resize(Image.open(img_p).convert("RGB"), card_w - 8, card_h - 46, crop_y=0.5)
            td.rounded_rectangle([cx, y_top, cx + card_w, y_top + card_h], radius=16, fill=(26, 22, 18, 242), outline=(238, 194, 108, 225), width=2)
            tx_layer.paste(round_corners(thumb, 12), (cx + 4, y_top + 4))
            lb = td.textbbox((0, 0), lbl, font=f_tag)
            td.text((cx + (card_w - (lb[2] - lb[0])) // 2, y_top + card_h - 38), lbl, font=f_tag, fill=(255, 232, 176, 255))

    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=7))
    out = Image.alpha_composite(im, sh_layer)
    out = Image.alpha_composite(out, tx_layer)
    out.convert("RGB").save(out_path, quality=95)
    print(f"Saved cover: {out_path} ({out.size[0]}x{out.size[1]})")


if __name__ == "__main__":
    main()
