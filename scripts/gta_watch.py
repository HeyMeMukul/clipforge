#!/usr/bin/env python3
"""Watch a YouTube live stream, then auto-ingest and rank it when the VOD lands.

Runs unattended: waits for `live_status == was_live`, downloads the VOD, pulls the
auto-caption VTT, parses it, ranks windows, renders the best ones and audits them.

Usage:
    python scripts/gta_watch.py <video_id> [--campaign growth-speed] [--top 4]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from clipforge.util import short_hash, slugify  # noqa: E402

LOG = ROOT / "data" / "gta_watch.log"
POLL_SECONDS = 300


def log(msg: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def yt(*args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(ROOT / ".venv" / "bin" / "yt-dlp"), *args],
        cwd=ROOT, capture_output=True, text=True, timeout=timeout,
    )


def live_status(video_id: str) -> str:
    """yt-dlp exits non-zero for an upcoming stream, so read stderr too."""
    out = yt("--js-runtimes", "node", "--skip-download", "--print", "%(live_status)s",
             f"https://www.youtube.com/watch?v={video_id}")
    status = (out.stdout or "").strip().splitlines()
    if status:
        return status[-1].strip()
    err = (out.stderr or "").lower()
    if "will begin in" in err or "premiere" in err:
        return "upcoming"
    if "is not available" in err or "private" in err:
        return "unavailable"
    return "unknown"


def source_id_for(campaign: str, url: str) -> str:
    return f"{slugify(campaign, 28)}-{short_hash(url)}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video_id")
    ap.add_argument("--campaign", default="growth-speed")
    ap.add_argument("--top", type=int, default=4)
    ap.add_argument("--min-score", type=float, default=58.0)
    args = ap.parse_args()

    url = f"https://www.youtube.com/watch?v={args.video_id}"
    log(f"watching {args.video_id} for end of stream")

    for _ in range(288):  # up to 24h at 5-minute intervals
        status = live_status(args.video_id)
        log(f"live_status={status}")
        if status in {"was_live", "not_live"}:
            break
        if status == "upcoming":
            log("stream has not started yet")
        if status == "post_live":
            log("stream ended, waiting for VOD processing")
        time.sleep(POLL_SECONDS)
    else:
        log("gave up waiting for the stream to end")
        return 1

    sid = source_id_for(args.campaign, url)
    log(f"ingesting -> {sid}")
    subprocess.run(
        [str(ROOT / ".venv" / "bin" / "clipforge"), "ingest", url,
         "--campaign", args.campaign],
        cwd=ROOT, check=False,
    )

    source_dir = ROOT / "data" / "sources" / sid
    vtt = None
    for attempt in range(12):
        out = yt("--skip-download", "--write-auto-subs", "--sub-langs", "en-orig",
                 "--sub-format", "vtt", "--js-runtimes", "node",
                 "-o", str(source_dir / "auto.%(ext)s"), url)
        candidate = source_dir / "auto.en-orig.vtt"
        if candidate.exists() and candidate.stat().st_size > 10_000:
            vtt = candidate
            break
        log(f"auto-captions not ready yet (attempt {attempt + 1})")
        time.sleep(120)

    if not vtt:
        log("no auto-captions; falling back to whisper on the full VOD (slow)")
        subprocess.run([str(ROOT / ".venv" / "bin" / "clipforge"), "transcribe", sid],
                       cwd=ROOT, check=False)
    else:
        log(f"captions ready: {vtt.name}")
        subprocess.run([str(ROOT / ".venv" / "bin" / "clipforge"), "transcribe", sid,
                        "--vtt", str(vtt)], cwd=ROOT, check=False)

    log(f"ranking (top {args.top}, min score {args.min_score})")
    rank = subprocess.run(
        [str(ROOT / ".venv" / "bin" / "clipforge"), "find", sid,
         "--top", str(args.top), "--min-score", str(args.min_score)],
        cwd=ROOT, capture_output=True, text=True,
    )
    log(rank.stdout.strip()[-2000:] or rank.stderr.strip()[-2000:])

    from clipforge.db import db

    rows = db().query(
        "SELECT id FROM candidates WHERE source_id = ? AND status = 'new' "
        "ORDER BY score DESC LIMIT ?", (sid, args.top),
    )
    ids = [int(r["id"]) for r in rows]
    log(f"rendering candidates {ids}")
    for cid in ids:
        subprocess.run([str(ROOT / ".venv" / "bin" / "clipforge"), "render",
                        "--candidate", str(cid)], cwd=ROOT, check=False)

    clips = db().query(
        "SELECT id FROM clips WHERE source_id = ? ORDER BY id", (sid,)
    )
    for clip in clips:
        subprocess.run([str(ROOT / ".venv" / "bin" / "clipforge"), "audit",
                        str(clip["id"])], cwd=ROOT, check=False)

    log(f"done: {len(clips)} clips for {sid} (nothing published - review first)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
