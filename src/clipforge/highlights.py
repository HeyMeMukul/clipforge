from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
from rich.console import Console

from .config import ROOT, settings
from .db import db
from .llm import LLM
from .util import now_iso, read_json

console = Console()

LAUGH_RE = re.compile(r"\b(ha+ha+|lol|lmao|laughs?|chuckles?|giggles?)\b", re.I)
EMOTION_WORDS = {
    "insane", "crazy", "unbelievable", "what", "no way", "holy", "damn", "wow",
    "shocked", "scared", "terrified", "amazing", "terrible", "hate", "love",
    "secret", "never", "always", "everyone", "nobody", "actually", "literally",
    # Streamer, gaming & viral vocabulary
    "suii", "deadass", "omg", "wtf", "bro", "bhai", "op", "khatam", "caught",
    "aimbot", "hacker", "clutch", "glitch", "busted", "bruh", "cap", "sheesh",
    "rage", "crying", "rip", "gg", "shut up", "no shot", "lock in", "cooked",
    "cheater", "bhenchod", "behenchod", "are yaar", "gaya", "chat", "cops", "police",
}
FILLER_STARTS = ("so ", "and ", "but ", "um", "uh", "you know", "like ", "i mean")


def _energy_envelope(path: str | Path, sr: int = 8000, hop: float = 0.5) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr),
         "-f", "s16le", "-"],
        capture_output=True,
        check=False,
    )
    raw = proc.stdout
    if not raw:
        return np.zeros(1, dtype=np.float32)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    win = max(1, int(sr * hop))
    usable = (len(arr) // win) * win
    if usable == 0:
        return np.zeros(1, dtype=np.float32)
    frames = arr[:usable].reshape(-1, win)
    return np.sqrt(np.mean(frames**2, axis=1)).astype(np.float32)


def _window_energy(env: np.ndarray, start: float, end: float, hop: float = 0.5) -> tuple[float, float]:
    a = max(0, int(start / hop))
    b = min(len(env), max(a + 1, int(end / hop)))
    chunk = env[a:b]
    if chunk.size == 0:
        return 0.0, 0.0
    return float(chunk.mean()), float(np.percentile(chunk, 95))


def _normalise(values: list[float]) -> list[float]:
    lo, hi = min(values), max(values)
    if hi - lo < 1e-9:
        return [0.5 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


def _build_windows(
    segments: list[dict],
    duration: float,
    target: float,
    min_d: float,
    max_d: float,
) -> list[dict]:
    windows: list[dict] = []
    for i, seg in enumerate(segments):
        start = max(0.0, float(seg["start"]) - 0.12)
        end = None
        last = i
        for j in range(i, len(segments)):
            last = j
            if float(segments[j]["end"]) - start >= target:
                end = float(segments[j]["end"]) + 0.25
                break
        if end is None:
            end = min(duration, start + target)
        if end - start < min_d:
            continue
        if end - start > max_d:
            end = start + max_d
        text = " ".join(s["text"] for s in segments[i : last + 1]).strip()
        if len(text.split()) < 8:
            continue
        windows.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "text": text,
                "first": segments[i]["text"],
            }
        )
    return windows


def _text_for_window(segments: list[dict], start: float, end: float) -> str:
    parts = [
        str(seg.get("text", "")).strip()
        for seg in segments
        if float(seg.get("end", 0)) > start and float(seg.get("start", 0)) < end
    ]
    return " ".join(p for p in parts if p).strip()


def _peak_windows(
    env: np.ndarray, duration: float, target: float, max_n: int = 12
) -> list[dict]:
    """Windows centred on audio spikes. Gaming payoffs are often visual, not narrated."""
    if env.size < 5 or duration < 5:
        return []
    smooth = np.convolve(env, np.ones(3) / 3, mode="same")
    threshold = float(np.percentile(smooth, 90))
    peaks: list[float] = []
    for i in range(1, len(smooth) - 1):
        if smooth[i] < threshold:
            continue
        if smooth[i] >= smooth[i - 1] and smooth[i] >= smooth[i + 1]:
            t = i * 0.5
            if not peaks or t - peaks[-1] >= 6.0:
                peaks.append(t)
    windows: list[dict] = []
    for t in peaks[:max_n]:
        start = max(0.0, t - 2.0)
        end = min(duration, start + target)
        if end - start < 8.0:
            start = max(0.0, end - target)
        windows.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "text": "",
                "first": "",
                "peak": round(t, 2),
            }
        )
    return windows


