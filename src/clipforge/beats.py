from __future__ import annotations

"""Beat detection from an audio track, so cuts land on the music.

No librosa here: decode to mono PCM with ffmpeg, build a short-time energy
signal, take its positive first difference (onset strength), then peak-pick with
an adaptive threshold. Good enough for the four-on-the-floor and trap tracks
that short-form edits use.
"""

import subprocess
from pathlib import Path

import numpy as np

SR = 22050
HOP = 512          # ~23ms per frame at 22050Hz
FRAME = 1024


def _pcm(path: str | Path) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
         "-f", "s16le", "-"],
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def onset_strength(path: str | Path) -> tuple[np.ndarray, float]:
    """Return (onset strength per frame, seconds per frame)."""
    sig = _pcm(path)
    if sig.size < FRAME:
        return np.zeros(1, dtype=np.float32), HOP / SR

    frames = 1 + (sig.size - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(frames)[:, None]
    windows = sig[idx]
    energy = np.sqrt((windows ** 2).mean(axis=1))

    # log compression keeps quiet passages from dominating
    energy = np.log1p(energy * 20.0)
    flux = np.diff(energy, prepend=energy[0])
    flux = np.clip(flux, 0, None)
    return flux.astype(np.float32), HOP / SR


def detect_beats(path: str | Path, *, min_gap: float = 0.22) -> list[float]:
    """Peak-pick onsets and return beat times in seconds."""
    flux, spf = onset_strength(path)
    if flux.size < 8:
        return []

    # adaptive threshold: local mean + k * local std over ~1s
    win = max(3, int(round(1.0 / spf)))
    pad = np.pad(flux, (win, win), mode="edge")
    local_mean = np.convolve(pad, np.ones(win) / win, mode="same")[win:win + flux.size]
    local_std = np.sqrt(
        np.convolve(pad ** 2, np.ones(win) / win, mode="same")[win:win + flux.size]
        - local_mean ** 2
    )
    thresh = local_mean + 1.2 * np.clip(local_std, 0, None)

    beats: list[float] = []
    last = -1e9
    for i in range(1, flux.size - 1):
        if flux[i] < thresh[i]:
            continue
        if flux[i] < flux[i - 1] or flux[i] < flux[i + 1]:
            continue
        t = i * spf
        if t - last < min_gap:
            continue
        beats.append(round(float(t), 3))
        last = t
    return beats


def estimate_bpm(beats: list[float]) -> float:
    if len(beats) < 4:
        return 0.0
    gaps = np.diff(np.array(beats, dtype=float))
    gaps = gaps[(gaps > 0.2) & (gaps < 1.5)]
    if gaps.size == 0:
        return 0.0
    median = float(np.median(gaps))
    return round(60.0 / median, 1) if median > 0 else 0.0


def grid(beats: list[float], total: float, step: int = 1) -> list[float]:
    """Beat times thinned by `step`, always ending on the final beat."""
    picked = beats[::max(1, step)]
    if not picked or picked[0] > 0.4:
        picked = [0.0] + picked
    if picked[-1] < total:
        picked.append(total)
    return picked
