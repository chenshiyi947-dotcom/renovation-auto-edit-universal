#!/usr/bin/env python3
r"""Extract sharpest, cleanest speaker keyframes directly from a video for reference-free Douyin 3:4 cover creation.

Zero external reference photos needed:
  1. Samples N candidate frames evenly across the active speaking window of the video
  2. Scores each frame by upper-center portrait sharpness (edge energy, filters out motion blur) + exposure balance
  3. Saves Top-K clearest speaker frames (candidate_1.jpg .. candidate_K.jpg) + a labeled contact sheet
     (cover_candidates_sheet.jpg) for instant visual selection before AI cover polish or direct typography.
"""
import argparse
import json
import os
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat


def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def find_font():
    for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arialbd.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, 24)
    return ImageFont.load_default()


def score_portrait_frame(im):
    """Score sharpness + exposure balance in the upper-center portrait region where speaker face lives."""
    w, h = im.size
    # Focus on upper-center 60% width x 55% height (y: 12%..67%, x: 20%..80%)
    roi = im.crop((int(w * 0.20), int(h * 0.12), int(w * 0.80), int(h * 0.67))).convert("L")
    roi_small = roi.resize((320, 360), Image.Resampling.BILINEAR)
    # Sharpness via FIND_EDGES variance/mean
    edges = roi_small.filter(ImageFilter.FIND_EDGES)
    e_stat = ImageStat.Stat(edges)
    sharpness = e_stat.mean[0] + e_stat.stddev[0] * 0.5
    # Exposure balance: penalize very dark (<55) or blown-out (>215) frames
    l_stat = ImageStat.Stat(roi_small)
    mean_l = l_stat.mean[0]
    std_l = l_stat.stddev[0]
    exp_penalty = 1.0
    if mean_l < 55 or mean_l > 215:
        exp_penalty = 0.55
    elif std_l < 22:
        exp_penalty = 0.65
    return sharpness * exp_penalty


def main():
    ap = argparse.ArgumentParser(description="Extract sharpest subject frames from video for reference-free cover creation")
    ap.add_argument("video", help="Input video path (.mp4 / .mov)")
    ap.add_argument("outdir", help="Output directory for top candidate frames and contact sheet")
    ap.add_argument("--samples", type=int, default=18, help="Number of frames to sample across video (default 18)")
    ap.add_argument("--top", type=int, default=3, help="Number of top sharpest frames to keep (default 3)")
    ap.add_argument("--max-sec", type=float, default=None, help="Optional max timestamp (e.g. exclude end recap slide)")
    ap.add_argument("--min-gap", type=float, default=1.5, help="Minimum seconds between selected top candidates (default 1.5s)")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    dur = probe_duration(args.video)
    eff_dur = min(dur, args.max_sec) if args.max_sec else dur
    start_t = min(0.6, eff_dur * 0.05)
    end_t = max(start_t + 0.5, eff_dur - min(0.8, eff_dur * 0.05))
    n = max(args.top, args.samples)

    scored = []
    with tempfile.TemporaryDirectory() as td:
        for i in range(n):
            t = start_t + (end_t - start_t) * (i / max(1, n - 1))
            fp = os.path.join(td, f"s_{i:02d}.png")
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", args.video,
                 "-frames:v", "1", "-update", "1", fp],
                check=True,
            )
            im = Image.open(fp).convert("RGB")
            sc = score_portrait_frame(im)
            scored.append((sc, t, im.copy()))

    scored.sort(key=lambda x: x[0], reverse=True)
    picked = []
    for sc, t, im in scored:
        if all(abs(t - pt) >= args.min_gap for _, pt, _ in picked):
            picked.append((sc, t, im))
        if len(picked) >= args.top:
            break
    if len(picked) < args.top:
        for item in scored:
            if item not in picked:
                picked.append(item)
            if len(picked) >= args.top:
                break

    meta = []
    sheet_w = 360 * len(picked)
    sheet = Image.new("RGB", (sheet_w, 640), (18, 18, 18))
    font = find_font()
    draw = ImageDraw.Draw(sheet)

    for idx, (sc, t, im) in enumerate(picked, 1):
        out_jpg = os.path.join(args.outdir, f"candidate_{idx}.jpg")
        im.save(out_jpg, quality=95)
        meta.append({"rank": idx, "time_sec": round(t, 3), "score": round(sc, 2), "path": out_jpg})

        # Add to visual contact sheet
        thumb = im.copy()
        thumb.thumbnail((360, 640), Image.Resampling.LANCZOS)
        x0 = (idx - 1) * 360 + (360 - thumb.width) // 2
        y0 = (640 - thumb.height) // 2
        sheet.paste(thumb, (x0, y0))
        bx = (idx - 1) * 360
        draw.rectangle([bx + 8, 8, bx + 352, 48], fill=(19, 47, 44))
        draw.text((bx + 16, 14), f"#{idx}  @{t:.2f}s  清晰度:{sc:.1f}", fill=(255, 249, 233), font=font)

    sheet_path = os.path.join(args.outdir, "cover_candidates_sheet.jpg")
    sheet.save(sheet_path, quality=92)
    meta_path = os.path.join(args.outdir, "candidates.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"Extracted top {len(picked)} speaker frames from {args.video} (sampled {n} frames):")
    for m in meta:
        print(f"  #{m['rank']} @{m['time_sec']}s (score={m['score']}): {m['path']}")
    print(f"Visual sheet: {sheet_path}")


if __name__ == "__main__":
    main()
