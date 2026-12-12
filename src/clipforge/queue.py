from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import settings
from .db import db
from .publisher import publish_clip
from .util import now_iso


def _tz() -> ZoneInfo:
    return ZoneInfo(str(settings.get("queue.timezone", settings.get("project.timezone", "UTC"))))


def _utc_iso(value: str | datetime) -> str:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_tz())
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def add(clip_id: int, platform: str = "youtube", scheduled_for: str | None = None) -> dict:
    clip = db().one(
        "SELECT c.*, s.campaign AS source_campaign FROM clips c "
        "JOIN sources s ON s.id = c.source_id WHERE c.id = ?",
        (clip_id,),
    )
    if not clip:
        raise RuntimeError(f"Unknown clip {clip_id}")
    if clip["status"] not in ("approved", "published"):
        raise RuntimeError("Clip is not approved. Approve it before queueing.")
    if db().one("SELECT id FROM posts WHERE clip_id = ? AND platform = ?", (clip_id, platform)):
        raise RuntimeError(f"Clip {clip_id} is already published to {platform}.")

    when = _utc_iso(scheduled_for or now_iso())
    existing = db().one(
        "SELECT id FROM publish_queue WHERE clip_id = ? AND platform = ?",
        (clip_id, platform),
    )
    if existing:
        db().execute(
            "UPDATE publish_queue SET scheduled_for=?, status='pending', attempts=0, "
            "last_error=NULL, updated_at=? WHERE id=?",
            (when, now_iso(), existing["id"]),
        )
        queue_id = int(existing["id"])
    else:
        queue_id = db().insert(
            "publish_queue",
            {
                "clip_id": clip_id,
                "platform": platform,
                "scheduled_for": when,
                "status": "pending",
                "attempts": 0,
                "created_at": now_iso(),
                "updated_at": now_iso(),
            },
        )
    return dict(db().one("SELECT * FROM publish_queue WHERE id = ?", (queue_id,)))


def items() -> list[dict]:
    return [
        dict(r)
        for r in db().query(
            """SELECT q.*, c.title, c.duration, s.campaign
               FROM publish_queue q
               JOIN clips c ON c.id = q.clip_id
               JOIN sources s ON s.id = c.source_id
               ORDER BY q.scheduled_for"""
        )
    ]


def cancel(queue_id: int) -> None:
    db().execute(
        "UPDATE publish_queue SET status='cancelled', updated_at=? WHERE id=?",
        (now_iso(), queue_id),
    )


def run_due(now: str | None = None, limit: int = 1, dry_run: bool = False) -> list[dict]:
    """Publish at most `limit` due items. Meant for cron/systemd every 5 minutes."""
    stamp = _utc_iso(now or datetime.now(timezone.utc))
    due = db().query(
        "SELECT * FROM publish_queue WHERE status='pending' AND scheduled_for <= ? "
        "ORDER BY scheduled_for LIMIT ?",
        (stamp, max(1, int(limit))),
    )
    out: list[dict] = []
    max_attempts = int(settings.get("queue.max_attempts", 3))
    retry_min = int(settings.get("queue.retry_minutes", 15))
    for row in due:
        try:
            result = publish_clip(
                int(row["clip_id"]),
                platform=str(row["platform"]),
                dry_run=dry_run,
            )
            if dry_run:
                db().execute(
                    "UPDATE publish_queue SET status='done', updated_at=?, last_error='dry-run' "
                    "WHERE id=?",
                    (now_iso(), row["id"]),
                )
            else:
                db().execute(
                    "UPDATE publish_queue SET status='done', updated_at=?, last_error=NULL "
                    "WHERE id=?",
                    (now_iso(), row["id"]),
                )
            out.append({"id": int(row["id"]), "ok": True, "result": result})
        except Exception as exc:  # noqa: BLE001 - record every failure for the human
            attempts = int(row["attempts"] or 0) + 1
            status = "failed" if attempts >= max_attempts else "pending"
            retry_at = (
                datetime.now(timezone.utc) + timedelta(minutes=retry_min)
            ).replace(microsecond=0).isoformat()
            db().execute(
                "UPDATE publish_queue SET status=?, attempts=?, last_error=?, "
                "scheduled_for=?, updated_at=? WHERE id=?",
                (
                    status,
                    attempts,
                    str(exc)[:500],
                    retry_at if status == "pending" else row["scheduled_for"],
                    now_iso(),
                    row["id"],
                ),
            )
            out.append({"id": int(row["id"]), "ok": False, "error": str(exc)})
    return out
