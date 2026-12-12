from __future__ import annotations

from pathlib import Path

from .config import settings
from .db import db
from .util import read_json


def publish_clip(
    clip_id: int,
    *,
    platform: str = "youtube",
    privacy: str | None = None,
    schedule: str | None = None,
    force: bool = False,
    variant: str = "baseline",
    dry_run: bool = False,
) -> dict:
    """Publish one reviewed clip. Raises RuntimeError with a human-readable reason."""
    row = db().one(
        "SELECT c.*, s.campaign AS source_campaign, s.title AS source_title "
        "FROM clips c JOIN sources s ON s.id = c.source_id WHERE c.id = ?",
        (clip_id,),
    )
    if not row:
        raise RuntimeError(f"Unknown clip {clip_id}")
    clip = dict(row)
    campaign = settings.campaign(clip["source_campaign"])
    clip["variant"] = variant

    if variant == "motion":
        motion = clip.get("motion_path")
        if not motion or not Path(motion).exists():
            raise RuntimeError(
                f"No motion variant. Render one with `clipforge motion {clip_id}`."
            )
        qc_path = Path(motion).with_suffix(".motion.qc.json")
        qc = read_json(qc_path, {}) if qc_path.exists() else {}
        if qc and not qc.get("ok") and not force:
            raise RuntimeError(
                "Motion variant failed QC: " + "; ".join(qc.get("issues") or ["unknown"])
            )
        clip["path"] = motion

    if not force:
        qc = read_json(Path(row["qc"]), {}) if row["qc"] else {}
        if qc and not qc.get("ok"):
            raise RuntimeError("Clip failed QC: " + "; ".join(qc.get("issues") or ["unknown"]))
        audit = read_json(Path(row["path"]).with_suffix(".audit.json"), {})
        if campaign.get("require_audit", True) and not audit:
            raise RuntimeError(f"No audit. Run `clipforge audit {clip_id}` before publishing.")
        if audit.get("verdict") in {"fix", "reject"}:
            raise RuntimeError(
                f"Audit verdict is '{audit.get('verdict')}'. Fix the clip or pass --force "
                "only after watching it and disagreeing."
            )

    existing = db().one(
        "SELECT id FROM posts WHERE clip_id = ? AND platform = ?",
        (clip_id, platform),
    )
    if existing and not force:
        raise RuntimeError(f"Already published to {platform}. Pass --force to replace.")
    if clip["status"] not in ("approved", "published") and not force:
        raise RuntimeError("Clip is not approved. Approve it in the review UI or pass --force.")
    if platform == "instagram" and not settings.get("publish.instagram.enabled"):
        raise RuntimeError(
            "Instagram publishing is disabled. Set publish.instagram.enabled: true "
            "after the Meta setup (docs/POSTING_SETUP.md)."
        )

    if platform == "youtube":
        from .publish import youtube

        return youtube.upload(
            clip, privacy=privacy, publish_at=schedule, dry_run=dry_run
        )
    if platform == "instagram":
        from .publish import instagram

        caption = f"{clip['description']}".strip()
        result = instagram.publish_reel(clip["path"], caption, dry_run=dry_run)
        if not dry_run:
            instagram.record_post(clip_id, result["media_id"], result["url"], variant=variant)
        return result
    raise RuntimeError(f"Platform '{platform}' is not implemented.")