def _dedupe(windows: list[dict]) -> list[dict]:
    kept: list[dict] = []
    for win in sorted(windows, key=lambda w: w["heuristic"], reverse=True):
        overlap = False
        for other in kept:
            inter = min(win["end"], other["end"]) - max(win["start"], other["start"])
            union = max(win["end"], other["end"]) - min(win["start"], other["start"])
            if union > 0 and inter / union > 0.5:
                overlap = True
                break
        if not overlap:
            kept.append(win)
    return kept


def _heuristic(windows: list[dict], env: np.ndarray, gaming: bool = False) -> None:
    stats = []
    for win in windows:
        dur = win["end"] - win["start"]
        words = len(win["text"].split())
        rate = words / max(dur, 1)
        energy_mean, energy_peak = _window_energy(env, win["start"], win["end"])
        contrast = max(0.0, energy_peak - energy_mean)
        text = win["text"]
        emot = (
            text.count("!")
            + text.count("?")
            + len(LAUGH_RE.findall(text)) * 2
            + sum(1 for w in EMOTION_WORDS if w in text.lower())
        ) / max(len(text) / 100, 1)
        first = win["first"].strip().lower()
        complete = 0.0 if first.startswith(FILLER_STARTS) or (first[:1].islower()) else 1.0
        stats.append((rate, energy_mean, energy_peak, contrast, emot, complete))

    if not stats:
        return
    cols = list(zip(*stats))
    norm = [_normalise(list(c)) for c in cols]
    for idx, win in enumerate(windows):
        rate, em, ep, cont, emot, complete = (norm[k][idx] for k in range(6))
        # High-contrast energy spikes (screams, laughs, sudden action) drive virality.
        if gaming:
            base = (
                0.08 * rate + 0.12 * em + 0.30 * ep + 0.32 * cont
                + 0.08 * emot + 0.10 * complete
            )
            if win.get("peak"):
                base += 0.08
        else:
            base = (
                0.15 * rate + 0.18 * em + 0.25 * ep + 0.22 * cont
                + 0.15 * emot + 0.05 * complete
            )
        dur = max(win["end"] - win["start"], 1.0)
        words = len(win["text"].split())
        density = words / dur
        win["speech_density"] = round(density, 2)
        win["energy_peak"] = round(energy_peak, 3)
        win["has_speech"] = words >= 3
        win["visual_only"] = words < 3
        # Moderate penalty for long dead air, but preserve comedic pauses/reactions.
        # A visual-only gaming window is not dead air; its energy score carries it.
        if words:
            floor = 0.75 if gaming else 0.65
            base *= max(floor, min(1.0, density / (1.2 if gaming else 1.4)))
        win["heuristic"] = round(100 * base, 2)


def _prompt(profile: str = "default") -> str:
    filename = "highlights_gaming.md" if profile == "gaming" else "highlights.md"
    return (ROOT / "prompts" / filename).read_text(encoding="utf-8")


