#!/usr/bin/env python3
r"""End-to-end audio mixing (auto SFX + optional BGM sidechain ducking + 2-pass -14 LUFS loudnorm)
and 5-track video compositing for renovation-auto-edit.

Usage:
  python mix_and_composite.py <base.mp4> <output.mp4> \
    --plan plan.json --art art.mov --type type.mov --ass subtitles.ass \
    [--zoom-cuts 2.77,5.63,9.00] [--bgm path/to/bgm.mp3 --bgm-vol 0.14]
"""
import argparse
import json
import math
import os
import random
import re
import struct
import subprocess
import tempfile
import wave


def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def escape_ff_path(p):
    return os.path.abspath(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def synthesize_sfx(out_wav, total_dur, plan=None, zoom_cuts=None):
    """Synthesize subtle action-synced 48kHz stereo PCM SFX from plan.json & zoom cuts."""
    sr = 48000
    n = max(1, int(round(sr * total_dur)))
    L = [0.0] * n
    R = [0.0] * n

    def add_buf(t_sec, samples, gain=1.0, pan=0.0):
        i0 = int(round(t_sec * sr))
        gl = gain * math.sqrt(0.5 * (1.0 - pan))
        gr = gain * math.sqrt(0.5 * (1.0 + pan))
        for k, v in enumerate(samples):
            idx = i0 + k
            if 0 <= idx < n:
                L[idx] += v * gl
                R[idx] += v * gr

    def wood_tick(freq=720.0, dur=0.065):
        m = int(sr * dur)
        return [math.sin(2 * math.pi * freq * (i / sr)) * math.exp(-i / (sr * 0.012)) for i in range(m)]

    def soft_whoosh(dur=0.28, f0=180.0, f1=480.0):
        rng = random.Random(42)
        m = int(sr * dur)
        out, lp = [], 0.0
        for i in range(m):
            u = i / max(1, m)
            env = math.sin(math.pi * u) ** 1.6
            fc = f0 + (f1 - f0) * u
            alpha = min(0.95, 2 * math.pi * fc / sr)
            lp = lp + alpha * (rng.uniform(-1.0, 1.0) - lp)
            out.append(lp * env)
        return out

    def warm_chime(dur=0.80):
        m = int(sr * dur)
        out = []
        for i in range(m):
            t = i / sr
            env = math.exp(-t * 4.5) * min(1.0, t / 0.015)
            v = (0.60 * math.sin(2 * math.pi * 523.25 * t)
                 + 0.35 * math.sin(2 * math.pi * 659.25 * t)
                 + 0.25 * math.sin(2 * math.pi * 783.99 * t))
            out.append(v * env)
        return out

    if plan:
        fps = float(plan.get("fps", 30))
        for idx, c in enumerate(plan.get("cards", [])):
            t = float(c["start"]) / fps
            add_buf(t, wood_tick(740 if idx % 2 == 0 else 860), gain=0.14, pan=-0.12 if idx % 2 == 0 else 0.12)
        if plan.get("recap"):
            rt = float(plan["recap"]["start"]) / fps
            add_buf(rt, soft_whoosh(0.34, 220, 620), gain=0.15)
            add_buf(rt + 0.30, warm_chime(0.85), gain=0.12)

    for idx, t in enumerate(zoom_cuts or []):
        push = (idx % 2 == 0)
        add_buf(max(0.0, t - 0.03), soft_whoosh(0.30, 160 if push else 420, 440 if push else 160), gain=0.10)

    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            lv = max(-1.0, min(1.0, L[i]))
            rv = max(-1.0, min(1.0, R[i]))
            frames += struct.pack("<hh", int(lv * 32767), int(rv * 32767))
        wf.writeframes(frames)
    print(f"[mix] Synthesized SFX: {out_wav} ({total_dur:.3f}s)")


def two_pass_loudnorm(in_wav, out_m4a, target_i=-14.0, target_tp=-1.5, target_lra=11.0):
    p1 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", in_wav,
         "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
         "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
    if not m:
        raise RuntimeError("Failed to parse loudnorm pass 1 JSON stats")
    st = json.loads(m.group(0))
    print(f"[mix] Loudnorm pass 1: input_i={st['input_i']} LUFS, input_tp={st['input_tp']} dBTP")
    ln2 = (
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:linear=true:"
        f"measured_I={st['input_i']}:measured_TP={st['input_tp']}:"
        f"measured_LRA={st['input_lra']}:measured_thresh={st['input_thresh']}:"
        f"offset={st['target_offset']}"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
         "-i", in_wav, "-af", ln2,
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out_m4a],
        check=True,
    )


