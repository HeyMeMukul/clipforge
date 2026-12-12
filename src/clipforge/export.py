from __future__ import annotations

import json
import shutil
from pathlib import Path

from .config import settings
from .db import db
from .util import ensure_dir, read_json, slugify


def export(clip_id: int, *, variant: str = "baseline") -> Path:
    """Create a ready-to-upload folder: video, thumb, title, description, checklist."""
    row = db().one(
        """SELECT c.*, s.campaign FROM clips c
           JOIN sources s ON s.id = c.source_id WHERE c.id = ?""",
        (clip_id,),
    )
    if not row:
        raise KeyError(f"Unknown clip: {clip_id}")
    clip = dict(row)
    try:
        campaign = settings.campaign(clip["campaign"])
    except KeyError:
        campaign = {}

    base = settings.out_dir / slugify(campaign.get("name") or clip["campaign"])
    out = ensure_dir(base / f"clip_{clip_id:04d}_post")

    source_video = clip["path"]
    if variant == "motion":
        if not clip.get("motion_path") or not Path(clip["motion_path"]).exists():
            raise RuntimeError(
                f"No motion variant for clip {clip_id}. Run `clipforge motion {clip_id}`."
            )
        source_video = clip["motion_path"]
    video = out / "video.mp4"
    shutil.copy2(source_video, video)

    thumb = None
    if clip.get("thumb_path") and Path(clip["thumb_path"]).exists():
        thumb = out / "thumbnail.jpg"
        shutil.copy2(clip["thumb_path"], thumb)

    (out / "title.txt").write_text(clip["title"] or "", encoding="utf-8")
    (out / "description.txt").write_text(clip["description"] or "", encoding="utf-8")
    (out / "hashtags.txt").write_text(clip["hashtags"] or "", encoding="utf-8")

    packaging = read_json(clip["packaging"], {}) if clip.get("packaging") else {}
    metadata = {
        "clip_id": clip_id,
        "campaign": clip["campaign"],
        "title": clip["title"],
        "hook": clip["hook"],
        "description": clip["description"],
        "hashtags": clip["hashtags"],
        "duration": clip["duration"],
        "variant": variant,
        "packaging": packaging,
    }
    (out / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    checklist = f"""HIGHLIGHTIVA upload pack
========================
Clip ID: {clip_id}
Campaign: {campaign.get("name", clip["campaign"])}
Duration: {clip["duration"]}s

Files:
  video.mp4        -> upload this
  thumbnail.jpg    -> set as thumbnail
  title.txt        -> paste as title
  description.txt  -> paste as description (#ad already included)
  hashtags.txt     -> already inside the description

YouTube Studio checklist:
  1. studio.youtube.com -> Create -> Upload videos
  2. Select video.mp4
  3. Title: {clip["title"]}
  4. Description: paste description.txt
  5. Audience: Not made for kids
  6. Visibility: Public (or Unlisted for the first test)
  7. Thumbnail: upload thumbnail.jpg
  8. Publish, copy the video URL
  9. Run: clipforge attach {clip_id} <video-url>
 10. Run: clipforge track

Vyro / campaign submission:
  - Open the campaign dashboard and paste the YouTube URL.
  - On Clipping.net: submit immediately after posting; views count from submission.
  - Keep the post public until the bounty closes.
  - Confirm #ad is visible in the description.
  - Manual submission only.
"""
    (out / "submission.txt").write_text(checklist, encoding="utf-8")
    return out
