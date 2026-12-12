"""Measure a reference video and turn its *form* into a reusable style profile.

This is the free, local half of HyperFrames' reverse-any-video workflow:

    probe -> cuts -> events/sound -> transcript -> contact sheet -> palette
          -> caption-band motion -> bounded render recipe

It intentionally does not rebuild the reference frame for frame. The output is
a style DNA that ClipForge can apply to *our own licensed campaign footage*:
pacing, hook shape, caption scale, palette, motion accents. The reference's
script, footage, voice, music and creator identity stay out of the pipeline.
"""

from __future__ import annotations

import json
import re
import statistics
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from rich.console import Console

from . import hyperframes
from .config import ROOT, settings
from .llm import LLM
from .styles import _bounded_recipe, _readable_accent, ref_dir, summary, validate
from .util import ensure_dir, ffprobe, now_iso, read_json, run, slugify, write_json

console = Console()

POWER_WORDS = {
    "never", "no", "nobody", "nothing", "secret", "insane", "crazy", "free",
    "worst", "best", "why", "how", "stop", "everyone", "album", "million",
}


def _is_url(source: str) -> bool:
    return source.startswith(("http://", "https://"))


def _fetch(source: str, label: str) -> tuple[Path, str | None]:
    if not _is_url(source):
        path = Path(source).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(path)
        return path, None
    from .ingest import _download

    dest = ensure_dir(ref_dir(label))
    existing = sorted(dest.glob("source.*"))
    for candidate in existing:
        if candidate.suffix not in {".part", ".ytdl"}:
            return candidate, source
    return _download(source, dest), source


def _probe(path: Path) -> tuple[dict, dict]:
    """Return (normalised metrics, raw probe evidence)."""
    if hyperframes.available():
        try:
            raw = hyperframes.probe(path)
            info = {
                "width": int(raw.get("width") or 0),
                "height": int(raw.get("height") or 0),
                "fps": float(raw.get("fps") or 0),
                "duration_s": round(float(raw.get("duration") or 0), 3),
                "frames": int(raw.get("frames") or 0),
                "has_audio": bool(raw.get("audio")),
                "codec": raw.get("codec"),
                "canvas_note": (raw.get("canvas") or {}).get("note"),
            }
            return info, raw
        except Exception as exc:  # noqa: BLE001 - fall back to ffprobe
            console.print(f"[yellow]HyperFrames probe failed, using ffprobe:[/yellow] {exc}")
    info = ffprobe(path)
    info["duration_s"] = round(float(info.pop("duration")), 3)
    return info, info


def _fallback_cuts(path: Path, duration: float) -> dict:
    proc = run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
            "-vf", "select='gt(scene,0.30)',showinfo", "-f", "null", "-",
        ],
        check=False,
    )
    text = (proc.stderr or "") + (proc.stdout or "")
    times = sorted({round(float(t), 3) for t in re.findall(r"pts_time:\s*([0-9.]+)", text)})
    cuts = [{"t": t} for t in times if 0 < t < duration]
    bounds = [0.0] + [c["t"] for c in cuts] + [round(duration, 3)]
    shots = [
        {"start": bounds[i], "end": bounds[i + 1], "seconds": round(bounds[i + 1] - bounds[i], 3)}
        for i in range(len(bounds) - 1)
    ]
    return {"cuts": cuts, "shots": shots, "fallback": "ffmpeg-scene"}


def _cut_metrics(path: Path, duration: float) -> tuple[dict, dict]:
    # Refs longer than 5 minutes: read the first 3 minutes, which is where the
    # format is established, instead of scanning a two-hour file.
    window = 180.0 if duration > 300 else duration
    if hyperframes.available():
        try:
            raw = hyperframes.cuts(path, end=window if duration > 300 else None)
            raw["analyzed_window_s"] = round(window, 1)
            return raw, raw
        except Exception as exc:  # noqa: BLE001
            console.print(f"[yellow]HyperFrames cuts failed, using scene detect:[/yellow] {exc}")
    raw = _fallback_cuts(path, window)
    raw["analyzed_window_s"] = round(window, 1)
    return raw, raw


