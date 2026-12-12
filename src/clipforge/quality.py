from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path

from .config import settings
from .db import db
from .util import ffprobe, run


def _parse(pattern: str, text: str, cast=float) -> float | None:
    matches = re.findall(pattern, text)
    return cast(matches[-1]) if matches else None


def measure(path: str | Path) -> dict:
    info = ffprobe(path)

    loud = run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        check=False,
    )
    text = (loud.stderr or "") + (loud.stdout or "")
    integrated = _parse(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", text)
    peak = _parse(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", text)

    silence = run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", "silencedetect=n=-40dB:d=1.2", "-f", "null", "-"],
        check=False,
    )
    stext = (silence.stderr or "") + (silence.stdout or "")
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?\d+(?:\.\d+)?)", stext)]

    black = run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-vf", "blackdetect=d=0.2:pix_th=0.10", "-f", "null", "-"],
        check=False,
    )
    btext = (black.stderr or "") + (black.stdout or "")
    black_spans = len(re.findall(r"black_start:", btext))

    return {
        "duration": info["duration"],
        "width": info["width"],
        "height": info["height"],
        "fps": round(info["fps"], 2),
        "has_audio": info["has_audio"],
        "lufs": integrated,
        "peak_db": peak,
        "silence_starts": starts,
        "black_spans": black_spans,
    }


def duplicate_similarity(text: str, exclude_clip_id: int | None = None) -> float:
    norm = re.sub(r"[^a-z0-9 ]", "", (text or "").lower())
    norm = re.sub(r"\s+", " ", norm).strip()[:600]
    if len(norm) < 40:
        return 0.0
    rows = db().query(
        "SELECT id, transcript_text FROM clips WHERE transcript_text IS NOT NULL AND id != ?",
        (exclude_clip_id or -1,),
    )
    best = 0.0
    for row in rows:
        other = re.sub(r"[^a-z0-9 ]", "", (row["transcript_text"] or "").lower())
        other = re.sub(r"\s+", " ", other).strip()[:600]
        if not other:
            continue
        best = max(best, SequenceMatcher(None, norm, other).ratio())
    return round(best, 3)


GENERIC_HYPE = (
    "you won't believe", "you wont believe", "wait for it", "can't believe",
    "cannot believe", "what just happened", "insane", "crazy", "epic",
    "must watch", "watch till the end", "goes wrong", "best ", "funniest",
)


def validate(
    metrics: dict,
    title: str,
    description: str,
    hashtags: str,
    transcript: str,
    exclude_clip_id: int | None = None,
    disclosure: str | None = None,
    hook: str = "",
) -> dict:
    issues: list[str] = []
    warnings: list[str] = []
    min_d = float(settings.get("render.min_duration", 12))
    max_d = float(settings.get("render.max_duration", 60))

    if not (min_d <= metrics["duration"] <= max_d):
        issues.append(f"duration {metrics['duration']:.1f}s outside {min_d:g}-{max_d:g}s")
    if (metrics["width"], metrics["height"]) != (1080, 1920):
        issues.append(f"resolution {metrics['width']}x{metrics['height']} is not 1080x1920")
    if not metrics["has_audio"]:
        issues.append("missing audio stream")
    if metrics["lufs"] is None:
        warnings.append("could not measure loudness")
    elif abs(metrics["lufs"] + 14) > 2.5:
        warnings.append(f"loudness {metrics['lufs']:.1f} LUFS (target -14)")
    if metrics["peak_db"] is not None and metrics["peak_db"] > -0.5:
        warnings.append(f"true peak {metrics['peak_db']:.1f} dBFS is hot")
    if any(s < 0.05 for s in metrics["silence_starts"]):
        warnings.append("clip opens with >1.2s of silence")
    if metrics["black_spans"] > 2:
        warnings.append(f"{metrics['black_spans']} black segments detected")

    # Paid campaigns require the disclosure; organic/growth content must not fake one.
    if disclosure is None:
        disclosure = str(settings.get("project.disclosure", "#ad"))
    if disclosure and disclosure.lower() not in (description or "").lower():
        issues.append(f"required disclosure {disclosure} missing from description")
    if len(title or "") > 60:
        issues.append("title exceeds 60 characters (mobile truncation)")
    if len(title or "") < 20:
        warnings.append("title is too vague/short to name the moment")
    if hook:
        if len(hook) > 55:
            issues.append("hook exceeds 55 characters")
        if len(hook) < 8:
            warnings.append("hook is too short to create tension")
        low_hook = hook.lower()
        if any(p in low_hook for p in GENERIC_HYPE):
            issues.append("hook uses generic hype instead of the specific moment")
    low_title = (title or "").lower()
    if any(p in low_title for p in GENERIC_HYPE):
        issues.append("title uses generic hype instead of the specific moment")
    hash_count = len([h for h in (hashtags or "").split() if h.startswith("#")])
    if hash_count < 3:
        warnings.append("fewer than 3 hashtags")
    if hash_count > 6:
        issues.append("more than 6 hashtags (keyword stuffing)")
    if (description or "").count("#") > 6:
        warnings.append("description contains more than 6 hashtags")

    sim = duplicate_similarity(transcript, exclude_clip_id)
    if sim > float(settings.get("quality.max_duplicate_similarity", 0.86)):
        issues.append(f"near-duplicate of an existing clip (similarity {sim:.2f})")

    return {
        "ok": not issues,
        "issues": issues,
        "warnings": warnings,
        "duplicate_similarity": sim,
        "metrics": metrics,
    }
