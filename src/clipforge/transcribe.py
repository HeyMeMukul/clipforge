from __future__ import annotations

from pathlib import Path

from rich.console import Console

from .config import settings
from .db import db
from .util import now_iso, write_json

console = Console()
_model = None
_window_model = None


def _build(name: str):
    from faster_whisper import WhisperModel

    console.print(
        f"[dim]Loading whisper {name} "
        f"({settings.get('whisper.device')}/{settings.get('whisper.compute_type')})...[/dim]"
    )
    return WhisperModel(
        str(name),
        device=str(settings.get("whisper.device", "cpu")),
        compute_type=str(settings.get("whisper.compute_type", "int8")),
    )


def _get_model():
    global _model
    if _model is None:
        _model = _build(str(settings.get("whisper.model", "small")))
    return _model


def _get_window_model():
    global _window_model
    if _window_model is None:
        _window_model = _build(
            str(settings.get("whisper.window_model") or settings.get("whisper.model", "small"))
        )
    return _window_model


def transcribe_window(source_path: str, start: float, end: float) -> dict:
    """Transcribe only a clip window with Whisper; timestamps are clip-local."""
    import subprocess
    import tempfile

    model = _get_window_model()
    language = settings.get("whisper.language") or None
    min_prob = float(settings.get("whisper.min_word_prob", 0.45))
    duration = max(0.5, float(end) - float(start))

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "window.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{start:.3f}", "-i", source_path,
                "-t", f"{duration:.3f}",
                "-vn", "-ac", "1", "-ar", "16000",
                str(wav),
            ],
            check=True,
        )
        segments_iter, info = model.transcribe(
            str(wav),
            language=language,
            beam_size=5,
            vad_filter=True,
            word_timestamps=True,
            condition_on_previous_text=False,
            initial_prompt=str(settings.get("whisper.window_prompt") or ""),
        )

        segments: list[dict] = []
        for seg in segments_iter:
            words = [
                {
                    "start": round(float(w.start), 3),
                    "end": round(float(w.end), 3),
                    "word": w.word,
                    "prob": round(float(w.probability), 3),
                }
                for w in (seg.words or [])
            ]
            if not words:
                continue
            # Whisper invents phrases over music; drop segments it isn't sure about.
            if sum(w["prob"] for w in words) / len(words) < min_prob:
                continue
            segments.append(
                {
                    "start": round(float(seg.start), 3),
                    "end": round(float(seg.end), 3),
                    "text": seg.text.strip(),
                    "words": words,
                }
            )

    return {
        "source_path": source_path,
        "window_start": round(float(start), 3),
        "window_end": round(float(end), 3),
        "duration": round(duration, 3),
        "language": info.language,
        "language_probability": round(float(info.language_probability), 3),
        "segments": segments,
        "parser": "whisper-window",
    }


def transcribe_file(path: str | Path, *, model_name: str | None = None) -> dict:
    """Word-level transcript for any media file (reference studies, ad-hoc assets)."""
    model = _build(str(model_name or settings.get("whisper.model", "small")))
    language = settings.get("whisper.language") or None
    segments_iter, info = model.transcribe(
        str(path),
        language=language,
        beam_size=5,
        vad_filter=True,
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    segments: list[dict] = []
    for seg in segments_iter:
        words = [
            {
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
                "word": w.word,
                "prob": round(float(w.probability), 3),
            }
            for w in (seg.words or [])
        ]
        segments.append(
            {
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": seg.text.strip(),
                "words": words,
            }
        )
    return {
        "language": info.language,
        "language_probability": round(float(info.language_probability), 3),
        "duration": round(float(info.duration), 3),
        "segments": segments,
        "parser": "whisper-file",
    }


def transcribe(source_id: str, *, force: bool = False) -> dict:
    row = db().one("SELECT * FROM sources WHERE id = ?", (source_id,))
    if not row:
        raise KeyError(f"Unknown source: {source_id}")

    out_path = Path(row["path"]).parent / "transcript.json"
    if out_path.exists() and not force:
        return write_result_from_disk(source_id, out_path)

    model = _get_model()
    language = settings.get("whisper.language") or None
    segments_iter, info = model.transcribe(
        str(row["path"]),
        language=language,
        beam_size=5,
        vad_filter=True,
        word_timestamps=True,
        condition_on_previous_text=False,
    )

    segments: list[dict] = []
    for seg in segments_iter:
        words = [
            {
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
                "word": w.word,
                "prob": round(float(w.probability), 3),
            }
            for w in (seg.words or [])
        ]
        segments.append(
            {
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": seg.text.strip(),
                "words": words,
            }
        )
        if len(segments) % 50 == 0:
            console.print(f"[dim]  ...{len(segments)} segments[/dim]")

    payload = {
        "source_id": source_id,
        "language": info.language,
        "language_probability": round(float(info.language_probability), 3),
        "duration": round(float(info.duration), 3),
        "segments": segments,
    }
    write_json(out_path, payload)

    text = " ".join(s["text"] for s in segments).strip()
    db().execute("DELETE FROM transcripts WHERE source_id = ?", (source_id,))
    db().insert(
        "transcripts",
        {
            "source_id": source_id,
            "path": str(out_path),
            "language": info.language,
            "text": text,
            "created_at": now_iso(),
        },
    )
    console.print(
        f"[green]Transcribed[/green] {len(segments)} segments, "
        f"{len(text.split())} words ({info.language})"
    )
    return payload


def write_result_from_disk(source_id: str, out_path: Path) -> dict:
    from .util import read_json

    payload = read_json(out_path, {})
    text = " ".join(s.get("text", "") for s in payload.get("segments", [])).strip()
    existing = db().one("SELECT source_id FROM transcripts WHERE source_id = ?", (source_id,))
    if not existing:
        db().insert(
            "transcripts",
            {
                "source_id": source_id,
                "path": str(out_path),
                "language": payload.get("language"),
                "text": text,
                "created_at": now_iso(),
            },
        )
    return payload
