from __future__ import annotations

import json
import re

from .db import db
from .util import now_iso, read_json, run

FILLERS = ("um", "uh", "like,", "you know", "i mean", "sort of", "kind of")
CURIOSITY_WORDS = ("why", "how", "what", "when", "who", "where", "nobody", "everyone", "secret")


def _scene_changes(path: str) -> int:
    proc = run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", path,
            "-vf", "select='gt(scene,0.30)',showinfo", "-f", "null", "-",
        ],
        check=False,
    )
    text = (proc.stderr or "") + (proc.stdout or "")
    return len(re.findall(r"pts_time:", text))


def hook_type(hook: str) -> str:
    h = (hook or "").strip().lower()
    if not h:
        return "none"
    if "?" in h:
        return "question"
    if re.search(r"\b(no|never|not|don't|stop|nobody|nothing)\b", h):
        return "negation"
    if re.search(r"\b\d", h) or re.search(
        r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|hundred|thousand|million)\b",
        h,
    ):
        return "number"
    if re.search(r"\byou\b", h):
        return "direct_address"
    if re.search(r"\b(i|my|me)\b", h):
        return "confession"
    if re.search(r"\b(why|how|what|when|who|where)\b", h):
        return "curiosity"
    if re.search(r"\b(this|that|these|those)\b", h):
        return "demonstrative"
    return "statement"


def _sentence_stats(text: str) -> tuple[int, float]:
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if not sentences:
        return 0, 0.0
    return len(sentences), round(len(text.split()) / len(sentences), 1)


def extract(clip: dict) -> dict:
    text = clip.get("transcript_text") or ""
    words = text.split()
    duration = max(float(clip.get("duration") or 0), 0.1)
    hook = clip.get("hook") or ""
    title = clip.get("title") or ""
    qc_raw = clip.get("qc")
    if isinstance(qc_raw, dict):
        qc = qc_raw
    elif isinstance(qc_raw, str) and qc_raw.lstrip().startswith("{"):
        qc = json.loads(qc_raw)
    else:
        qc = read_json(qc_raw, {}) if qc_raw else {}
    reframe = qc.get("reframe") or {}
    sentences, avg_sentence_words = _sentence_stats(text)
    first_sentence = re.split(r"(?<=[.!?])\s+", text.strip())[0] if text.strip() else ""
    fillers = sum(text.lower().count(f) for f in FILLERS)

    return {
        "duration_s": round(duration, 2),
        "words": len(words),
        "words_per_minute": round(len(words) / duration * 60, 1),
        "sentences": sentences,
        "avg_sentence_words": avg_sentence_words,
        "first_sentence_words": len(first_sentence.split()),
        "exclamations": text.count("!"),
        "questions": text.count("?"),
        "laughs": len(re.findall(r"\b(ha+ha+|lol|lmao|laughs?)\b", text, re.I)),
        "filler_ratio": round(fillers / max(len(words), 1), 3),
        "hook_chars": len(hook),
        "hook_words": len(hook.split()),
        "hook_type": hook_type(hook),
        "hook_question": "?" in hook,
        "hook_number": bool(re.search(r"\d", hook)),
        "hook_you": bool(re.search(r"\byou\b", hook, re.I)),
        "hook_negation": bool(re.search(r"\b(no|never|not|don't|stop|nobody)\b", hook, re.I)),
        "hook_curiosity": any(w in hook.lower() for w in CURIOSITY_WORDS),
        "title_chars": len(title),
        "title_question": "?" in title,
        "lufs": qc.get("metrics", {}).get("lufs"),
        "silence_starts": len(qc.get("metrics", {}).get("silence_starts") or []),
        "face_ratio": reframe.get("face_ratio", 0.0),
        "layout": reframe.get("mode", "unknown"),
        "style_label": clip.get("style_label") or "none",
        "motion_variant": bool(clip.get("motion_path")),
        "scene_changes": _scene_changes(clip["path"]) if clip.get("path") else 0,
    }


def record(clip_id: int) -> dict:
    row = db().one("SELECT * FROM clips WHERE id = ?", (clip_id,))
    if not row:
        raise KeyError(f"Unknown clip: {clip_id}")
    features = extract(dict(row))
    db().execute(
        "INSERT INTO clip_features (clip_id, features, created_at) VALUES (?,?,?) "
        "ON CONFLICT(clip_id) DO UPDATE SET features=excluded.features, created_at=excluded.created_at",
        (clip_id, json.dumps(features, ensure_ascii=False), now_iso()),
    )
    return features


def record_all() -> int:
    ids = [int(r["id"]) for r in db().query("SELECT id FROM clips")]
    for clip_id in ids:
        record(clip_id)
    return len(ids)
