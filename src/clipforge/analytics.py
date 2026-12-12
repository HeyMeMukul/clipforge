from __future__ import annotations

from .db import db
from .publish import youtube
from .util import now_iso


def track_youtube() -> list[dict]:
    posts = db().query(
        "SELECT * FROM posts WHERE platform = 'youtube' AND platform_id IS NOT NULL"
    )
    ids = [p["platform_id"] for p in posts]
    if not ids:
        return []
    stats = youtube.stats(ids)
    retention = youtube.retention(ids)
    ts = now_iso()
    rows: list[dict] = []
    for post in posts:
        stat = stats.get(post["platform_id"])
        if not stat:
            continue
        ret = retention.get(post["platform_id"], {})
        db().execute(
            "INSERT INTO metrics "
            "(post_id, ts, views, likes, comments, shares, avg_view_pct, avg_view_duration, follows) "
            "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(post_id, ts) DO UPDATE SET "
            "views=excluded.views, likes=excluded.likes, comments=excluded.comments, "
            "shares=excluded.shares, avg_view_pct=excluded.avg_view_pct, "
            "avg_view_duration=excluded.avg_view_duration, follows=excluded.follows",
            (
                post["id"], ts, stat["views"], stat["likes"], stat["comments"],
                ret.get("shares", 0), ret.get("avg_view_pct"), ret.get("avg_view_duration"),
                ret.get("follows", 0),
            ),
        )
        rows.append({**dict(post), **stat, **ret})
    return rows


def report() -> list[dict]:
    rows = db().query(
        """SELECT p.id AS post_id, p.platform, p.url, p.published_at,
                  c.title, s.campaign,
                  (SELECT views FROM metrics m WHERE m.post_id = p.id
                   ORDER BY m.ts DESC LIMIT 1) AS views
           FROM posts p
           JOIN clips c ON c.id = p.clip_id
           JOIN sources s ON s.id = c.source_id
           ORDER BY p.published_at DESC"""
    )
    from .config import settings

    out: list[dict] = []
    for row in rows:
        try:
            campaign = settings.campaign(row["campaign"])
        except KeyError:
            campaign = {}
        views = int(row["views"] or 0)
        per_million = float(campaign.get("payout_per_million", 0) or 0)
        min_views = int(campaign.get("min_views", 0) or 0)
        out.append(
            {
                **dict(row),
                "views": views,
                "eligible": views >= min_views,
                "est_earnings": round((views / 1_000_000) * per_million, 2),
            }
        )
    return out
