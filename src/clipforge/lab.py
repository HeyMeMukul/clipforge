from __future__ import annotations

import json
from statistics import median
from typing import Callable

from .config import settings
from .db import db


def _bucket_duration(seconds: float) -> str:
    if seconds <= 20:
        return "<=20s"
    if seconds <= 35:
        return "21-35s"
    if seconds <= 50:
        return "36-50s"
    return ">50s"


def dataset() -> list[dict]:
    """One row per clip: features + latest outcome."""
    clips = db().query(
        """SELECT c.id, c.title, c.hook, c.duration, c.status, c.created_at,
                  c.style_label, c.motion_path, s.campaign, f.features
           FROM clips c
           JOIN sources s ON s.id = c.source_id
           LEFT JOIN clip_features f ON f.clip_id = c.id
           ORDER BY c.id DESC"""
    )
    rows: list[dict] = []
    for clip in clips:
        metrics = db().one(
            """SELECT m.*, p.platform, p.published_at, p.meta AS post_meta
               FROM metrics m JOIN posts p ON p.id = m.post_id
               WHERE p.clip_id = ? ORDER BY m.ts DESC LIMIT 1""",
            (clip["id"],),
        )
        features = json.loads(clip["features"]) if clip["features"] else {}
        row = {
            "clip_id": clip["id"],
            "campaign": clip["campaign"],
            "title": clip["title"],
            "hook": clip["hook"],
            "duration": clip["duration"],
            "status": clip["status"],
            "created_at": clip["created_at"],
            "style_label": clip["style_label"],
            "motion_variant": bool(clip["motion_path"]),
            **features,
        }
        if metrics:
            post_meta = {}
            if metrics["post_meta"]:
                try:
                    post_meta = json.loads(metrics["post_meta"])
                except (TypeError, json.JSONDecodeError):
                    post_meta = {}
            row.update(
                platform=metrics["platform"],
                published_at=metrics["published_at"],
                variant=post_meta.get("variant", "baseline"),
                views=metrics["views"],
                likes=metrics["likes"],
                comments=metrics["comments"],
                shares=metrics["shares"],
                avg_view_pct=metrics["avg_view_pct"],
                avg_view_duration=metrics["avg_view_duration"],
                follows=metrics["follows"],
            )
        else:
            row.update(
                platform=None, published_at=None, variant=None, views=None, likes=None,
                comments=None, shares=None, avg_view_pct=None,
                avg_view_duration=None, follows=None,
            )
        rows.append(row)
    return rows


def _group(
    rows: list[dict],
    key: Callable[[dict], str],
    baseline: float,
    min_n: int = 2,
) -> list[dict]:
    buckets: dict[str, list[float]] = {}
    for row in rows:
        value = key(row)
        if value is None:
            continue
        buckets.setdefault(str(value), []).append(float(row["views"]))
    out = []
    for name, values in buckets.items():
        if len(values) < min_n:
            continue
        med = median(values)
        out.append(
            {
                "group": name,
                "n": len(values),
                "median_views": round(med),
                "lift_pct": round((med / baseline - 1) * 100, 1) if baseline else 0.0,
            }
        )
    return sorted(out, key=lambda item: item["median_views"], reverse=True)


def report() -> dict:
    rows = [r for r in dataset() if r.get("views") is not None]
    if not rows:
        return {"sample_size": 0, "message": "No published metrics yet."}

    min_sample = int(settings.get("quality.min_sample_for_lab", 10))
    if len(rows) < min_sample:
        return {
            "sample_size": len(rows),
            "message": (
                f"Only {len(rows)} published post(s) with metrics. "
                f"Need {min_sample} before showing hook/duration/layout lift. "
                "More clips is not a substitute for more data."
            ),
            "groups": {},
        }

    views = [float(r["views"]) for r in rows]
    baseline = median(views)
    groups = {
        "hook_type": _group(rows, lambda r: r.get("hook_type"), baseline),
        "duration": _group(rows, lambda r: _bucket_duration(float(r.get("duration") or 0)), baseline),
        "layout": _group(rows, lambda r: r.get("layout"), baseline),
        "style": _group(rows, lambda r: r.get("style_label") or "none", baseline),
        "variant": _group(
            rows, lambda r: r.get("variant") or "baseline", baseline
        ),
        "face": _group(rows, lambda r: "face" if float(r.get("face_ratio") or 0) >= 0.5 else "no_face", baseline),
        "campaign": _group(rows, lambda r: r.get("campaign"), baseline),
        "platform": _group(rows, lambda r: r.get("platform"), baseline),
    }
    return {
        "sample_size": len(rows),
        "overall_median_views": round(baseline),
        "total_views": int(sum(views)),
        "groups": groups,
        "caveat": "Small samples lie. Treat everything under 10 posts as a hint, not a rule."
        if len(rows) < 10
        else "Use medians and at least 10 posts per variant before trusting a pattern.",
    }


def coach_payload() -> dict:
    rows = dataset()
    published = [r for r in rows if r.get("views") is not None]
    payload = {
        "sample_size": len(published),
        "rows": published,
        "note": "Outcomes are the latest snapshot per clip. Features are pre-publish measurements.",
    }
    if len(published) < 10:
        payload["warning"] = "Sample under 10 posts. Keep recommendations weak."
    return payload
