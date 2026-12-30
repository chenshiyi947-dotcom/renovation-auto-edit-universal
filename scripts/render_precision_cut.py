#!/usr/bin/env python3
r"""Frame-snapped, anti-click talking-head precision cut renderer + optional 4K/HD auto punch-in + light LUT grading + drift-calibrated SRT exporter.

Reads <workdir>/keeps.json:
  list of [start_sec, end_sec, "clean spoken text"]
  or      [start_sec, end_sec, "clean spoken text", {"zoom": 1.15, "cx": 0.5, "cy": 0.42}]
Uses  <workdir>/proxy.mp4  (CFR portrait/landscape working proxy; 4K proxy supported for lossless punch-in)
Writes:
  - <workdir>/out/cut.mp4          (frame-snapped trim+atrim+afade+concat via FFmpeg 9 `-/filter_complex`)
  - <workdir>/out/cut_check.mp3    (full audio for mandatory end-to-end ear verification)
  - <workdir>/out/cut_synced.srt   (drift-calibrated to exact probed actual_dur of cut.mp4)
  - <workdir>/keeps_synced.json    (exact timeline timestamps + zoom metadata calibrated to cut.mp4 actual_dur)
  - <workdir>/review.html          (optional, if cut-video/make_review.py is available)
"""
import argparse, json, os, shutil, statistics, subprocess, sys


SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILTIN_LUTS = {
    "warm_studio": os.path.join(SKILL_ROOT, "assets", "luts", "warm_studio.cube"),
    "bright_clean": os.path.join(SKILL_ROOT, "assets", "luts", "bright_clean.cube"),
    "site_degray": os.path.join(SKILL_ROOT, "assets", "luts", "site_degray.cube"),
}


def snap_frame(t, fps):
    return round(round(t * fps) / fps, 6)


def fmt_srt(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    mi, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{mi:02d}:{s:02d},{ms:03d}"


def probe_video_info(path):
    out = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height:format=duration",
            "-of", "json", path,
        ],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    st = data["streams"][0]
    return int(st["width"]), int(st["height"]), float(data["format"]["duration"])


