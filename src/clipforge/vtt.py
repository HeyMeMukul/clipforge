from __future__ import annotations

import html
import re
from pathlib import Path

from .db import db
from .util import now_iso, write_json

# YouTube auto-caption cues carry per-word absolute timestamps inside <c> tags.
CUE_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s+-->\s+(\d{2}):(\d{2}):(\d{2})\.(\d{3})"
)
TAG_RE = re.compile(r"<(\d{2}):(\d{2}):(\d{2})\.(\d{3})><c>(.*?)</c>", re.S)
# Speaker-change arrows and non-speech cues must never reach the ranker or the captions.
NOISE_TOKEN = re.compile(r"^(?:[>»]+|\[\s*(?:music|applause|laughter|silence|\S+\s+music)\s*\])$", re.I)
TAG_RE = TAG_RE


ARROWS = re.compile(r"(?:^|\s)[>»]+\s*")
BRACKET_NOISE = re.compile(r"[\[\{][^\]\}]*[\]\}]")


def _clean_text(text: str) -> str:
    """Drop speaker arrows and non-speech cues so the ranker sees clean speech."""
    text = ARROWS.sub(" ", text)
    text = text.replace("&gt;", " ").replace("&lt;", " ")
    text = re.sub(r"[>»]{1,3}", " ", text)
    text = BRACKET_NOISE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_vtt(path: str | Path, source_id: str, duration: float | None = None) -> dict:
    raw = Path(path).read_text(encoding="utf-8", errors="ignore")
    words: list[dict] = []
    seen: set[tuple[float, str]] = set()

    def add(text: str, start: float, end: float) -> None:
        tokens = [
            t for t in text.replace("\n", " ").split()
            if t and not NOISE_TOKEN.match(t)
        ]
        if not tokens:
            return
        span = max(0.05, end - start)
        step = span / len(tokens)
        for idx, token in enumerate(tokens):
            word_start = round(start + idx * step, 3)
            word_end = round(min(end, word_start + step), 3)
            key = (word_start, token)
            if key in seen:
                continue
            seen.add(key)
            words.append(
                {
                    "start": word_start,
                    "end": max(word_end, word_start + 0.08),
                    "word": " " + html.unescape(token),
                    "prob": 0.9,
                }
            )

    lines = raw.splitlines()
    index = 0
    while index < len(lines):
        cue = CUE_RE.search(lines[index])
        if not cue:
            index += 1
            continue
        cue_start = _seconds(*cue.groups()[:4])
        cue_end = _seconds(*cue.groups()[4:])
        body: list[str] = []
        index += 1
        while index < len(lines) and not CUE_RE.search(lines[index]):
            body.append(lines[index])
            index += 1

        content_lines = [line for line in body if "<c>" in line]
        if not content_lines:
            continue
        content = " ".join(line.strip() for line in content_lines)
        tags = list(TAG_RE.finditer(content))
        if not tags:
            continue

        prefix = content[: tags[0].start()].strip()
        add(prefix, cue_start, _seconds(*tags[0].groups()[:4]))

        for idx, tag in enumerate(tags):
            tag_start = _seconds(*tag.groups()[:4])
            next_start = (
                _seconds(*tags[idx + 1].groups()[:4]) if idx + 1 < len(tags) else cue_end
            )
            word = html.unescape(TAG_RE.sub("", tag.group(5))).strip()
            add(word, tag_start, next_start)
            if idx + 1 < len(tags):
                between = content[tag.end() : tags[idx + 1].start()].strip()
                add(between, next_start, next_start)

        suffix = content[tags[-1].end() :].strip()
        add(suffix, _seconds(*tags[-1].groups()[:4]), cue_end)

    if not words:
        # Some tracks ship plain cues with no <c> word tags; spread words across each cue.
        for line in raw.splitlines():
            cue = CUE_RE.search(line)
            if not cue:
                continue
            cue_start = _seconds(*cue.groups()[:4])
            cue_end = _seconds(*cue.groups()[4:])
            add("", 0, 0)
            # gather the text lines that follow this cue
        # second pass: block-based plain parsing
        blocks = re.split(r"\n\s*\n", raw)
        for block in blocks:
            lines = block.strip().splitlines()
            if len(lines) < 2:
                continue
            cue = CUE_RE.search(lines[0])
            if not cue:
                continue
            start = _seconds(*cue.groups()[:4])
            end = _seconds(*cue.groups()[4:])
            text = " ".join(l for l in lines[1:] if not CUE_RE.search(l)).strip()
            add(html.unescape(text), start, end)

    words.sort(key=lambda w: w["start"])
    for idx in range(len(words) - 1):
        nxt = words[idx + 1]["start"]
        words[idx]["end"] = round(min(max(words[idx]["start"] + 0.12, nxt), words[idx]["start"] + 1.2), 3)

    segments: list[dict] = []
    current: list[dict] = []

    def flush() -> None:
        if not current:
            return
        segments.append(
            {
                "start": current[0]["start"],
                "end": current[-1]["end"],
                "text": _clean_text("".join(w["word"] for w in current)),
                "words": list(current),
            }
        )
        current.clear()

    for word in words:
        gap = word["start"] - current[-1]["end"] if current else 0.0
        current.append(word)
        text = "".join(w["word"] for w in current).strip()
        if len(current) >= 18 or text.endswith((".", "!", "?")) or gap > 0.9:
            flush()
    flush()

    return {
        "source_id": source_id,
        "language": "en",
        "language_probability": 1.0,
        "duration": round(duration or (words[-1]["end"] if words else 0.0), 3),
        "segments": segments,
        "parser": "youtube-vtt",
        "word_count": len(words),
    }


def transcribe_vtt(source_id: str, vtt_path: str | Path) -> dict:
    source = db().one("SELECT * FROM sources WHERE id = ?", (source_id,))
    out_path = Path(vtt_path).parent / "transcript.json"
    payload = parse_vtt(vtt_path, source_id, float(source["duration"]) if source else None)
    write_json(out_path, payload)

    if source:
        text = " ".join(seg["text"] for seg in payload["segments"]).strip()
        db().execute("DELETE FROM transcripts WHERE source_id = ?", (source_id,))
        db().insert(
            "transcripts",
            {
                "source_id": source_id,
                "path": str(out_path),
                "language": "en",
                "text": text,
                "created_at": now_iso(),
            },
        )
    return payload
