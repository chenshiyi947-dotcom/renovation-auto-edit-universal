#!/usr/bin/env python3
"""Calibrated speech-island detector, RMS dB / F0 speaker classifier, packed audit MP3 builder,
and 30ms micro-waveform inspector for talking-head-precision-cut.

Usage:
  1) Analyze audio and emit speech_islands.json + speaker_map.txt + packed ~26s audit MP3s:
     python analyze_islands.py analyze <audio16k.wav> <workdir> [--min-sil 0.24] [--min-dur 0.25] [--pack]
  2) Inspect 30ms energy waterfall around a seam (for trimming 0.1s off-camera bleed or end clicks):
     python analyze_islands.py micro <audio16k.wav> <start_sec> <end_sec>
"""
import argparse, json, math, os, struct, subprocess, wave


def load_wav_16k(wav_path):
    with wave.open(wav_path, "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        if ch != 1 or sw != 2:
            raise ValueError(f"Expected 16-bit mono WAV, got ch={ch}, sampwidth={sw}")
        raw = wf.readframes(wf.getnframes())
    n = len(raw) // 2
    samples = struct.unpack(f"<{n}h", raw)
    return sr, raw, samples


def rms_db(seg):
    if not seg:
        return -99.0
    rms = math.sqrt(sum(x * x for x in seg) / len(seg)) / 32768.0
    return 20.0 * math.log10(max(rms, 1e-6))


def estimate_f0(seg, sr):
    f0s = []
    win = int(0.04 * sr)
    step = int(0.02 * sr)
    lag_min = max(1, int(sr / 360))  # 360 Hz
    lag_max = max(lag_min + 2, int(sr / 85))  # 85 Hz
    for p in range(0, len(seg) - win, step):
        fr = seg[p : p + win]
        e0 = sum(x * x for x in fr)
        if e0 < 1e7:
            continue
        best_r, best_lag = 0.0, 0
        for lag in range(lag_min, lag_max, 2):
            c = sum(fr[k] * fr[k + lag] for k in range(win - lag))
            if c > best_r:
                best_r, best_lag = c, lag
        if best_lag > 0 and best_r / e0 > 0.35:
            f0s.append(sr / best_lag)
    return round(sorted(f0s)[len(f0s) // 2], 0) if f0s else 0.0


def cmd_analyze(args):
    os.makedirs(args.workdir, exist_ok=True)
    sr, raw, samples = load_wav_16k(args.wav)
    total_dur = len(samples) / sr

    # 1. Calibrate noise floor (10%) & speech level (90%) over 20ms bins
    bin_n = int(0.02 * sr)
    bins = [rms_db(samples[i : i + bin_n]) for i in range(0, len(samples) - bin_n + 1, bin_n)]
    sb = sorted(bins)
    floor_db = sb[int(len(sb) * 0.10)]
    speech_db = sb[int(len(sb) * 0.90)]
    dyn = speech_db - floor_db
    thresh_db = args.threshold if args.threshold is not None else round(max(floor_db + 13.5, -42.0), 1)
    print(f"Duration: {total_dur:.2f}s | Floor(10%): {floor_db:.1f}dB | Speech(90%): {speech_db:.1f}dB | DR: {dyn:.1f}dB")
    if dyn < 8.0:
        print("WARNING: Dynamic range < 8 dB; silence detection may be unreliable (noisy recording).")
    print(f"Using speech threshold: {thresh_db:.1f}dB, split silence >= {args.min_sil:.2f}s")

    # 2. Extract speech islands separated by >= min_sil silence
    min_sil_bins = int(round(args.min_sil / 0.02))
    islands = []
    in_speech = False
    start_b = 0
    sil_run = 0
    for i, db in enumerate(bins):
        if db >= thresh_db:
            if not in_speech:
                in_speech = True
                start_b = i
            sil_run = 0
        else:
            if in_speech:
                sil_run += 1
                if sil_run >= min_sil_bins:
                    end_b = i - sil_run + 1
                    s, e = round(start_b * 0.02, 2), round(end_b * 0.02, 2)
                    if e - s >= args.min_dur:
                        islands.append([s, e])
                    in_speech = False
                    sil_run = 0
    if in_speech:
        s, e = round(start_b * 0.02, 2), round(len(bins) * 0.02, 2)
        if e - s >= args.min_dur:
            islands.append([s, e])

    speech_tot = sum(e - s for s, e in islands)
    print(f"Found {len(islands)} speech islands: {speech_tot:.1f}s / {total_dur:.1f}s ({speech_tot/total_dur*100:.1f}% speech, {(1-speech_tot/total_dur)*100:.1f}% silence)")

    with open(os.path.join(args.workdir, "speech_islands.json"), "w", encoding="utf-8") as f:
        json.dump(islands, f, indent=2)

    # 3. Classify each island by RMS dB (primary) & F0 Hz (secondary)
    offcam_cut = speech_db - 11.5  # typically ~ -29.5 dB when speech_db ~ -18 dB
    rows = []
    lines = [f"# Off-camera loudness cutoff: < {offcam_cut:.1f} dB (speech90={speech_db:.1f} dB)"]
    for idx, (s, e) in enumerate(islands, 1):
        seg = samples[int(s * sr) : int(e * sr)]
        db = round(rms_db(seg), 1)
        f0 = estimate_f0(seg, sr)
        role = "OFFCAM?" if db < offcam_cut else "ONCAM"
        pitch_tag = "F" if f0 >= 185 else ("M" if f0 > 0 else "?")
        rows.append({"idx": idx, "s": s, "e": e, "dur": round(e - s, 2), "db": db, "f0": f0, "role": role, "pitch": pitch_tag})
        lines.append(f"{idx:3d} [{s:6.2f} -> {e:6.2f}] ({e-s:4.2f}s) {db:5.1f}dB F0={f0:3.0f}Hz {pitch_tag} {role}")

    with open(os.path.join(args.workdir, "speaker_map.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.workdir, "speaker_map.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote speaker_map.txt ({sum(1 for r in rows if r['role']=='ONCAM')} ONCAM, {sum(1 for r in rows if r['role']!='ONCAM')} OFFCAM?)")

    # 4. Optional: pack islands into ~26s audit MP3 chunks with 0.35s silence spacers
    if args.pack:
        cdir = os.path.join(args.workdir, "audit_chunks")
        os.makedirs(cdir, exist_ok=True)
        spacer = b"\x00\x00" * int(0.35 * sr)
        chunks, cur_pcm, cur_map, cur_t = [], bytearray(), [], 0.0
        for r in rows:
            pa = max(0.0, r["s"] - 0.06)
            pb = min(total_dur, r["e"] + 0.06)
            seg_bytes = raw[int(pa * sr) * 2 : int(pb * sr) * 2]
            seg_dur = len(seg_bytes) / (2 * sr)
            if cur_t + seg_dur + 0.35 > 27.0 and cur_map:
                chunks.append((bytes(cur_pcm), cur_map))
                cur_pcm, cur_map, cur_t = bytearray(), [], 0.0
            cur_map.append({**r, "cs": round(cur_t, 2), "ce": round(cur_t + seg_dur, 2)})
            cur_pcm.extend(seg_bytes)
            cur_pcm.extend(spacer)
            cur_t += seg_dur + 0.35
        if cur_map:
            chunks.append((bytes(cur_pcm), cur_map))

        map_lines = []
        for ci, (pcm, cmap) in enumerate(chunks, 1):
            wav_p = os.path.join(cdir, f"chunk_{ci:02d}.wav")
            mp3_p = os.path.join(cdir, f"chunk_{ci:02d}.mp3")
            with wave.open(wav_p, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav_p, "-b:a", "64k", mp3_p], check=True)
            os.remove(wav_p)
            map_lines.append(f"\n=== CHUNK {ci:02d} ({mp3_p}) ===")
            for m in cmap:
                map_lines.append(
                    f"{m['idx']:3d} chunk[{m['cs']:5.2f}-{m['ce']:5.2f}] orig[{m['s']:6.2f}-{m['e']:6.2f}] "
                    f"({m['dur']:4.2f}s) {m['db']:5.1f}dB F0={m['f0']:3.0f}Hz {m['pitch']} {m['role']}"
                )
        with open(os.path.join(args.workdir, "audit_chunks_map.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(map_lines) + "\n")
        print(f"Packed {len(chunks)} audit MP3 chunks in {cdir}")


def cmd_micro(args):
    sr, _, samples = load_wav_16k(args.wav)
    step = args.step
    t = args.start
    while t < args.end:
        i0 = max(0, int(t * sr))
        i1 = min(len(samples), int((t + step) * sr))
        db = rms_db(samples[i0:i1])
        bar = "#" * max(0, int((db + 55) / 1.5))
        print(f"{t:7.2f}s {db:5.1f}dB |{bar}")
        t += step


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("analyze")
    p1.add_argument("wav")
    p1.add_argument("workdir")
    p1.add_argument("--threshold", type=float, default=None)
    p1.add_argument("--min-sil", type=float, default=0.24)
    p1.add_argument("--min-dur", type=float, default=0.25)
    p1.add_argument("--pack", action="store_true")

    p2 = sub.add_parser("micro")
    p2.add_argument("wav")
    p2.add_argument("start", type=float)
    p2.add_argument("end", type=float)
    p2.add_argument("--step", type=float, default=0.03)

    a = ap.parse_args()
    if a.cmd == "analyze":
        cmd_analyze(a)
    else:
        cmd_micro(a)
