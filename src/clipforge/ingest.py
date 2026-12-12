from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from .config import settings
from .db import db
from .util import ensure_dir, ffprobe, now_iso, run, short_hash, slugify


def _download(url: str, dest_dir: Path) -> Path:
    template = str(dest_dir / "source.%(ext)s")
    run(
        [
            sys.executable,
            "-m",
            "yt_dlp",
            "-f",
            "bv*+ba/b",
            "--merge-output-format",
            "mp4",
            "--no-playlist",
            "--no-progress",
            "--restrict-filenames",
            "--js-runtimes",
            "node",
            "-o",
            template,
            url,
        ],
        timeout=60 * 60 * 4,
    )
    candidates = [p for p in dest_dir.glob("source.*") if p.suffix not in {".part", ".ytdl"}]
    if not candidates:
        raise RuntimeError("Download finished but no source file was produced.")
    return max(candidates, key=lambda p: p.stat().st_size)


def _url_title(url: str) -> str:
    try:
        import yt_dlp

        with yt_dlp.YoutubeDL(
            {"quiet": True, "no_warnings": True, "skip_download": True}
        ) as ydl:
            info = ydl.extract_info(url, download=False)
            return str((info or {}).get("title") or "")
    except Exception:  # noqa: BLE001 - title is helpful, never fatal
        return ""


def _import_local(source: Path, dest_dir: Path) -> Path:
    if not source.exists():
        raise FileNotFoundError(source)
    dest = dest_dir / "source.mp4"
    if source.suffix.lower() == ".mp4":
        shutil.copy2(source, dest)
    else:
        run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(source),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(dest),
            ]
        )
    return dest


def ingest(
    source: str,
    campaign: str,
    title: str | None = None,
    rights: str = "unknown",
) -> str:
    """Import a campaign asset by URL or local path. Returns the source id."""
    settings.campaign(campaign)  # validate early

    is_url = source.startswith(("http://", "https://"))
    key = source if is_url else str(Path(source).resolve())
    source_id = f"{slugify(campaign, 28)}-{short_hash(key)}"
    dest_dir = ensure_dir(settings.data_dir / "sources" / source_id)

    existing = db().one("SELECT id, path FROM sources WHERE id = ?", (source_id,))
    if existing and Path(existing["path"]).exists():
        return source_id

    path = _download(source, dest_dir) if is_url else _import_local(Path(source), dest_dir)
    if not title:
        title = _url_title(source) if is_url else Path(source).stem
    info = ffprobe(path)
    if info["duration"] < 5 or not info["has_audio"]:
        raise RuntimeError(
            f"Source rejected: duration={info['duration']:.1f}s audio={info['has_audio']}"
        )

    db().execute("DELETE FROM sources WHERE id = ?", (source_id,))
    db().insert(
        "sources",
        {
            "id": source_id,
            "campaign": campaign,
            "title": title or Path(source).stem,
            "path": str(path),
            "url": source if is_url else None,
            "duration": info["duration"],
            "width": info["width"],
            "height": info["height"],
            "fps": info["fps"],
            "has_audio": int(info["has_audio"]),
            "created_at": now_iso(),
            "meta": json.dumps({"rights": rights}),
        },
    )
    return source_id
