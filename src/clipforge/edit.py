from __future__ import annotations

"""Edit renderer: build a paced short from segments, text cards and an optional bed.

A *clip* is "find the moment". An *edit* is "build the feeling" - so this renderer
takes an explicit recipe (what to show, in what order, what to say) rather than
relying on the ranker.

Recipe (JSON):
{
  "name": "gta13years",
  "campaign": "growth-speed",
  "title": "...",
  "description": "...",
  "hashtags": "#gta6 #gta",
  "music": "assets/music/bed.mp3",     # optional
  "music_db": -23,                     # relative to programme audio
  "segments": [
     {"source": "assets/edits/gta6_trailer.mp4", "start": 12.0, "end": 14.5,
      "text": "13 years", "sub": "we waited"},
     ...
  ]
}
"""

import json
import re
import subprocess
from pathlib import Path

from rich.console import Console

from .config import ROOT, settings
from .util import ensure_dir, slugify

console = Console()

W, H, FPS = 1080, 1920, 30


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-1200:])


def _segment(src: Path, start: float, end: float, out: Path, mute: bool = False,
             fit: str = "crop", crop: str | None = None) -> None:
    """Trim, fit to vertical, and normalise one segment."""
    dur = max(0.3, end - start)
    pre = f"crop={crop}," if crop else ""
    if fit == "blur":
        # Keep the whole 16:9 frame (stream overlays, facecams) on a blurred background.
        vf = (
            f"{pre}split=2[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            "gblur=sigma=40[b];"
            f"[fg]scale={W}:-2[f];[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={FPS}"
        )
    else:
        vf = (
            f"{pre}scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},setsar=1,fps={FPS}"
        )
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
    ]
    if mute:
        cmd += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        cmd += ["-map", "0:v:0", "-map", "1:a:0"]
    cmd += [
        "-vf", vf,
        "-af", "aresample=48000",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        str(out),
    ]
    _run(cmd)


