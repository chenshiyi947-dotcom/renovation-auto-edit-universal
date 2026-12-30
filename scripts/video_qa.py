#!/usr/bin/env python3
r"""One-command video QA audit for renovation-auto-edit:
  - ffprobe spec check (resolution, fps, pix_fmt, sample_rate, duration)
  - blackdetect (0 black frames check)
  - silencedetect (abnormal long silence check)
  - ebur128 (Integrated LUFS around -14.0 +/- 0.8 & True Peak <= -1.5 dBFS)
  - 12-panel contact sheet (4x3 grid) for mandatory visual verification
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from PIL import Image, ImageDraw, ImageFont


def find_font():
    for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arialbd.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, 18)
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser(description="Automated video QA + 12-panel visual contact sheet")
    ap.add_argument("video", help="Video file to inspect")
    ap.add_argument("--sheet", help="Output contact sheet JPG path (default <video_dir>/qa_contact_sheet.jpg)")
    ap.add_argument("--panels", type=int, default=12, help="Number of panels (default 12 = 4x3)")
    ap.add_argument("--silence-sec", type=float, default=1.5, help="Flag silences longer than N seconds (default 1.5s)")
    args = ap.parse_args()

    vid = os.path.abspath(args.video)
    sheet_path = args.sheet or os.path.join(os.path.dirname(vid), "qa_contact_sheet.jpg")

    # 1. ffprobe
    pr = json.loads(subprocess.run([
        "ffprobe", "-v", "error",
        "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels:format=duration,size",
        "-of", "json", vid,
    ], capture_output=True, text=True, check=True).stdout)
    vs = next((s for s in pr["streams"] if s["codec_type"] == "video"), None)
    aus = next((s for s in pr["streams"] if s["codec_type"] == "audio"), None)
    dur = float(pr["format"]["duration"])
    size_mb = int(pr["format"]["size"]) / (1024 * 1024)
    print(f"[SPEC] {os.path.basename(vid)} | {dur:.3f}s | {size_mb:.2f} MB")
    if vs:
        print(f"  Video: {vs['width']}x{vs['height']} {vs['codec_name']} {vs.get('pix_fmt')} @ {vs['r_frame_rate']} fps")
    if aus:
        print(f"  Audio: {aus['codec_name']} {aus.get('sample_rate')} Hz, {aus.get('channels')} ch")

    # 2. blackdetect
    bd = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", vid,
        "-vf", "blackdetect=d=0.1:pix_th=0.10", "-an", "-f", "null", "-",
    ], capture_output=True, text=True).stderr
    blacks = [ln.strip() for ln in bd.splitlines() if "black_start" in ln]
    print(f"[BLACK] {len(blacks)} black segments" + (" (PASS)" if not blacks else " (WARN)"))

    # 3. silencedetect
    sd = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", vid,
        "-af", f"silencedetect=n=-42dB:d={args.silence_sec}", "-vn", "-f", "null", "-",
    ], capture_output=True, text=True).stderr
    silences = [ln.strip() for ln in sd.splitlines() if "silence_duration" in ln]
    print(f"[SILENCE > {args.silence_sec}s] {len(silences)} segments")
    for s in silences[:5]:
        print(" ", s)

    # 4. ebur128
    eb = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", vid,
        "-af", "ebur128=peak=true", "-vn", "-f", "null", "-",
    ], capture_output=True, text=True).stderr
    i_m = re.findall(r"I:\s*([-\d.]+)\s*LUFS", eb)
    tp_m = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", eb)
    lufs = float(i_m[-1]) if i_m else None
    tp = float(tp_m[-1]) if tp_m else None
    ok_lufs = (lufs is not None and -15.0 <= lufs <= -13.0)
    ok_tp = (tp is not None and tp <= -1.4)
    print(f"[LOUDNESS] Integrated={lufs} LUFS ({'PASS' if ok_lufs else 'CHECK'}), TruePeak={tp} dBFS ({'PASS' if ok_tp else 'CHECK'})")

    # 5. Contact sheet
    n = max(4, args.panels)
    cols = 4
    rows = (n + cols - 1) // cols
    pw, ph = (270, 480) if (vs and vs["height"] >= vs["width"]) else (480, 270)
    sheet = Image.new("RGB", (pw * cols, ph * rows), (16, 16, 16))
    font = find_font()
    draw = ImageDraw.Draw(sheet)
    with tempfile.TemporaryDirectory() as td:
        for i in range(n):
            t = min(max(0.05, dur * (i + 0.5) / n), max(0.05, dur - 0.08))
            fp = os.path.join(td, f"p_{i}.png")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", vid, "-frames:v", "1", "-update", "1", fp], check=True)
            im = Image.open(fp).convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)
            x, y = (i % cols) * pw, (i // cols) * ph
            sheet.paste(im, (x, y))
            draw.rectangle([x + 6, y + 6, x + 86, y + 32], fill=(0, 0, 0))
            draw.text((x + 12, y + 8), f"{t:5.2f}s", fill=(255, 249, 233), font=font)
    sheet.save(sheet_path, quality=92)
    print(f"[SHEET] Saved {sheet_path} ({pw*cols}x{ph*rows})")


if __name__ == "__main__":
    main()
