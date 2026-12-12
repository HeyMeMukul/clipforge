from __future__ import annotations

import re
from pathlib import Path

from .config import settings
from .util import ass_time, srt_time, write_json

PUNCT_BREAK = (".", "!", "?")


NON_SPEECH = re.compile(
    r"[\[\(\{]\s*(music|musique|laughter|laughs|applause|silence|blank_?audio|"
    r"snorts?|sighs?|coughs?|noise|inaudible|unintelligible|foreign|speaking)[^\]\)\}]*[\]\)\}]",
    re.I,
)


def _clean(word: str) -> str:
    """Strip caption noise: emoji, speaker arrows, and [MUSIC]-style markers."""
    word = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u266A\u266B]", "", word)
    word = NON_SPEECH.sub("", word)
    word = re.sub(r"^[>»\s]+", "", word)
    if re.fullmatch(r"[\[\(].*[\]\)]", word.strip()):
        return ""
    return (
        word.replace("\\", "/")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\n", " ")
        .strip()
    )


def _chunks(words: list[dict], max_words: int = 3, max_chars: int = 20) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    current: list[dict] = []
    for word in words:
        text = _clean(word.get("word", ""))
        if not text:
            continue
        # Whisper splits hyphenated words ("low" + "-key"); never break them apart.
        if text.startswith("-") and current:
            last = current[-1]
            current[-1] = {
                **last,
                "word": f"{last['word']}{text}",
                "end": max(last["end"], word["end"]),
            }
            continue
        gap = word["start"] - current[-1]["end"] if current else 0.0
        candidate = " ".join(_clean(w["word"]) for w in current + [word])
        should_break = bool(
            current
            and (
                len(current) >= max_words
                or len(candidate) > max_chars
                or gap > 0.7
                or _clean(current[-1]["word"]).endswith(PUNCT_BREAK)
            )
        )
        if should_break:
            chunks.append(current)
            current = [word]
        else:
            current.append(word)
    if current:
        chunks.append(current)
    return chunks


def _spans(chunks: list[list[dict]]) -> list[tuple[float, float]]:
    """Cue timings that never overlap; libass stacks overlapping cues into two lines."""
    spans: list[list[float]] = []
    for chunk in chunks:
        start = max(0.0, chunk[0]["start"])
        end = max(start + 0.25, chunk[-1]["end"] + 0.06)
        spans.append([start, end])

    for idx in range(len(spans) - 1):
        if spans[idx][1] > spans[idx + 1][0]:
            spans[idx][1] = max(spans[idx][0] + 0.12, spans[idx + 1][0] - 0.01)
    return [(s, e) for s, e in spans]


def caption_groups(
    words: list[dict], *, max_words: int = 3, max_chars: int = 18
) -> list[dict]:
    """Word groups with non-overlapping cue spans, shared by ASS and motion renders."""
    groups: list[dict] = []
    chunks = _chunks(words, max_words=max_words, max_chars=max_chars)
    for chunk, (start, end) in zip(chunks, _spans(chunks)):
        items = [
            {
                "word": _clean(word["word"]),
                "start": max(0.0, float(word["start"])),
                "end": max(float(word["start"]), float(word["end"])),
            }
            for word in chunk
            if _clean(word["word"])
        ]
        if items:
            groups.append({"start": start, "end": end, "words": items})
    return groups


def build_ass(
    words: list[dict],
    hook: str,
    out_path: Path,
    duration: float,
    caption_y: int | None = None,
) -> Path:
    font = str(settings.get("render.caption_font", "DejaVu Sans"))
    size = int(settings.get("render.caption_size", 82))
    hook_size = int(settings.get("render.hook_size", 84))
    margin = int(settings.get("render.safe_margin_bottom", 350))
    uppercase = bool(settings.get("render.caption_uppercase", True))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,1,0,1,9,4,2,60,60,{margin},1
Style: Hook,{font},{hook_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&HB0000000,-1,0,0,0,100,100,1,0,1,10,5,8,50,50,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: list[str] = []

    if hook.strip():
        lines = _wrap_hook(hook)
        if lines:
            # Frame 0 must be 100% visible immediately: no fade-in delay!
            # Keep visible for at least 5.5s so viewers have time to get hooked.
            end = min(7.0, max(4.0, duration - 0.2))
            text = r"\N".join(lines)
            events.append(
                f"Dialogue: 0,{ass_time(0)},{ass_time(end)},Hook,,0,0,0,,"
                f"{text}"
            )

    for group in caption_groups(words, max_words=3, max_chars=18):
        c_start, c_end = group["start"], group["end"]
        chunk = group["words"]
        # Active-word pop: generate a cue for each word where the active word pops with yellow highlight
        for i, target_word in enumerate(chunk):
            w_start = target_word["start"]
            w_end = target_word["end"]
            # Bound word window inside the chunk span
            span_start = max(c_start, w_start)
            span_end = min(c_end, max(w_end, span_start + 0.15))
            if span_end <= span_start:
                continue

            parts: list[str] = []
            for j, w in enumerate(chunk):
                raw = w["word"]
                if uppercase:
                    raw = raw.upper()
                if j == i:
                    # Active word: pop scale + electric yellow highlight
                    parts.append(f"{{\\c&H0000FFFF&\\fscx114\\fscy114\\t(0,70,\\fscx100\\fscy100)}}{raw}")
                else:
                    # Inactive word: clean crisp white
                    parts.append(f"{{\\c&H00FFFFFF&\\fscx100\\fscy100}}{raw}")
            body = " ".join(parts)
            pos = f"{{\\an2\\pos(540,{caption_y})}}" if caption_y else ""
            events.append(
                f"Dialogue: 0,{ass_time(span_start)},{ass_time(span_end)},Cap,,0,0,0,,"
                f"{pos}{body}"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def _wrap_hook(hook: str, max_chars: int = 19, max_lines: int = 3) -> list[str]:
    words = hook.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    return [line.upper() for line in lines]


def build_srt(words: list[dict], out_path: Path) -> Path:
    lines: list[str] = []
    chunks = _chunks(words, max_words=4, max_chars=26)
    for idx, (chunk, (start, end)) in enumerate(zip(chunks, _spans(chunks)), start=1):
        text = " ".join(_clean(w["word"]) for w in chunk)
        lines.append(f"{idx}\n{srt_time(start)} --> {srt_time(end)}\n{text}\n")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def build_metadata_file(words: list[dict], out_path: Path) -> Path:
    return write_json(out_path, words)