def _probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def _ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _build_ass(events: list[dict], out_path: Path, *, card_y: int = 1420,
               sub_y: int = 1550, card_size: int = 104,
               sub_size: int = 64) -> Path:
    font = str(settings.get("render.caption_font", "DejaVu Sans"))
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Card,{font},{card_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&HB0000000,-1,0,0,0,100,100,4,0,1,16,4,5,80,80,300,1
Style: Sub,{font},{sub_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,3,0,1,9,3,5,90,90,90,1
Style: Banner,{font},72,&H00FFFFFF,&H00FFFFFF,&H00000000,&H000020C8,-1,0,0,0,100,100,1,0,3,10,3,7,40,40,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for ev in events:
        text = str(ev.get("text") or "").replace("{", "(").replace("}", ")").strip()
        if text:
            style = "Banner" if ev.get("banner") else "Card"
            pos = "\\an7\\pos(30,40)" if ev.get("banner") else f"\\an5\\pos(540,{card_y})"
            anim = "" if ev.get("banner") else "\\fscx104\\fscy104\\t(0,120,\\fscx100\\fscy100)"
            lines.append(
                f"Dialogue: 0,{_ass_time(ev['start'])},{_ass_time(ev['end'])},{style},,0,0,0,,"
                f"{{{pos}{anim}\\fad(140,160)}}{text}"
            )
        sub = str(ev.get("sub") or "").replace("{", "(").replace("}", ")").strip()
        if sub:
            lines.append(
                f"Dialogue: 1,{_ass_time(ev['start'])},{_ass_time(ev['end'])},Sub,,0,0,0,,"
                f"{{\\an5\\pos(540,{sub_y})\\fad(160,180)}}{sub}"
            )
    out_path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def render_edit(recipe_path: str | Path) -> Path:
    recipe_path = Path(recipe_path)
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    name = str(recipe.get("name") or recipe_path.stem)
    segments = recipe.get("segments") or []
    if not segments:
        raise RuntimeError("Recipe has no segments")

    if recipe.get("sync") and recipe.get("music"):
        from .beats import detect_beats

        music = Path(str(recipe["music"]))
        if not music.is_absolute():
            music = ROOT / music
        if music.exists():
            beats = detect_beats(music)
            if len(beats) > 8:
                import statistics

                step = statistics.median(
                    [b - a for a, b in zip(beats, beats[1:]) if 0.15 < b - a < 1.2]
                ) or 0.0
                if step > 0:
                    cursor_snap = 0.0
                    for seg in segments:
                        want = float(seg["end"]) - float(seg["start"])
                        n = max(1, round(want / step))
                        snapped = n * step
                        seg["end"] = float(seg["start"]) + snapped
                        cursor_snap += snapped
                    recipe["_grid"] = round(step, 3)

    work = ensure_dir(ROOT / "data" / "edits" / slugify(name, 40))
    parts: list[Path] = []
    timeline: list[dict] = []
    cursor = 0.0

    for idx, seg in enumerate(segments):
        src = Path(seg["source"])
        if not src.is_absolute():
            src = ROOT / src
        if not src.exists():
            raise FileNotFoundError(f"Missing segment source: {src}")
        out = work / f"part_{idx:03d}.mp4"
        _segment(src, float(seg["start"]), float(seg["end"]), out,
                 mute=bool(seg.get("mute")), fit=str(seg.get("fit", "crop")),
                 crop=seg.get("crop"))
        dur = _probe_duration(out)
        parts.append(out)
        timeline.append({
            "start": cursor,
            "end": cursor + dur,
            "text": seg.get("text"),
            "sub": seg.get("sub"),
            "banner": seg.get("banner"),
        })
        cursor += dur

    concat_list = work / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in parts) + "\n", encoding="utf-8"
    )
    joined = work / "joined.mp4"
    _run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat_list), "-c", "copy", str(joined),
    ])

    header = str(recipe.get("header") or "").strip()
    if header:
        timeline.insert(0, {"start": 0.0, "end": cursor, "text": header,
                            "banner": True})
    ass = _build_ass(timeline, work / "cards.ass")

    out_dir = ensure_dir(settings.out_dir / "edits")
    out_path = out_dir / f"{slugify(name, 50)}.mp4"

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(joined)]
    music = recipe.get("music")
    music_path = None
    if music:
        music_path = Path(music)
        if not music_path.is_absolute():
            music_path = ROOT / music_path
        if not music_path.exists():
            music_path = None

    if music_path:
        cmd += ["-stream_loop", "-1", "-i", str(music_path)]
        bed_db = float(recipe.get("music_db", -23))
        graph = (
            f"[0:v]ass=filename='{(work / 'cards.ass').as_posix()}'[v];"
            f"[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,asplit=2[prog][key];"
            f"[1:a]volume={bed_db}dB,aresample=48000[bed];"
            f"[bed][key]sidechaincompress=threshold=0.02:ratio=9:attack=15:release=280[duck];"
            f"[prog][duck]amix=inputs=2:duration=first:dropout_transition=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[a]"
        )
        cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]"]
    else:
        graph = f"[0:v]ass=filename='{(work / 'cards.ass').as_posix()}'[v]"
        cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "0:a"]

    total = _probe_duration(joined)
    cmd += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
        "-t", f"{total:.3f}", str(out_path),
    ]
    _run(cmd)

    meta = {
        "name": name,
        "title": recipe.get("title", ""),
        "description": recipe.get("description", ""),
        "hashtags": recipe.get("hashtags", ""),
        "duration": round(_probe_duration(out_path), 2),
        "segments": len(segments),
        "music": str(music_path) if music_path else None,
        "disclosure": "",
    }
    (out_path.with_suffix(".json")).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    console.print(f"[green]Edit ready:[/green] {out_path} ({meta['duration']}s)")
    return out_path