def main():
    ap = argparse.ArgumentParser(description="Renovation 5-track mixer (SFX + optional BGM ducking + -14 LUFS) & compositor")
    ap.add_argument("base", help="Base video (.mp4)")
    ap.add_argument("output", help="Output master video (.mp4)")
    ap.add_argument("--plan", help="Optional plan.json (sets total timeline duration, recap pad, and auto SFX timing)")
    ap.add_argument("--art", help="Optional transparent ProRes 4444 diagram/recap track (art.mov)")
    ap.add_argument("--type", dest="type_mov", help="Optional transparent ProRes 4444 title track (type.mov)")
    ap.add_argument("--ass", help="Optional styled .ass subtitle file to hard-burn")
    ap.add_argument("--sfx", help="Optional existing sfx.wav (if omitted and --plan/--zoom-cuts given, auto-synthesizes)")
    ap.add_argument("--no-sfx", action="store_true", help="Disable SFX layer completely")
    ap.add_argument("--zoom-cuts", default="", help="Optional comma-separated keyframe zoom timestamps for subtle whoosh SFX")
    ap.add_argument("--bgm", help="Optional background music file (auto-looped, faded, and sidechain-ducked under voice)")
    ap.add_argument("--bgm-vol", type=float, default=0.14, help="Base BGM volume before sidechain ducking (default 0.14)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--target-tp", type=float, default=-1.5)
    ap.add_argument("--work-dir", help="Optional directory to keep intermediate sfx.wav / mixed_audio.m4a")
    args = ap.parse_args()

    base_dur = probe_duration(args.base)
    plan = json.load(open(args.plan, encoding="utf-8")) if args.plan else None
    if plan:
        total_dur = float(plan["total"]) / float(plan.get("fps", args.fps))
    elif args.art:
        total_dur = max(base_dur, probe_duration(args.art))
    else:
        total_dur = base_dur
    pad_dur = max(0.0, total_dur - base_dur)

    work = args.work_dir or tempfile.mkdtemp(prefix="reno_mix_")
    os.makedirs(work, exist_ok=True)
    zoom_cuts = [float(x) for x in args.zoom_cuts.split(",") if x.strip()]

    sfx_path = None
    if not args.no_sfx:
        if args.sfx and os.path.exists(args.sfx):
            sfx_path = args.sfx
        elif plan or zoom_cuts:
            sfx_path = os.path.join(work, "sfx.wav")
            synthesize_sfx(sfx_path, total_dur, plan=plan, zoom_cuts=zoom_cuts)

    # 1. Build audio pre-mix (cleaned voice + optional SFX + optional sidechain-ducked BGM)
    pre_mix = os.path.join(work, "pre_mix.wav")
    a_inputs = ["-i", args.base]
    fc_parts = [
        f"[0:a]highpass=f=80,afftdn=nf=-25,"
        f"acompressor=threshold=-20dB:ratio=2.5:attack=10:release=120,"
        f"apad=whole_dur={total_dur:.6f}[vo_clean];"
    ]
    mix_labels = []
    if args.bgm:
        fc_parts.append("[vo_clean]asplit=2[vo_out][vo_sc];")
        mix_labels.append("[vo_out]")
    else:
        mix_labels.append("[vo_clean]")

    idx = 1
    if sfx_path:
        a_inputs += ["-i", sfx_path]
        mix_labels.append(f"[{idx}:a]")
        idx += 1

    if args.bgm:
        a_inputs += ["-stream_loop", "-1", "-i", args.bgm]
        fade_out_st = max(0.0, total_dur - 2.5)
        fc_parts.append(
            f"[{idx}:a]atrim=duration={total_dur:.6f},asetpts=PTS-STARTPTS,"
            f"volume={args.bgm_vol:.3f},afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out_st:.3f}:d=2.5[bgm_lvl];"
            f"[bgm_lvl][vo_sc]sidechaincompress=threshold=0.04:ratio=6:attack=20:release=350[bgm_duck];"
        )
        mix_labels.append("[bgm_duck]")
        idx += 1

    if len(mix_labels) == 1:
        fc_parts.append(f"{mix_labels[0]}acopy[m]")
    else:
        fc_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0[m]")

    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning"]
        + a_inputs
        + ["-filter_complex", "".join(fc_parts), "-map", "[m]",
           "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", pre_mix],
        check=True,
    )

    # 2. Two-pass broadcast loudness normalization
    mixed_m4a = os.path.join(work, "mixed_audio.m4a")
    two_pass_loudnorm(pre_mix, mixed_m4a, args.target_lufs, args.target_tp)

    # 3. 5-track video compositing
    v_inputs = ["-i", args.base]
    v_idx = 1
    type_idx = art_idx = None
    if args.type_mov:
        v_inputs += ["-i", args.type_mov]
        type_idx = v_idx
        v_idx += 1
    if args.art:
        v_inputs += ["-i", args.art]
        art_idx = v_idx
        v_idx += 1
    v_inputs += ["-i", mixed_m4a]
    aud_idx = v_idx

    v_lines = []
    if pad_dur > 0.02:
        v_lines.append(f"[0:v]tpad=stop_mode=clone:stop_duration={pad_dur + 0.1:.3f},trim=duration={total_dur:.6f},setpts=PTS-STARTPTS[vc0];")
    else:
        v_lines.append(f"[0:v]trim=duration={total_dur:.6f},setpts=PTS-STARTPTS[vc0];")
    cur = "[vc0]"
    step_n = 1
    if type_idx is not None:
        v_lines.append(f"{cur}[{type_idx}:v]overlay=0:0:shortest=1[vc{step_n}];")
        cur = f"[vc{step_n}]"
        step_n += 1
    if art_idx is not None:
        v_lines.append(f"{cur}[{art_idx}:v]overlay=0:0:shortest=1[vc{step_n}];")
        cur = f"[vc{step_n}]"
        step_n += 1
    if args.ass:
        esc_ass = escape_ff_path(args.ass)
        v_lines.append(f"{cur}ass='{esc_ass}'[vout]")
    else:
        v_lines.append(f"{cur}copy[vout]")

    fc_file = os.path.join(work, "composite_fc.txt")
    with open(fc_file, "w", encoding="utf-8") as f:
        f.write("\n".join(v_lines))

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning"]
        + v_inputs
        + ["-/filter_complex", fc_file, "-map", "[vout]", "-map", f"{aud_idx}:a:0",
           "-c:v", "libx264", "-preset", "fast", "-crf", str(args.crf),
           "-pix_fmt", "yuv420p", "-r", str(args.fps),
           "-c:a", "copy", "-shortest", "-movflags", "+faststart", args.output],
        check=True,
    )
    print(f"[mix] Master ready: {args.output} ({os.path.getsize(args.output)} bytes, {total_dur:.3f}s)")


if __name__ == "__main__":
    main()
