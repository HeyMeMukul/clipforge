from __future__ import annotations

import shutil
import subprocess
import webbrowser

from .config import settings
from .db import db
from .util import now_iso


def _copy(text: str) -> bool:
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text, text=True, check=True, timeout=5)
                return True
            except Exception:  # noqa: BLE001
                continue
    return False


def brief(post_id: int, *, open_browser: bool = False, copy: bool = False) -> dict:
    row = db().one(
        """SELECT p.*, c.title, s.campaign
           FROM posts p JOIN clips c ON c.id = p.clip_id
           JOIN sources s ON s.id = c.source_id WHERE p.id = ?""",
        (post_id,),
    )
    if not row:
        raise KeyError(f"Unknown post: {post_id}")
    campaign = settings.campaign(row["campaign"])
    latest = db().one(
        "SELECT views FROM metrics WHERE post_id = ? ORDER BY ts DESC LIMIT 1", (post_id,)
    )
    views = int(latest["views"]) if latest else 0
    per_million = float(campaign.get("payout_per_million", 0) or 0)

    if copy and row["url"]:
        _copy(row["url"])
    if open_browser and campaign.get("submission_url"):
        webbrowser.open(campaign["submission_url"])
    elif open_browser and campaign.get("vyro_url"):
        webbrowser.open(campaign["vyro_url"])

    return {
        "post_id": post_id,
        "campaign": campaign.get("name"),
        "campaign_url": campaign.get("submission_url") or campaign.get("vyro_url"),
        "program": campaign.get("program", "vyro"),
        "post_url": row["url"],
        "payout_method": campaign.get("payout_method"),
        "bounty_type": campaign.get("bounty_type"),
        "min_views_per_clip": campaign.get("min_views_per_clip", 1000),
        "min_views_bounty": campaign.get("min_views_bounty", 0),
        "post_window": campaign.get("post_window", ""),
        "title": row["title"],
        "views": views,
        "min_views": campaign.get("min_views", 0),
        "payout_per_million": per_million,
        "est_earnings": round(views / 1_000_000 * per_million, 2),
        "disclosure": campaign.get("disclosure", settings.get("project.disclosure")),
        "must_do": campaign.get("must_do", []),
        "must_not": campaign.get("must_not", []),
    }


def record(post_id: int, *, campaign: str | None = None, notes: str = "") -> int:
    row = db().one(
        "SELECT s.campaign FROM posts p JOIN clips c ON c.id = p.clip_id "
        "JOIN sources s ON s.id = c.source_id WHERE p.id = ?",
        (post_id,),
    )
    if not row:
        raise KeyError(f"Unknown post: {post_id}")
    existing = db().one("SELECT id FROM submissions WHERE post_id = ?", (post_id,))
    if existing:
        db().execute(
            "UPDATE submissions SET status = 'submitted', submitted_at = ?, notes = ? WHERE id = ?",
            (now_iso(), notes, existing["id"]),
        )
        return int(existing["id"])
    return db().insert(
        "submissions",
        {
            "post_id": post_id,
            "campaign": campaign or row["campaign"],
            "submitted_at": now_iso(),
            "status": "submitted",
            "notes": notes,
        },
    )


def set_status(post_id: int, status: str, notes: str = "") -> None:
    db().execute(
        "UPDATE submissions SET status = ?, notes = COALESCE(NULLIF(?, ''), notes) WHERE post_id = ?",
        (status, notes, post_id),
    )


def list_submissions() -> list[dict]:
    rows = db().query(
        """SELECT s.*, p.url, c.title, p.platform,
                  (SELECT views FROM metrics m WHERE m.post_id = p.id
                   ORDER BY m.ts DESC LIMIT 1) AS views
           FROM submissions s JOIN posts p ON p.id = s.post_id
           JOIN clips c ON c.id = p.clip_id ORDER BY s.submitted_at DESC"""
    )
    return [dict(r) for r in rows]
