from __future__ import annotations

"""Stack edit: editorial footage on top, streamer facecam on the bottom.

The format that carries streamer edits: the face reacts the whole way through
while the top half does the storytelling, and the music never stops.

Recipe (JSON):
{
  "name": "speed_gta_stack",
  "layout": "stack",
  "top_height": 1080,          # px of the 1920 canvas used by the edit
  "facecam": {
      "source": "data/sources/.../source.mp4",
      "start": 219.0,
      "crop": "620:560:620:220" # optional crop before scaling
  },
  "music": "assets/music/gta6_bed.m4a",
  "music_db": -17,
  "segments": [ {source, start, end, text?}, ... ]   # the top track
}
"""

import json
import subprocess
from pathlib import Path

from rich.console import Console

from .config import ROOT, settings
from .edit import _ass_time, _build_ass, _probe_duration, _run
from .util import ensure_dir, slugify

console = Console()

W, H, FPS = 1080, 1920, 30


def _fit_filter(height: int, crop: str | None, fit: str) -> str:
    pre = f"crop={crop}," if crop else ""
    if fit == "blur":
        return (
            f"{pre}split=2[bg][fg];"
            f"[bg]scale={W}:{height}:force_original_aspect_ratio=increase,"
            f"crop={W}:{height},gblur=sigma=32[b];"
            f"[fg]scale={W}:-2[f];"
            f"[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={FPS}"
        )
    return (
        f"{pre}scale={W}:{height}:force_original_aspect_ratio=increase,"
        f"crop={W}:{height},setsar=1,fps={FPS}"
    )


def _top_segment(src: Path, start: float, end: float, out: Path, height: int,
                 crop: str | None = None, fit: str = "crop") -> None:
    dur = max(0.3, end - start)
    vf = _fit_filter(height, crop, fit)
    _run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
        "-vf", vf, "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        str(out),
    ])


def _facecam(src: Path, start: float, dur: float, out: Path, height: int,
             crop: str | None, fit: str = "crop") -> None:
    vf = _fit_filter(height, crop, fit)
    _run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
        "-vf", vf,
        "-af", "aresample=48000,loudnorm=I=-15:TP=-1.5:LRA=9",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        str(out),
    ])


def render_stack_edit(recipe_path: str | Path) -> Path:
    recipe_path = Path(recipe_path)
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    name = str(recipe.get("name") or recipe_path.stem)
    segments = recipe.get("segments") or []
    if not segments:
        raise RuntimeError("Recipe has no segments")

    top_h = int(recipe.get("top_height", 1080))
    bottom_h = H - top_h
    work = ensure_dir(ROOT / "data" / "edits" / slugify(name, 40))

    # --- top track -------------------------------------------------------
    parts: list[Path] = []
    timeline: list[dict] = []
    cursor = 0.0
    for idx, seg in enumerate(segments):
        src = Path(seg["source"])
        if not src.is_absolute():
            src = ROOT / src
        out = work / f"top_{idx:03d}.mp4"
        _top_segment(src, float(seg["start"]), float(seg["end"]), out, top_h,
                     seg.get("crop"), str(seg.get("fit", "crop")))
        dur = _probe_duration(out)
        parts.append(out)
        timeline.append({"start": cursor, "end": cursor + dur,
                         "text": seg.get("text"), "sub": seg.get("sub"),
                         "banner": seg.get("banner")})
        cursor += dur
    total = cursor

    concat = work / "top_concat.txt"
    concat.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts) + "\n",
                      encoding="utf-8")
    top = work / "top.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
          "-i", str(concat), "-c", "copy", str(top)])

    # --- facecam strip ---------------------------------------------------
    fc = recipe.get("facecam") or {}
    fc_src = Path(str(fc.get("source", "")))
    if not fc_src.is_absolute():
        fc_src = ROOT / fc_src
    if not fc_src.exists():
        raise FileNotFoundError(f"Missing facecam source: {fc_src}")
    bottom = work / "facecam.mp4"
    windows = fc.get("windows")
    if windows:
        # The facecam can hard-cut (e.g. calm build-up -> celebration at the end).
        pieces: list[Path] = []
        for i, win in enumerate(windows):
            piece = work / f"face_{i:02d}.mp4"
            _facecam(fc_src, float(win["start"]), float(win["dur"]), piece,
                     bottom_h, win.get("crop", fc.get("crop")),
                     str(win.get("fit", fc.get("fit", "crop"))))
            pieces.append(piece)
        lst = work / "face_concat.txt"
        lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in pieces) + "\n",
                       encoding="utf-8")
        _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
              "-i", str(lst), "-c", "copy", str(bottom)])
    else:
        _facecam(fc_src, float(fc.get("start", 0.0)), total, bottom, bottom_h,
                 fc.get("crop"), str(fc.get("fit", "crop")))

    header = str(recipe.get("header") or "").strip()
    if header:
        timeline.insert(0, {"start": 0.0, "end": total, "text": header,
                            "banner": True})

    ass = _build_ass(timeline, work / "cards.ass",
                    card_y=int(recipe.get("card_y", top_h - 90)),
                    sub_y=int(recipe.get("sub_y", top_h - 10)),
                    card_size=int(recipe.get("card_size", 104)),
                    sub_size=int(recipe.get("sub_size", 64)))

    out_dir = ensure_dir(settings.out_dir / "edits")
    out_path = out_dir / f"{slugify(name, 50)}.mp4"

    music = recipe.get("music")
    music_path = None
    if music:
        music_path = Path(music)
        if not music_path.is_absolute():
            music_path = ROOT / music_path
        if not music_path.exists():
            music_path = None

    bed_db = float(recipe.get("music_db", -18))
    graph = (
        f"[0:v]ass=filename='{(work / 'cards.ass').as_posix()}'[topv];"
        f"[1:v]scale={W}:{bottom_h}[botv];"
        f"[topv][botv]vstack=inputs=2[v];"
    )
    graph += "[1:a]asplit=2[voice][key];" if music_path else "[1:a]anull[voice];"
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(top), "-i", str(bottom)]

    if music_path:
        cmd += ["-stream_loop", "-1", "-i", str(music_path)]
        graph += (
            f"[2:a]volume={bed_db}dB,aresample=48000[bed];"
            f"[bed][key]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=300[duck];"
            f"[voice][duck]amix=inputs=2:duration=first:dropout_transition=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[a]"
        )
    else:
        graph += "[voice]loudnorm=I=-14:TP=-1.5:LRA=11[a]"

    cmd += [
        "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
        "-t", f"{total:.3f}", str(out_path),
    ]
    _run(cmd)

    meta = {
        "name": name, "layout": "stack",
        "title": recipe.get("title", ""),
        "description": recipe.get("description", ""),
        "hashtags": recipe.get("hashtags", ""),
        "duration": round(_probe_duration(out_path), 2),
        "segments": len(segments),
        "music": str(music_path) if music_path else None,
        "disclosure": "",
    }
    (out_path.with_suffix(".json")).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    console.print(f"[green]Stack edit:[/green] {out_path} ({meta['duration']}s)")
    return out_path