def _event_metrics(path: Path, duration: float) -> tuple[dict, dict]:
    """Sound and on-screen change events, capped to the first 90 s of long refs."""
    if not hyperframes.available():
        return {"sound": {}, "counts": {}, "analyzed_window_s": 0}, {}
    end = min(duration, 90.0) if duration > 120 else None
    try:
        raw = hyperframes.events(path, start=0, end=end)
        return raw, raw
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]HyperFrames events skipped:[/yellow] {exc}")
        return {"sound": {}, "counts": {}, "analyzed_window_s": 0}, {}


def _palette(path: Path) -> dict:
    """Dominant colours from evenly-spaced frames, with likely accent colours."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        step = max(0.5, _safe_duration(path) / 12)
        proc = run(
            [
                "ffmpeg", "-v", "error", "-y", "-i", str(path),
                "-vf", f"fps=1/{step:.3f},scale=270:480",
                "-q:v", "3", str(tmp_dir / "f_%03d.jpg"),
            ],
            check=False,
        )
        frames = sorted(tmp_dir.glob("f_*.jpg"))
        pixels: list[np.ndarray] = []
        for frame in frames:
            img = cv2.imread(str(frame))
            if img is None:
                continue
            pixels.append(img.reshape(-1, 3).astype(np.float32))
        if not pixels:
            return {"dominant": [], "accents": []}

    data = np.concatenate(pixels, axis=0)
    if len(data) > 120_000:
        idx = np.linspace(0, len(data) - 1, 120_000).astype(int)
        data = data[idx]
    cv2.setRNGSeed(7)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centers = cv2.kmeans(data, 5, None, criteria, 6, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=len(centers))
    ranked = sorted(
        zip(counts.tolist(), centers.tolist()), key=lambda item: item[0], reverse=True
    )
    dominant: list[str] = []
    accents: list[str] = []
    for count, (b, g, r) in ranked:
        if count / max(counts.sum(), 1) < 0.02:
            continue
        hex_value = f"#{int(r):02X}{int(g):02X}{int(b):02X}"
        dominant.append(hex_value)
        luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
        sat = max(r, g, b) - min(r, g, b)
        if 45 <= luma <= 225 and sat >= 55:
            accents.append(hex_value)
    return {"dominant": dominant[:5], "accents": accents[:3]}


def _safe_duration(path: Path) -> float:
    try:
        return max(0.5, float(ffprobe(path)["duration"]))
    except Exception:  # noqa: BLE001
        return 10.0


def _band_activity(path: Path, duration: float) -> dict:
    """How much the caption band moves versus the middle of the frame.

    Burned-in captions change 2-4 times a second in the lower band. Footage
    motion exists everywhere. A high bottom/middle ratio is evidence of a
    caption band, not proof; the DNA labels it as a hypothesis.
    """
    limit = min(duration, 120.0)
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(path), "-t", f"{limit:.3f}",
            "-vf", "fps=4,scale=270:480,format=gray", "-f", "rawvideo", "-",
        ],
        capture_output=True,
        check=False,
    )
    frame_size = 270 * 480
    raw = proc.stdout or b""
    count = len(raw) // frame_size
    if count < 3:
        return {"available": False}

    frames = np.frombuffer(raw[: count * frame_size], dtype=np.uint8).reshape(count, 480, 270)
    top = frames[:, int(480 * 0.02) : int(480 * 0.20), :].astype(np.int16)
    mid = frames[:, int(480 * 0.35) : int(480 * 0.65), :].astype(np.int16)
    bottom = frames[:, int(480 * 0.68) : int(480 * 0.95), :].astype(np.int16)

    def stats(band: np.ndarray) -> tuple[float, float]:
        diffs = np.abs(np.diff(band, axis=0)).mean(axis=(1, 2))
        change_rate = float((diffs > 6).mean()) if diffs.size else 0.0
        return round(float(diffs.mean()), 2), round(change_rate, 3)

    top_diff, top_rate = stats(top)
    mid_diff, mid_rate = stats(mid)
    bottom_diff, bottom_rate = stats(bottom)
    ratio = round(bottom_diff / mid_diff, 2) if mid_diff > 0.01 else 0.0
    return {
        "available": True,
        "fps": 4,
        "window_s": round(limit, 1),
        "top": {"mean_diff": top_diff, "change_rate": top_rate},
        "middle": {"mean_diff": mid_diff, "change_rate": mid_rate},
        "bottom": {"mean_diff": bottom_diff, "change_rate": bottom_rate},
        "bottom_vs_middle": ratio,
        "caption_band_hypothesis": bool(ratio >= 1.35 and bottom_rate >= 0.25),
    }


def _contact_sheets(path: Path, duration: float, out_dir: Path) -> dict:
    out: dict[str, str] = {}
    step = max(duration / 12, 0.25)
    sheet = out_dir / "sheet.jpg"
    run(
        [
            "ffmpeg", "-v", "error", "-y", "-i", str(path),
            "-vf",
            f"fps=1/{step:.3f},scale=270:480:force_original_aspect_ratio=decrease,"
            "pad=270:480:(ow-iw)/2:(oh-ih)/2:black,tile=4x3",
            "-frames:v", "1", str(sheet),
        ],
        check=False,
    )
    if sheet.exists():
        out["sheet"] = str(sheet)

    hook_strip = out_dir / "hook_strip.jpg"
    run(
        [
            "ffmpeg", "-v", "error", "-y", "-ss", "0", "-t", "3", "-i", str(path),
            "-vf",
            "fps=4,scale=270:480:force_original_aspect_ratio=decrease,"
            "pad=270:480:(ow-iw)/2:(oh-ih)/2:black,tile=4x3",
            "-frames:v", "1", str(hook_strip),
        ],
        check=False,
    )
    if hook_strip.exists():
        out["hook_strip"] = str(hook_strip)
    return out


def _transcript(
    path: Path, *, enabled: bool, dest: Path, force: bool = False
) -> tuple[dict, dict]:
    cached = dest / "transcript.json"
    if cached.exists() and not force:
        payload = read_json(cached, {}) or {}
        if payload.get("segments"):
            return payload, {"engine": "cached", "language": payload.get("language")}
    if not enabled:
        return {}, {"skipped": True}
    try:
        from .transcribe import transcribe_file

        console.print("[dim]Transcribing reference...[/dim]")
        payload = transcribe_file(path)
        write_json(cached, payload)
        return payload, {"engine": "faster-whisper", "language": payload.get("language")}
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]Reference transcription skipped:[/yellow] {exc}")
        return {}, {"error": str(exc)[:300]}


def _text_metrics(transcript: dict, duration: float) -> dict:
    segments = transcript.get("segments") or []
    text = " ".join(str(seg.get("text", "")) for seg in segments).strip()
    words = text.split()
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    first_sentence = sentences[0] if sentences else ""
    first_words = " ".join(words[:14])
    return {
        "language": transcript.get("language"),
        "words": len(words),
        "words_per_minute": round(len(words) / max(duration, 0.1) * 60, 1),
        "sentences": len(sentences),
        "avg_sentence_words": round(len(words) / max(len(sentences), 1), 1),
        "questions": text.count("?"),
        "exclamations": text.count("!"),
        "first_sentence": first_sentence[:200],
        "first_14_words": first_words[:200],
        "excerpt": text[:1400],
        "transcript_words": [
            {
                "start": word["start"],
                "end": word["end"],
                "word": word["word"],
            }
            for seg in segments
            for word in (seg.get("words") or [])
        ][:400],
    }


def _format_metrics(probe: dict, cuts: dict, transcript: dict) -> dict:
    duration = float(probe.get("duration_s") or 0)
    window = float(cuts.get("analyzed_window_s") or duration)
    shots = [s for s in (cuts.get("shots") or []) if float(s.get("seconds", 0)) > 0.04]
    cut_times = [float(c["t"]) for c in (cuts.get("cuts") or [])]
    shot_seconds = [float(s["seconds"]) for s in shots]
    median_shot = round(statistics.median(shot_seconds), 2) if shot_seconds else duration
    cut_count = len(cut_times)
    first_3 = len([t for t in cut_times if 0.0 < t <= 3.0])
    first_5 = len([t for t in cut_times if 0.0 < t <= 5.0])
    if median_shot < 1.1:
        pacing = "fast"
    elif median_shot < 2.4:
        pacing = "medium"
    else:
        pacing = "slow"
    height = int(probe.get("height") or 0)
    width = int(probe.get("width") or 0)
    aspect = "9:16" if height > width else "16:9" if width > height else "1:1"
    return {
        "aspect": aspect,
        "duration_s": round(duration, 2),
        "analyzed_window_s": round(window, 1),
        "shots": len(shots),
        "cuts": cut_count,
        "cuts_per_10s": round(cut_count / max(window, 0.1) * 10, 2),
        "median_shot_s": median_shot,
        "shortest_shot_s": round(min(shot_seconds), 2) if shot_seconds else None,
        "longest_shot_s": round(max(shot_seconds), 2) if shot_seconds else None,
        "first_3s": (
            "single take, no cut"
            if first_3 == 0
            else f"{first_3} cut{'s' if first_3 != 1 else ''} in the first 3s"
        ),
        "first_5s_cuts": first_5,
        "pacing": pacing,
        "shot_list": [
            {"start": round(float(s["start"]), 2), "end": round(float(s["end"]), 2)}
            for s in shots[:40]
        ],
        "words_per_minute": _text_metrics(transcript, duration)["words_per_minute"],
    }


def _audio_metrics(events: dict, duration: float) -> dict:
    sound = events.get("sound") or {}
    raw_onsets = sound.get("onsets")
    onset_count = len(raw_onsets) if isinstance(raw_onsets, list) else int(raw_onsets or 0)
    raw_strong = sound.get("strong_onsets")
    strong_count = len(raw_strong) if isinstance(raw_strong, list) else int(raw_strong or 0)
    return {
        "bpm": sound.get("bpm"),
        "beats": sound.get("beats"),
        "onsets": onset_count,
        "onsets_per_10s": round(onset_count / max(duration, 0.1) * 10, 2),
        "strong_onsets": strong_count,
        "strong_onsets_per_10s": round(strong_count / max(duration, 0.1) * 10, 2),
        "events_analyzed_s": events.get("analyzed_window_s") or duration,
    }


def _hook_reading(transcript_metrics: dict) -> str:
    first = (transcript_metrics.get("first_sentence") or "").strip()
    if not first:
        return "unknown (no transcript)"
    lower = first.lower()
    if first.endswith("?"):
        return "question hook"
    if re.search(r"\b(no|never|not|nobody|nothing|stop)\b", lower):
        return "negation hook"
    if re.search(r"\d", first):
        return "number hook"
    if re.search(r"\b(you|your|you're)\b", lower):
        return "direct-address hook"
    if re.search(r"\b(i|my|me)\b", lower):
        return "first-person confession hook"
    if any(word in lower for word in POWER_WORDS):
        return "stakes / power-word hook"
    return "statement hook"


def _heuristic_recipe(metrics: dict) -> dict:
    fmt = metrics["format"]
    duration = float(fmt.get("duration_s") or 30)
    accents = [
        colour
        for colour in (metrics["visual"].get("palette", {}).get("accents") or [])
        if _readable_accent(colour)
    ]
    return {
        "max_duration_s": round(min(60, max(12, duration)), 1),
        "min_duration_s": round(min(30, max(8, duration * 0.55)), 1),
        "caption_size": 78,
        "hook_size": 88,
        "caption_uppercase": True,
        "reframe": "auto",
        "motion": {
            "accent": accents[0] if accents else "#FFE600",
            "hook_animation": "pop",
            "progress_bar": True,
            "words_per_group": 3,
        },
    }


def _llm_analysis(metrics: dict) -> tuple[dict, dict, dict]:
    prompt = (ROOT / "prompts" / "video_dna.md").read_text(encoding="utf-8")
    payload = {
        "measurements": {
            "source": metrics["source"],
            "format": metrics["format"],
            "audio": metrics["audio"],
            "text": {
                key: metrics["text"].get(key)
                for key in (
                    "language", "words", "words_per_minute", "sentences",
                    "avg_sentence_words", "questions", "exclamations",
                    "first_sentence", "first_14_words", "excerpt",
                )
            },
            "visual": metrics["visual"],
        },
        "rules": (
            "These measurements are facts. Do not invent visual details that are not "
            "in them. Put every unmeasured visual claim in hypotheses/unknowns."
        ),
    }
    try:
        result = LLM(settings).json(
            prompt, json.dumps(payload, ensure_ascii=False), kind="video_dna"
        )
        return (
            result.get("analysis") or {},
            result.get("recipe") or {},
            {"engine": "agent", "confidence": result.get("confidence")},
        )
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]Style analysis fell back to heuristics:[/yellow] {exc}")
        return {}, {}, {"engine": "heuristics", "error": str(exc)[:300]}


def _notes(dna: dict) -> str:
    analysis = dna.get("analysis") or {}
    fmt = dna.get("format") or {}
    lines = [
        f"# Reference study: {dna['label']}",
        "",
        f"- Source: {dna['source'].get('url') or dna['source'].get('path')}",
        f"- Length: {dna['source'].get('duration_s')}s, "
        f"{dna['source'].get('width')}x{dna['source'].get('height')} @ {dna['source'].get('fps')}fps",
        f"- Shots: {fmt.get('shots')} ({fmt.get('cuts_per_10s')} cuts / 10s, "
        f"median {fmt.get('median_shot_s')}s, {fmt.get('pacing')})",
        f"- Opening: {fmt.get('first_3s')}",
        f"- Speech: {dna['text'].get('words')} words, "
        f"{dna['text'].get('words_per_minute')} wpm",
        "",
        "## Style read",
        "",
        f"- Hook: {analysis.get('hook_archetype', 'unknown')}",
        f"- Opening move: {analysis.get('opening_move', 'unknown')}",
        f"- Caption hypothesis: {analysis.get('caption_style_guess', 'unknown')}",
        f"- Layout hypothesis: {analysis.get('layout_guess', 'unknown')}",
        f"- Retention devices: {', '.join(analysis.get('retention_devices') or []) or 'unknown'}",
        f"- Confidence: {analysis.get('confidence', 'unknown')}",
        "",
        "## Recipe applied with `--style`",
        "",
        "```json",
        json.dumps(dna.get("recipe"), indent=2, ensure_ascii=False),
        "```",
        "",
        "## Boundaries",
        "",
        "Copy the *form*, never the content. Do not reuse this video's footage, audio,",
        "script, jokes, voice, or creator identity, and do not reupload the file. Make an",
        "original clip from licensed campaign footage.",
        "",
        "## Artifacts",
        "",
        *[f"- {name}: {path}" for name, path in (dna.get("artifacts") or {}).items()],
        "",
        "## Unknowns",
        "",
        *[f"- {item}" for item in (analysis.get("unknowns") or ["not measured"])],
        "",
    ]
    return "\n".join(lines)


def study(
    source: str,
    label: str,
    *,
    transcript: bool = True,
    force: bool = False,
) -> dict:
    label = slugify(label or Path(source).stem, 40)
    dest = ensure_dir(ref_dir(label))
    dna_path = dest / "style_dna.json"
    if dna_path.exists() and not force:
        console.print(f"[yellow]Already studied:[/yellow] {dna_path} (use --force to redo)")
        return read_json(dna_path, {})

    path, url = _fetch(source, label)
    console.print(f"[dim]Reference: {path}[/dim]")
    probe, probe_raw = _probe(path)
    duration = float(probe.get("duration_s") or 0)
    if duration <= 1:
        raise RuntimeError("Reference is too short to measure.")
    cuts_raw, cuts_evidence = _cut_metrics(path, duration)
    events_raw, events_evidence = _event_metrics(path, duration)
    tr, tr_evidence = _transcript(path, enabled=transcript, dest=dest, force=force)
    text = _text_metrics(tr, duration)
    visual = {
        "palette": _palette(path),
        "caption_band": _band_activity(path, duration),
        "look": {},
    }
    if hyperframes.available():
        try:
            visual["look"] = hyperframes.look(path, fps=1)
        except Exception:  # noqa: BLE001
            pass

    metrics = {
        "source": {
            "label": label,
            "url": url,
            "path": str(path),
            "duration_s": round(duration, 3),
            "width": probe.get("width"),
            "height": probe.get("height"),
            "fps": probe.get("fps"),
            "codec": probe.get("codec"),
        },
        "format": _format_metrics(probe, cuts_raw, tr),
        "audio": _audio_metrics(events_raw, duration),
        "text": text,
        "visual": visual,
        "evidence": {
            "probe": probe_raw,
            "cuts": cuts_evidence,
            "events": events_evidence,
            "transcript": tr_evidence,
        },
    }
    metrics["format"]["cut_times"] = [
        round(float(c["t"]), 3) for c in (cuts_raw.get("cuts") or [])[:80]
    ]

    analysis, llm_recipe, engine = _llm_analysis(metrics)
    analysis.setdefault("hook_archetype", _hook_reading(text))
    analysis.setdefault("opening_move", metrics["format"].get("first_3s"))
    analysis.setdefault("caption_style_guess", "unknown")
    analysis.setdefault("layout_guess", "unknown")
    analysis["engine"] = engine.get("engine")
    if engine.get("confidence") is not None:
        analysis["confidence"] = engine.get("confidence")

    recipe = _bounded_recipe(llm_recipe) if llm_recipe else _heuristic_recipe(metrics)
    if not recipe:
        recipe = _heuristic_recipe(metrics)

    artifacts = _contact_sheets(path, duration, dest)
    dna = {
        "label": label,
        "created_at": now_iso(),
        "source": metrics["source"],
        "format": metrics["format"],
        "audio": metrics["audio"],
        "text": {
            key: value for key, value in metrics["text"].items() if key != "transcript_words"
        },
        "visual": metrics["visual"],
        "analysis": analysis,
        "recipe": recipe,
        "artifacts": artifacts,
        "evidence": metrics["evidence"],
        "boundaries": {
            "copy": ["pacing", "shot rhythm", "hook shape", "caption scale", "palette", "motion accents"],
            "never": [
                "the reference's footage or audio",
                "its script, jokes, or voice",
                "its creator identity or likeness",
                "a reupload of the file",
                "its title or caption text verbatim",
            ],
        },
    }
    issues = validate(dna)
    if issues:
        raise RuntimeError("Style DNA invalid: " + "; ".join(issues))
    write_json(dna_path, dna)
    write_json(dest / "timeline.json", metrics)
    (dest / "study.md").write_text(_notes(dna), encoding="utf-8")
    console.print(summary(dna))
    console.print(f"[green]Saved:[/green] {dna_path}")
    console.print(f"[dim]Sheet: {artifacts.get('sheet')}  Notes: {dest / 'study.md'}[/dim]")
    return dna