def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def escape_ff_path(p):
    # FFmpeg filtergraph escaping for Windows paths (e.g. C\:/path/to/file.cube)
    return os.path.abspath(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def resolve_lut_path(lut_arg):
    if not lut_arg or lut_arg.lower() in ("none", "off", "false"):
        return None
    if lut_arg in BUILTIN_LUTS:
        p = BUILTIN_LUTS[lut_arg]
        if not os.path.exists(p):
            raise FileNotFoundError(f"Built-in LUT missing: {p}")
        return p
    if not os.path.exists(lut_arg):
        raise FileNotFoundError(f"Custom LUT file not found: {lut_arg}")
    return lut_arg


def make_zoom_filter(zoom, cx, cy, src_w, src_h, out_w, out_h):
    z = max(1.0, float(zoom))
    if z <= 1.001:
        if (src_w, src_h) == (out_w, out_h):
            return ",setsar=1"
        return f",scale={out_w}:{out_h}:flags=lanczos,setsar=1"
    cw = max(2, int(round(src_w / z)) // 2 * 2)
    ch = max(2, int(round(cw * out_h / out_w)) // 2 * 2)
    if ch > src_h:
        ch = src_h // 2 * 2
        cw = max(2, int(round(ch * out_w / out_h)) // 2 * 2)
    # Anchor crop window around (cx, cy) while keeping fully inside source bounds
    x = int(round(src_w * cx - cw / 2.0))
    y = int(round(src_h * cy - ch / 2.0))
    x = max(0, min(src_w - cw, x))
    y = max(0, min(src_h - ch, y))
    return f",crop={cw}:{ch}:{x}:{y},scale={out_w}:{out_h}:flags=lanczos,setsar=1"


def assign_punch_in(segs, punch_zoom, default_cx, default_cy, min_dur, gap_trigger):
    """Assign calm editorial zoom alternation without frantic strobe cuts on micro-clips."""
    state = False  # False = 1.0x wide, True = punch_zoom close-up
    held_dur = 0.0
    for i, seg in enumerate(segs):
        override = seg.pop("_override", None) or {}
        cx = float(override.get("cx", default_cx))
        cy = float(override.get("cy", default_cy))
        if "zoom" in override:
            seg["zoom"] = round(float(override["zoom"]), 3)
            state = seg["zoom"] > 1.02
            held_dur = seg["dur"]
        elif punch_zoom > 1.001:
            if i > 0:
                src_gap = seg["src_s"] - segs[i - 1]["src_e"]
                # Toggle only when current framing has held long enough (or a genuine jump cut gap occurred after min_dur*0.6)
                if held_dur >= min_dur or (src_gap >= gap_trigger and held_dur >= min_dur * 0.6):
                    state = not state
                    held_dur = 0.0
            seg["zoom"] = round(punch_zoom if state else 1.0, 3)
            held_dur += seg["dur"]
        else:
            seg["zoom"] = 1.0
        seg["cx"] = round(cx, 3)
        seg["cy"] = round(cy, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir", help="Directory containing proxy.mp4 and keeps.json")
    ap.add_argument("--input", default=None, help="Optional custom source video path (defaults to <workdir>/proxy.mp4)")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--pad-pre", type=float, default=0.03, help="Onset pad (default 0.03s)")
    ap.add_argument("--pad-post", type=float, default=0.06, help="Tail pad (default 0.06s)")
    ap.add_argument("--first-pre", type=float, default=0.06, help="First clip onset pad")
    ap.add_argument("--last-post", type=float, default=0.05, help="Last clip tail pad (avoid end clicks)")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--no-pad", action="store_true", help="Use keeps.json timestamps directly without extra padding")
    # 4K / HD Auto Punch-in & Keyframe Breathing Camera Motion options
    ap.add_argument("--punch-in", type=float, default=1.0,
                    help="Auto alternating close-up zoom factor (e.g. 1.16-1.20 for 1080p, 1.25-1.35 for 4K; 1.0=off)")
    ap.add_argument("--camera-mode", choices=["keyframe", "cut"], default="keyframe",
                    help="keyframe (default): smooth S-curve keyframe push/pull + breathing; cut: instant 2-cam jump cut")
    ap.add_argument("--zoom-ramp", type=float, default=0.36,
                    help="Keyframe push-in / pull-out ramp duration in seconds (default 0.36s)")
    ap.add_argument("--breath", type=float, default=0.03,
                    help="Gentle breathing zoom drift during hold in keyframe mode (default 0.03 = 3%%)")
    ap.add_argument("--zoom-ease", choices=["cubic", "snappy", "quint"], default="cubic",
                    help="Keyframe easing curve (default cubic = pro S-curve ease-in-out)")
    ap.add_argument("--punch-center", default="0.5,0.42",
                    help="Normalized focal point cx,cy for optical anchor (default 0.5,0.42 protects head room)")
    ap.add_argument("--punch-min-dur", type=float, default=2.2,
                    help="Minimum continuous seconds before alternating wide/close shot (default 2.2s)")
    ap.add_argument("--punch-gap", type=float, default=0.35,
                    help="Source jump-cut gap (sec) that allows earlier framing toggle (default 0.35s)")
    ap.add_argument("--out-size", default=None,
                    help="Optional output WxH (e.g. 1080x1920 when punching in from a 4K 2160x3840 source)")
    # Light LUT grading options
    ap.add_argument("--lut", default="none",
                    help="Light LUT preset: none | warm_studio | bright_clean | site_degray | <path/to/custom.cube>")
    ap.add_argument("--lut-strength", type=float, default=0.75,
                    help="Blend strength of LUT 0.0-1.0 (default 0.75 for natural skin-safe look)")
    ap.add_argument(
        "--review-script",
        default=os.path.join(os.path.expanduser("~"), ".gemini", "config", "skills", "cut-video", "make_review.py"),
    )
    args = ap.parse_args()

    work = args.workdir
    proxy = args.input or os.path.join(work, "proxy.mp4")
    keeps_path = os.path.join(work, "keeps.json")
    out_dir = os.path.join(work, "out")
    os.makedirs(out_dir, exist_ok=True)

    raw_keeps = json.load(open(keeps_path, encoding="utf-8"))
    src_w, src_h, src_dur = probe_video_info(proxy)
    if args.out_size:
        ow, oh = args.out_size.lower().split("x")
        out_w, out_h = int(ow), int(oh)
    else:
        out_w, out_h = src_w, src_h

    cx_str, cy_str = args.punch_center.split(",")
    default_cx, default_cy = float(cx_str), float(cy_str)
    if args.punch_in > 1.20 and max(src_w, src_h) <= 1920:
        print(f"WARNING: --punch-in {args.punch_in}x on {src_w}x{src_h} source may soften sharpness (recommended <=1.15x on 1080p, or use 4K source).", flush=True)

    lut_path = resolve_lut_path(args.lut)
    lut_strength = max(0.0, min(1.0, float(args.lut_strength)))

    segs = []
    out_t = 0.0
    prev_e = 0.0
    for i, item in enumerate(raw_keeps):
        rs, re = float(item[0]), float(item[1])
        txt = item[2] if len(item) > 2 else ""
        override = item[3] if len(item) > 3 and isinstance(item[3], dict) else None
        if args.no_pad:
            s = snap_frame(max(prev_e, rs), args.fps)
            e = snap_frame(min(src_dur, re), args.fps)
        else:
            pre = args.first_pre if i == 0 else args.pad_pre
            post = args.last_post if i == len(raw_keeps) - 1 else args.pad_post
            s = snap_frame(max(prev_e, rs - pre), args.fps)
            e = snap_frame(min(src_dur, re + post), args.fps)
        if e <= s:
            raise ValueError(f"Invalid clip #{i+1}: {s} >= {e}")
        dur = round(e - s, 6)
        segs.append({
            "idx": i + 1, "src_s": round(s, 3), "src_e": round(e, 3),
            "raw_out_s": round(out_t, 6), "raw_out_e": round(out_t + dur, 6),
            "dur": round(dur, 3), "text": txt, "_override": override,
        })
        out_t += dur
        prev_e = e

    assign_punch_in(segs, args.punch_in, default_cx, default_cy, args.punch_min_dur, args.punch_gap)
    use_keyframe = (args.punch_in > 1.001 and args.camera_mode == "keyframe")

    # Build FFmpeg 9 filtergraph (trim/atrim + optional instant crop + 12ms/15ms anti-click afade + concat + optional LUT)
    flines, v_lbls, a_lbls = [], [], []
    for i, seg in enumerate(segs):
        s, e = seg["src_s"], seg["src_e"]
        dur = e - s
        fi = min(0.012, dur * 0.2)
        fo = min(0.015, dur * 0.2)
        fst = max(0.0, dur - fo)
        if use_keyframe:
            # Keep full source resolution in stage 1 so keyframe optical affine warp crops losslessly from original pixels
            z_flt = ",setsar=1"
        else:
            z_flt = make_zoom_filter(seg["zoom"], seg["cx"], seg["cy"], src_w, src_h, out_w, out_h)
        flines.append(f"[0:v]trim=start={s:.6f}:end={e:.6f},setpts=PTS-STARTPTS{z_flt}[v{i}];")
        flines.append(
            f"[0:a]atrim=start={s:.6f}:end={e:.6f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={fi:.4f},afade=t=out:st={fst:.4f}:d={fo:.4f}[a{i}];"
        )
        v_lbls.append(f"[v{i}]")
        a_lbls.append(f"[a{i}]")

    apply_lut_here = (lut_path and lut_strength > 0.001 and not use_keyframe)
    concat_v = "[vc]" if apply_lut_here else "[v]"
    flines.append("".join(f"{v}{a}" for v, a in zip(v_lbls, a_lbls)) + f"concat=n={len(segs)}:v=1:a=1{concat_v}[a]")
    if apply_lut_here:
        esc = escape_ff_path(lut_path)
        if lut_strength >= 0.999:
            flines[-1] += ";"
            flines.append(f"[vc]lut3d=file='{esc}'[v]")
        else:
            flines[-1] += ";"
            flines.append(
                f"[vc]split=2[vorig][vlut_in];"
                f"[vlut_in]lut3d=file='{esc}'[vlut_out];"
                f"[vorig][vlut_out]blend=all_mode=normal:all_opacity={lut_strength:.3f}[v]"
            )

    filter_path = os.path.join(work, "filter.txt")
    with open(filter_path, "w", encoding="utf-8") as f:
        f.write("\n".join(flines))

    cut_mp4 = os.path.join(out_dir, "cut.mp4")
    stage1_mp4 = os.path.join(out_dir, "_cut_stage1.mp4") if use_keyframe else cut_mp4
    punch_cnt = sum(1 for s in segs if s["zoom"] > 1.001)
    lut_msg = f", LUT={args.lut}@{lut_strength:.2f}" if lut_path else ""
    punch_msg = f", camera={args.camera_mode}({punch_cnt}/{len(segs)}@{args.punch_in}x)" if punch_cnt else ""
    print(f"Rendering {len(segs)} clips ({src_w}x{src_h} -> {out_w}x{out_h}, {src_dur:.2f}s -> ~{out_t:.2f}s{punch_msg}{lut_msg})...", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-i", proxy, "-/filter_complex", filter_path,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "fast", "-crf", str(max(14, args.crf - 2) if use_keyframe else args.crf),
        "-pix_fmt", "yuv420p", "-r", str(int(args.fps)),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", stage1_mp4,
    ], check=True)

    # Probe exact actual duration and calibrate all timestamps against frame-boundary concat drift
    actual_dur = probe_duration(stage1_mp4)
    scale = actual_dur / out_t
    drift = actual_dur - out_t
    for seg in segs:
        seg["out_s"] = round(seg["raw_out_s"] * scale, 3)
        seg["out_e"] = round(seg["raw_out_e"] * scale, 3)

    if use_keyframe:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import camera_motion
        trans_cuts = [segs[i]["out_s"] for i in range(1, len(segs)) if (segs[i]["zoom"] > 1.001) != (segs[i - 1]["zoom"] > 1.001)]
        kf_segs = camera_motion.build_keyframe_segments(
            trans_cuts, actual_dur, args.punch_in, args.breath, start_close=(segs[0]["zoom"] > 1.001)
        )
        camera_motion.render_keyframe_camera(
            stage1_mp4, cut_mp4, kf_segs, cx=default_cx, cy=default_cy,
            ramp_dur=args.zoom_ramp, ease_mode=args.zoom_ease,
            out_size=f"{out_w}x{out_h}", crf=args.crf,
            lut_path=lut_path, lut_strength=lut_strength,
        )
        try:
            os.remove(stage1_mp4)
        except OSError:
            pass
        actual_dur = probe_duration(cut_mp4)

    durs = [s["dur"] for s in segs]
    print(f"Rendered {cut_mp4}: {actual_dur:.3f}s (removed {(1 - actual_dur/src_dur)*100:.1f}%, median {statistics.median(durs):.2f}s)")
    print(f"Drift calibration: sum={out_t:.3f}s -> actual={actual_dur:.3f}s (drift={drift:+.3f}s, scale={scale:.6f})")

    with open(os.path.join(work, "keeps_synced.json"), "w", encoding="utf-8") as f:
        json.dump(segs, f, ensure_ascii=False, indent=2)

    srt_path = os.path.join(out_dir, "cut_synced.srt")
    with open(srt_path, "w", encoding="utf-8") as f:
        for seg in segs:
            f.write(f"{seg['idx']}\n{fmt_srt(seg['out_s'])} --> {fmt_srt(seg['out_e'])}\n{seg['text']}\n\n")

    check_mp3 = os.path.join(out_dir, "cut_check.mp3")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", cut_mp4, "-vn", "-ac", "1", "-b:a", "64k", check_mp3], check=True)
    print(f"Wrote {srt_path} and {check_mp3} (LISTEN TO cut_check.mp3 BEFORE PACKAGING!)")

    if os.path.exists(args.review_script):
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        wav_src = os.path.join(work, "audio16k.wav")
        wav_dst = os.path.join(work, "audio.wav")
        if os.path.exists(wav_src) and not os.path.exists(wav_dst):
            shutil.copyfile(wav_src, wav_dst)
        subprocess.run([sys.executable, args.review_script, work], check=True, env=env)


if __name__ == "__main__":
    main()
