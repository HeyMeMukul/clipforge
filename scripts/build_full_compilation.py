#!/usr/bin/env python3
"""Long-form compilation: full gameplay segments, landscape 16:9.

The compilations that do millions on YouTube ("GTA 6 WTF and Funny Moments")
are 10-50 minutes of continuous gameplay in 16:9 — not 30-second vertical cuts.
This stitches whole segments together with a title card.
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
W, H, FPS = 1920, 1080, 30


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-1200:])


def probe(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def card(text: str, sub: str, out: Path, seconds: float = 5.0) -> None:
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
Style: Big,DejaVu Sans,110,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,3,0,1,12,5,5,120,120,0,1
Style: Small,DejaVu Sans,52,&H00C8C8C8,&H00C8C8C8,&H00000000,&H00000000,0,0,0,0,100,100,2,0,1,8,3,5,120,120,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:0{int(seconds)},Big,,0,0,0,,{{\\an5\\pos(960,480)}}{text}
Dialogue: 0,0:00:00.40,0:00:0{int(seconds)},Small,,0,0,0,,{{\\an5\\pos(960,610)}}{sub}
""",
        encoding="utf-8")
    run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=0x0a0a10:s={W}x{H}:d={seconds}:r={FPS}",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-vf", f"ass=filename='{ass.as_posix()}'", "-t", f"{seconds}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out),
    ])


def normalise(src: Path, dst: Path, label: str | None = None) -> None:
    vf = (
        f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={W}:{H},setsar=1,fps={FPS}"
    )
    if label:
        safe = label.replace(":", "\\:").replace("'", "")
        vf += (
            f",drawtext=text='{safe}':fontcolor=white:fontsize=44:box=1:"
            f"boxcolor=black@0.55:boxborderw=18:x=40:y=40"
        )
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", vf,
        "-af", "aresample=48000",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(dst),
    ])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--sub", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--segment", action="append", default=[],
                    help="path::label")
    args = ap.parse_args()

    work = Path(tempfile.mkdtemp(prefix="fullcomp-"))
    parts: list[Path] = []
    head = work / "card.mp4"
    card(args.title, args.sub, head)
    parts.append(head)

    for idx, spec in enumerate(args.segment):
        src_s, _, label = spec.partition("::")
        src = Path(src_s)
        if not src.is_absolute():
            src = ROOT / src
        if not src.exists():
            print("missing", src)
            continue
        dst = work / f"seg{idx:02d}.mp4"
        normalise(src, dst, label or None)
        parts.append(dst)
        print(f"  + {src.name} ({probe(dst)/60:.1f} min)")

    lst = work / "list.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts) + "\n")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", "-movflags", "+faststart", str(out)])
    print(f"built {out} | {probe(out)/60:.1f} min")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
