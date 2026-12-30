#!/usr/bin/env python3
r"""Renovation terminology subtitle helper:
  1. `prompt` — print concise Whisper --initial-prompt string for high first-pass Chinese renovation accuracy
  2. `fix`    — apply glossary homophone corrections to an SRT file + audit report (line length & diff)
  3. `ass`    — export Douyin 9:16 safe-zone styled ASS subtitles with automatic single-phrase warm-orange highlight
"""
import argparse
import json
import os
import re
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_GLOSSARY = os.path.join(SKILL_ROOT, "assets", "renovation_glossary.json")


def load_glossary(path, extra_path=None):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    flat = {}
    for _, mapping in data.get("corrections", {}).items():
        flat.update(mapping)
    if extra_path:
        with open(extra_path, encoding="utf-8") as f:
            extra = json.load(f)
        if isinstance(extra, dict):
            flat.update(extra)
    # Longest key first to prevent partial shadowing
    ordered = sorted(flat.items(), key=lambda kv: len(kv[0]), reverse=True)
    return data, ordered


def parse_srt(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = f.read().replace("\r\n", "\n").strip()
    if not raw:
        return []
    blocks = re.split(r"\n{2,}", raw)
    entries = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.split("\n") if ln.strip()]
        if len(lines) < 3:
            continue
        m = re.match(r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})", lines[1])
        if not m:
            continue
        entries.append({
            "idx": len(entries) + 1,
            "start": m.group(1),
            "end": m.group(2),
            "text": " ".join(lines[2:]),
        })
    return entries


def write_srt(entries, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for i, e in enumerate(entries, 1):
            f.write(f"{i}\n{e['start']} --> {e['end']}\n{e['text']}\n\n")


def srt_to_ass_time(ts):
    # HH:MM:SS,mmm -> H:MM:SS.cc
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    cs = int(round(int(ms) / 10.0))
    if cs >= 100:
        cs = 99
    return f"{int(h)}:{m}:{s}.{cs:02d}"


def highlight_once(text, highlight_terms):
    """Wrap at most ONE high-value number/unit or glossary keyword in warm-orange ASS tag."""
    # Prefer numeric renovation callouts like 18处 / 110cm / 16A / 90% / 3要1不要 / 15万
    m = re.search(r"(\d+(?:\.\d+)?\s*(?:%|A|cm|mm|米|厘米|公分|平|㎡|万|千|块|元|处|个|项|年|倍|要\d+不要))", text)
    target = m.group(1) if m else None
    if not target:
        for kw in sorted(highlight_terms, key=len, reverse=True):
            if kw in text:
                target = kw
                break
    if not target:
        return text
    # ASS BGR color for warm orange #FFAB46 -> &H0046ABFF&
    return text.replace(target, r"{\c&H0046ABFF&\b1}" + target + r"{\c&H00FFFFFF&\b1}", 1)


def cmd_prompt(args):
    data, _ = load_glossary(args.glossary)
    print(data["whisper_prompt"])


def cmd_fix(args):
    _, ordered = load_glossary(args.glossary, args.extra_dict)
    entries = parse_srt(args.input)
    changes = []
    long_lines = []
    for e in entries:
        orig = e["text"]
        cur = orig
        applied = []
        for wrong, right in ordered:
            if wrong != right and wrong in cur:
                cur = cur.replace(wrong, right)
                applied.append(f"{wrong}->{right}")
        e["text"] = cur
        if applied:
            changes.append((e["idx"], orig, cur, applied))
        clean_len = len(re.sub(r"\s+", "", cur))
        if clean_len > args.max_chars:
            long_lines.append((e["idx"], clean_len, cur))

    out_path = args.output or args.input
    write_srt(entries, out_path)
    print(f"Processed {len(entries)} lines -> {out_path}")
    print(f"Glossary replacements: {len(changes)} lines updated")
    for idx, orig, cur, applied in changes:
        print(f"  #{idx:03d} [{', '.join(applied)}]: {orig}  ==>  {cur}")
    if long_lines:
        print(f"Length audit (> {args.max_chars} chars): {len(long_lines)} lines to consider wrapping:")
        for idx, n, txt in long_lines[:15]:
            print(f"  #{idx:03d} ({n}字): {txt}")


def cmd_ass(args):
    data, _ = load_glossary(args.glossary)
    entries = parse_srt(args.input)
    hl_terms = data.get("highlight_terms", [])
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{args.font},{args.fontsize},&H00FFFFFF,&H0046ABFF,&H002C2F13,&H78000000,-1,0,0,0,100,100,2,0,1,4.5,1.5,2,{args.margin_l},{args.margin_r},{args.margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header.rstrip("\n")]
    hl_cnt = 0
    for e in entries:
        txt = e["text"].replace("\n", r"\N")
        if not args.no_highlight:
            new_txt = highlight_once(txt, hl_terms)
            if new_txt != txt:
                hl_cnt += 1
            txt = new_txt
        lines.append(
            f"Dialogue: 0,{srt_to_ass_time(e['start'])},{srt_to_ass_time(e['end'])},Default,,0,0,0,,{txt}"
        )
    with open(args.output, "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {args.output}: {len(entries)} lines ({hl_cnt} lines with warm-orange highlight, MarginV={args.margin_v}, MarginR={args.margin_r})")


def main():
    ap = argparse.ArgumentParser(description="Renovation glossary & subtitle tool")
    ap.add_argument("--glossary", default=DEFAULT_GLOSSARY)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("prompt", help="Print Whisper initial prompt for Chinese renovation videos")

    p_fix = sub.add_parser("fix", help="Fix renovation ASR mishearings in SRT and print diff report")
    p_fix.add_argument("input", help="Input .srt path")
    p_fix.add_argument("-o", "--output", help="Output .srt path (defaults to in-place)")
    p_fix.add_argument("--extra-dict", help="Optional custom JSON dict of {wrong: right}")
    p_fix.add_argument("--max-chars", type=int, default=14, help="Line length warning threshold (default 14)")

    p_ass = sub.add_parser("ass", help="Convert SRT to Douyin 9:16 safe-zone ASS with keyword highlight")
    p_ass.add_argument("input", help="Input .srt path")
    p_ass.add_argument("-o", "--output", required=True, help="Output .ass path")
    p_ass.add_argument("--font", default="Microsoft YaHei")
    p_ass.add_argument("--fontsize", type=int, default=56)
    p_ass.add_argument("--margin-l", type=int, default=64)
    p_ass.add_argument("--margin-r", type=int, default=160)
    p_ass.add_argument("--margin-v", type=int, default=360)
    p_ass.add_argument("--no-highlight", action="store_true")

    args = ap.parse_args()
    if args.cmd == "prompt":
        cmd_prompt(args)
    elif args.cmd == "fix":
        cmd_fix(args)
    elif args.cmd == "ass":
        cmd_ass(args)


if __name__ == "__main__":
    main()
