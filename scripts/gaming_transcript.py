#!/usr/bin/env python3
"""Rank transcript + audio windows for a long gaming VOD.

Usage: .venv/bin/python scripts/gaming_transcript.py <source_id> [top_n]

Prints the best spoken windows so a human can pick before rendering. This does
not call the LLM; it is a fast second opinion on the automatic ranker.
"""
from __future__ import annotations

import sys

sys.path.insert(0, "src")

from clipforge.config import settings
from clipforge.db import db
from clipforge.highlights import (
    _build_windows,
    _dedupe,
    _energy_envelope,
    _heuristic,
)
from clipforge.util import read_json


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: gaming_transcript.py <source_id> [top_n]")
    source_id = sys.argv[1]
    top_n = int(sys.argv[2]) if len(sys.argv) > 2 else 15
    row = db().one("SELECT * FROM sources WHERE id = ?", (source_id,))
    if not row:
        raise SystemExit(f"Unknown source: {source_id}")
    payload = read_json(f"{row['path'].rsplit('/', 1)[0]}/transcript.json")
    segments = (payload or {}).get("segments", [])
    if not segments:
        raise SystemExit("No transcript segments yet.")
    duration = float(row["duration"] or 0)
    max_d = float(settings.get("render.max_duration", 24))
    min_d = float(settings.get("render.min_duration", 10))
    target = max(min_d, min(max_d, max_d * 0.6))
    windows = _build_windows(segments, duration, target, min_d, max_d)
    if not windows:
        raise SystemExit("No transcript windows found.")
    env = _energy_envelope(row["path"])
    _heuristic(windows, env, gaming=True)
    windows = _dedupe(windows)
    windows = sorted(windows, key=lambda w: w["heuristic"], reverse=True)[:top_n]
    for w in windows:
        text = " ".join(w["text"].split())
        print(f"{w['start']:8.2f}-{w['end']:8.2f}  score={w['heuristic']:5.1f}  {text[:260]}")


if __name__ == "__main__":
    main()
