#!/usr/bin/env python3
"""Build a long-form compilation from rendered clips.

Compilations rank in YouTube search in a way single 30s clips never do
("GTA 6 funny moments" is a proven query). This stitches our clips into one
video with a title card, chapter list and a consistent re-encode.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

W, H, FPS = 1080, 1920, 30


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-1500:])


def probe(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def title_card(text: str, sub: str, out: Path, seconds: float = 4.0) -> None:
    ass = out.with_suffix(".ass")
    ass.write_text(
        f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Big,DejaVu Sans,90,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,2,0,1,12,4,5,80,80,0,1
Style: Small,DejaVu Sans,46,&H00D0D0D0,&H00D0D0D0,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,8,3,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:0{int(seconds)},Big,,0,0,0,,{{\\an5\\pos(540,880)}}{text}
Dialogue: 0,0:00:00.30,0:00:0{int(seconds)},Small,,0,0,0,,{{\\an5\\pos(540,1060)}}{sub}
""",
        encoding="utf-8",
    )
    run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=0x0d0d12:s={W}x{H}:d={seconds}:r={FPS}",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-vf", f"ass=filename='{ass.as_posix()}'",
        "-t", f"{seconds}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        str(out),
    ])


def normalise(src: Path, dst: Path) -> None:
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}",
        "-af", "aresample=48000",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        str(dst),
    ])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--sub", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("clip_ids", nargs="+", type=int)
    args = ap.parse_args()

    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from clipforge.db import db

    rows = db().query(
        "SELECT id, path, title FROM clips WHERE id IN (%s) ORDER BY id"
        % ",".join("?" * len(args.clip_ids)), tuple(args.clip_ids))
    by_id = {int(r["id"]): r for r in rows}
    ordered = [by_id[i] for i in args.clip_ids if i in by_id]
    print(f"clips: {len(ordered)}")

    work = Path(tempfile.mkdtemp(prefix="compile-"))
    parts: list[Path] = []
    card = work / "card.mp4"
    title_card(args.title, args.sub, card)
    parts.append(card)

    for r in ordered:
        src = Path(r["path"])
        if not src.exists():
            print("missing", src)
            continue
        dst = work / f"{int(r['id']):04d}.mp4"
        normalise(src, dst)
        parts.append(dst)
        print("  +", r["title"][:60])

    lst = work / "list.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts) + "\n")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out),
    ])
    print(f"built {out} | {probe(out)/60:.1f} min")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