def find_highlights(
    source_id: str, top_n: int = 8, min_score: float | None = None
) -> list[dict]:
    row = db().one("SELECT * FROM sources WHERE id = ?", (source_id,))
    if not row:
        raise KeyError(f"Unknown source: {source_id}")
    transcript_path = Path(row["path"]).parent / "transcript.json"
    payload = read_json(transcript_path)
    if not payload:
        raise RuntimeError("No transcript. Run `clipforge transcribe` first.")

    segments = payload.get("segments", [])
    duration = float(row["duration"] or payload.get("duration") or 0)
    campaign = settings.campaign(row["campaign"])
    profile = str(campaign.get("prompt_profile") or "default")
    gaming = profile == "gaming"
    max_d = float(campaign.get("max_duration", settings.get("render.max_duration", 24)))
    min_d = float(campaign.get("min_duration", settings.get("render.min_duration", 10)))
    target = max(min_d, min(max_d, max_d * 0.6))

    env = _energy_envelope(row["path"])
    windows = _build_windows(segments, duration, target, min_d, max_d)
    if gaming:
        peaks = _peak_windows(
            env,
            duration,
            target,
            max_n=max(8, int(settings.get("quality.max_windows", 36)) // 3),
        )
        for win in peaks:
            win["text"] = _text_for_window(segments, win["start"], win["end"])
            win["first"] = win["text"].split(".")[0] if win["text"] else ""
        windows.extend(peaks)
    if not windows:
        raise RuntimeError("No usable windows found in the source.")
    _heuristic(windows, env, gaming=gaming)
    windows = _dedupe(windows)

    # keep token cost sane: only the best N windows go to the LLM
    max_windows = int(settings.get("quality.max_windows", 36))
    windows = sorted(windows, key=lambda w: w["heuristic"], reverse=True)[:max_windows]
    for idx, win in enumerate(windows):
        win["id"] = idx

    llm = LLM(settings)
    results: list[dict] = []

    style = settings.get("style") or {}
    style_block = ""
    if style:
        analysis = style.get("analysis") or {}
        style_block = (
            "\nSTYLE TARGET (measured from a reference video; copy the form, never its content):\n"
            f"- hook archetype: {analysis.get('hook_archetype', 'unknown')}\n"
            f"- pacing: {analysis.get('pacing_read', 'unknown')}\n"
            f"- target length: {(style.get('recipe') or {}).get('min_duration_s', '?')}s"
            f"-{(style.get('recipe') or {}).get('max_duration_s', '?')}s\n"
            f"- retention devices: {analysis.get('retention_devices') or []}\n"
            "- Never reuse the reference's lines, jokes, footage, voice, or creator identity.\n"
        )

    if llm.enabled:
        user = (
            f"CAMPAIGN: {campaign.get('name')}\n"
            f"PROFILE: {profile}\n"
            f"SOURCE TITLE: {row['title']}\n"
            f"BRIEF MUST-DO: {campaign.get('must_do')}\n"
            f"BRIEF MUST-NOT: {campaign.get('must_not')}\n"
            f"TONE: {campaign.get('tone')}\n"
            f"{style_block}\n"
            f"CANDIDATE WINDOWS (JSON):\n"
            + str([
                {
                    "id": w["id"],
                    "start": w["start"],
                    "duration": round(w["end"] - w["start"], 1),
                    "words_per_sec": w.get("speech_density", 0),
                    "energy_peak": w.get("energy_peak", 0),
                    "has_speech": w.get("has_speech", True),
                    "visual_only": w.get("visual_only", False),
                    "audio_peak_centered": bool(w.get("peak")),
                    "text": w["text"][:900],
                }
                for w in windows
            ])
        )
        try:
            data = llm.json(_prompt(profile), user, temperature=0.3, kind="rank_clips")
            by_id = {w["id"]: w for w in windows}
            for item in data.get("clips", []):
                win = by_id.get(int(item.get("id", -1)))
                if not win:
                    continue
                layout = str(item.get("layout", "center" if gaming else "blur")).lower()
                if layout not in {"face", "blur", "split", "center", "auto"}:
                    layout = "center" if gaming else "blur"
                results.append(
                    {
                        **win,
                        "llm_score": float(item.get("score", 0)),
                        "hook": str(item.get("hook", "")).strip()[:120],
                        "why": str(item.get("why", "")).strip()[:400],
                        "title": str(item.get("title", "")).strip()[:110],
                        "self_contained": bool(item.get("self_contained", True)),
                        "layout": layout,
                        "curation_prompt": str(item.get("curation_prompt", "")).strip()[:300],
                        "score_breakdown": item.get("score_breakdown") or {},
                        "risk_flags": item.get("risk_flags") or [],
                    }
                )
            results.sort(key=lambda r: r["llm_score"], reverse=True)
        except Exception as exc:  # noqa: BLE001 - graceful degradation
            console.print(f"[yellow]LLM ranking failed, using heuristics:[/yellow] {exc}")

    # Gaming payoffs are often silent. The text-only LLM cannot see them, so keep
    # the strongest audio-peak windows as visual candidates for a human to title.
    if gaming and results:
        floor = float(settings.get("quality.min_score", 55))
        picked = [(r["start"], r["end"]) for r in results]
        for win in sorted(
            [w for w in windows if w.get("peak")],
            key=lambda w: w["heuristic"],
            reverse=True,
        )[:4]:
            overlap = any(
                min(win["end"], end) - max(win["start"], start)
                > 0.5 * min(win["end"] - win["start"], end - start)
                for start, end in picked
            )
            if overlap:
                continue
            results.append(
                {
                    **win,
                    "llm_score": max(win["heuristic"], floor),
                    "hook": "",
                    "why": "audio-peak visual moment; needs a human hook",
                    "title": str(row["title"] or ""),
                    "self_contained": False,
                    "layout": "center",
                    "curation_prompt": "",
                    "score_breakdown": {},
                    "risk_flags": ["visual_only"],
                }
            )
            picked.append((win["start"], win["end"]))
        results.sort(key=lambda r: r["llm_score"], reverse=True)

    if not results:
        for win in sorted(windows, key=lambda w: w["heuristic"], reverse=True):
            first_sentence = (
                re.split(r"(?<=[.!?])\s+", win["text"].strip())[0]
                if win["text"].strip()
                else ""
            )
            results.append(
                {
                    **win,
                    "llm_score": win["heuristic"],
                    "hook": first_sentence[:100],
                    "why": "heuristic ranking (LLM disabled or failed)",
                    "title": (first_sentence or str(row["title"] or ""))[:80],
                    "self_contained": bool(first_sentence),
                    "layout": "center" if gaming else "blur",
                    "curation_prompt": "",
                    "score_breakdown": {},
                    "risk_flags": ["visual_only"] if win.get("visual_only") else [],
                }
            )

    # replace only untouched candidates so rendered clips keep their links
    db().execute(
        "DELETE FROM candidates WHERE source_id = ? AND id NOT IN "
        "(SELECT candidate_id FROM clips WHERE candidate_id IS NOT NULL)",
        (source_id,),
    )

    if min_score is None:
        min_score = float(settings.get("quality.min_score", 55))
    saved: list[dict] = []
    for item in results[: max(top_n, 1)]:
        if item["llm_score"] < min_score:
            continue
        db().execute(
            "INSERT INTO candidates "
            "(source_id, start, end, score, hook, why, title, self_contained, layout, "
            "curation_prompt, score_breakdown, risk_flags, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?) "
            "ON CONFLICT(source_id, start, end) DO UPDATE SET "
            "score=excluded.score, hook=excluded.hook, why=excluded.why, title=excluded.title, "
            "self_contained=excluded.self_contained, layout=excluded.layout, "
            "curation_prompt=excluded.curation_prompt, "
            "score_breakdown=excluded.score_breakdown, risk_flags=excluded.risk_flags",
            (
                source_id,
                item["start"],
                item["end"],
                round(item["llm_score"], 2),
                item["hook"],
                item["why"],
                item["title"],
                int(item["self_contained"]),
                item["layout"],
                item["curation_prompt"],
                json.dumps(item["score_breakdown"], ensure_ascii=False),
                json.dumps(item["risk_flags"], ensure_ascii=False),
                now_iso(),
            ),
        )
        found = db().one(
            "SELECT id FROM candidates WHERE source_id = ? AND start = ? AND end = ?",
            (source_id, item["start"], item["end"]),
        )
        row_id = found["id"] if found else None
        if row_id:
            saved.append({**item, "candidate_id": row_id})

    console.print(
        f"[green]Ranked[/green] {len(saved)} clips above score {min_score:g} "
        f"from {len(windows)} candidate windows."
    )
    return saved
