#!/usr/bin/env python3
"""Verify the YouTube and Instagram credentials before the first post."""
from __future__ import annotations

import os

import httpx

from clipforge.publish import youtube


def check_youtube() -> None:
    print("YouTube")
    try:
        yt = youtube._build()
        resp = yt.channels().list(part="snippet,statistics", mine=True).execute()
        items = resp.get("items", [])
        if not items:
            print("  no channel on this Google account")
        for item in items:
            stats = item.get("statistics", {})
            print(
                f"  channel: {item['snippet']['title']}  id={item['id']}  "
                f"subs={stats.get('subscriberCount', 'hidden')}"
            )
    except Exception as exc:  # noqa: BLE001
        print(f"  ERROR: {exc}")
        return

    try:
        yta = youtube._analytics()
        yta.reports().query(
            ids="channel==MINE",
            startDate="2020-01-01",
            endDate="2020-01-07",
            metrics="views",
        ).execute()
        print("  analytics: authorised")
    except Exception as exc:  # noqa: BLE001
        print(f"  analytics: ERROR: {str(exc)[:300]}")


def check_instagram() -> None:
    print("Instagram")
    user_id = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("META_ACCESS_TOKEN", "").strip()
    if not user_id or not token:
        print("  missing IG_USER_ID / META_ACCESS_TOKEN in .env")
        return
    try:
        resp = httpx.get(
            f"https://graph.facebook.com/v23.0/{user_id}",
            params={"fields": "username,account_type", "access_token": token},
            timeout=30,
        )
        print(f"  {resp.status_code} {resp.text[:400]}")
    except Exception as exc:  # noqa: BLE001
        print(f"  ERROR: {exc}")


if __name__ == "__main__":
    check_youtube()
    print()
    check_instagram()
