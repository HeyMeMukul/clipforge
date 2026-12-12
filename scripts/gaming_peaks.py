#!/usr/bin/env python3
"""Insert audio-peak candidates for a long VOD without a full transcript.

Usage: .venv/bin/python scripts/gaming_peaks.py <source_id> [top_n]

This is for long gameplay VODs where speech is sparse or non-English. It finds
high-energy windows, scores them with the same gaming heuristic, and writes
candidates so `clipforge render --source <id> --top N` can cut them.
"""
from __future__ import annotations

import json
import sys

import numpy as np

sys.path.insert(0, "src")

from clipforge.config import settings
from clipforge.db import db
from clipforge.highlights import _dedupe, _energy_envelope, _heuristic, _peak_windows
from clipforge.util import now_iso


def _block_peaks(
    env: np.ndarray, duration: float, target: float, block_s: float = 300.0
) -> list[dict]:
    """Two strongest peaks per 5-minute block, so a loud intro cannot take over."""
    hop = 0.5
    windows: list[dict] = []
    for block_start in range(0, int(duration), int(block_s)):
        a = int(block_start / hop)
        b = min(len(env), int((block_start + block_s) / hop))
        chunk = env[a:b]
        if chunk.size < 10:
            continue
        threshold = float(np.percentile(chunk, 90))
        peaks: list[float] = []
        for i in range(1, len(chunk) - 1):
            if chunk[i] < threshold:
                continue
            if chunk[i] >= chunk[i - 1] and chunk[i] >= chunk[i + 1]:
                t = block_start + i * hop
                if not peaks or t - peaks[-1] >= 8.0:
                    peaks.append(t)
        for t in sorted(peaks, key=lambda x: float(chunk[int((x - block_start) / hop)]), reverse=True)[:2]:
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
                    "block": int(block_start),
                }
            )
    return windows


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: gaming_peaks.py <source_id> [top_n] [--blocks]")
    source_id = sys.argv[1]
    top_n = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 12
    blocks = "--blocks" in sys.argv
    row = db().one("SELECT * FROM sources WHERE id = ?", (source_id,))
    if not row:
        raise SystemExit(f"Unknown source: {source_id}")
    duration = float(row["duration"] or 0)
    if duration < 10:
        raise SystemExit("Source is too short for gaming peak windows.")
    target = float(settings.get("render.max_duration", 24)) * 0.6
    env = _energy_envelope(row["path"])
    if blocks:
        windows = _block_peaks(env, duration, target)
    else:
        windows = _peak_windows(env, duration, target, max_n=max(top_n * 2, 24))
    if not windows:
        raise SystemExit("No audio peaks found.")
    _heuristic(windows, env, gaming=True)
    windows = _dedupe(windows)
    windows = sorted(windows, key=lambda w: w["heuristic"], reverse=True)[:top_n]

    db().execute(
        "DELETE FROM candidates WHERE source_id = ? AND id NOT IN "
        "(SELECT candidate_id FROM clips WHERE candidate_id IS NOT NULL)",
        (source_id,),
    )
    for win in windows:
        db().execute(
            "INSERT INTO candidates "
            "(source_id, start, end, score, hook, why, title, self_contained, layout, "
            "curation_prompt, score_breakdown, risk_flags, status, created_at) "
            "VALUES (?, ?, ?, ?, '', 'audio peak; needs a human hook', ?, 0, 'center', "
            "'', '{}', '[\"visual_only\"]', 'new', ?) "
            "ON CONFLICT(source_id, start, end) DO UPDATE SET "
            "score=excluded.score, why=excluded.why, title=excluded.title, "
            "risk_flags=excluded.risk_flags",
            (
                source_id,
                win["start"],
                win["end"],
                round(win["heuristic"], 2),
                str(row["title"] or ""),
                now_iso(),
            ),
        )
        print(
            f"{win['start']:8.2f}-{win['end']:8.2f}  "
            f"score={win['heuristic']:5.1f}  peak={win.get('energy_peak', 0):.3f}"
            + (f"  block={win['block']//60}m" if win.get("block") is not None else "")
        )
    print(f"inserted {len(windows)} candidates for {source_id}")


if __name__ == "__main__":
    main()
