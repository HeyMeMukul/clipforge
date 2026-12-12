#!/usr/bin/env python3
"""Resumable chunked transcription for very long VODs.

A three-hour stream in one Whisper pass is painful: if it dies at 90% you start
again. This script transcribes a folder of pre-split chunks (an hour each is
plenty) and writes one JSON per chunk as soon as it finishes, so a restart or a
sleeping laptop only ever costs the chunk that was in flight.

Usage:
  .venv/bin/python scripts/transcribe_chunks.py \
      --chunks data/sources/<source_id>/chunks \
      --out    data/sources/<source_id>/parts \
      --chunk-seconds 1800 --model small

Output rows look like the pipeline's transcript rows:
  [{"start": 0.0, "end": 2.4, "text": "...", "words": []}, ...]

The `start`/`end` offsets assume every chunk is the same length. Split with
ffmpeg's segment muxer (constant duration) if you want those timestamps to line
up with the original file.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--chunks", required=True, type=Path, help="folder with chunk files")
    parser.add_argument("--out", required=True, type=Path, help="folder for per-chunk JSON")
    parser.add_argument("--pattern", default="c*.webm", help="glob for chunk files (default: c*.webm)")
    parser.add_argument("--chunk-seconds", type=float, default=1800.0, help="duration of each chunk")
    parser.add_argument("--model", default="small", help="whisper model (tiny|base|small|medium|large-v3)")
    parser.add_argument("--device", default="cpu", help="cpu or cuda")
    parser.add_argument("--compute-type", default="int8", help="int8 | int8_float16 | float16")
    parser.add_argument("--language", default=None, help="language code; omit to auto-detect")
    parser.add_argument("--translate", action="store_true", help="translate to English instead of transcribing")
    args = parser.parse_args()

    from faster_whisper import WhisperModel

    chunks = sorted(args.chunks.glob(args.pattern))
    if not chunks:
        print(f"no chunks matching {args.pattern} in {args.chunks}", flush=True)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    model = None

    for idx, chunk in enumerate(chunks):
        out = args.out / f"{chunk.stem}.json"
        if out.exists():
            print(f"skip {chunk.name} (done)", flush=True)
            continue
        if model is None:
            print(f"loading {args.model} on {args.device}", flush=True)
            model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type)

        started = time.time()
        segments, _info = model.transcribe(
            str(chunk),
            task="translate" if args.translate else "transcribe",
            language=args.language,
            beam_size=1,
            vad_filter=True,
            condition_on_previous_text=False,
            word_timestamps=False,
        )
        offset = idx * args.chunk_seconds
        rows = [
            {
                "start": round(offset + float(seg.start), 3),
                "end": round(offset + float(seg.end), 3),
                "text": seg.text.strip(),
                "words": [],
            }
            for seg in segments
        ]
        out.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        print(f"done {chunk.name}: {len(rows)} segments in {int(time.time() - started)}s", flush=True)

    print("ALL CHUNKS DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
