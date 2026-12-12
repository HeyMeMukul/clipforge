from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

from ..db import db
from ..util import now_iso

GRAPH = "https://graph.facebook.com/v23.0"
RUPLOAD = "https://rupload.facebook.com/ig-api-upload/v23.0"


def _creds() -> tuple[str, str]:
    user_id = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("META_ACCESS_TOKEN", "").strip()
    if not user_id or not token:
        raise RuntimeError("Set IG_USER_ID and META_ACCESS_TOKEN in .env (see docs/CREDENTIALS.md).")
    return user_id, token


def _check(resp: httpx.Response, step: str) -> dict:
    if resp.status_code >= 400:
        raise RuntimeError(f"Instagram {step} failed {resp.status_code}: {resp.text[:900]}")
    return resp.json()


def publish_reel(video_path: str | Path, caption: str, *, dry_run: bool = False) -> dict:
    """Uploads a local MP4 via Meta's resumable Reels endpoint."""
    user_id, token = _creds()
    path = Path(video_path)
    if dry_run:
        return {"dry_run": True, "file": str(path), "caption": caption[:200]}

    with httpx.Client(timeout=300) as client:
        container = _check(
            client.post(
                f"{GRAPH}/{user_id}/media",
                data={
                    "media_type": "REELS",
                    "upload_type": "resumable",
                    "caption": caption,
                    "share_to_feed": "true",
                    "access_token": token,
                },
            ),
            "container",
        )
        container_id = container["id"]

        with path.open("rb") as fh:
            upload = client.post(
                f"{RUPLOAD}/{container_id}",
                headers={
                    "Authorization": f"OAuth {token}",
                    "offset": "0",
                    "file_size": str(path.stat().st_size),
                    "Content-Type": "application/octet-stream",
                },
                content=fh.read(),
            )
        _check(upload, "upload")

        for _ in range(45):
            status = _check(
                client.get(
                    f"{GRAPH}/{container_id}",
                    params={"fields": "status_code,status", "access_token": token},
                ),
                "status",
            )
            code = status.get("status_code")
            if code == "FINISHED":
                break
            if code == "ERROR":
                raise RuntimeError(f"Instagram container error: {status}")
            time.sleep(2)
        else:
            raise RuntimeError("Instagram container did not finish processing in 90s.")

        published = _check(
            client.post(
                f"{GRAPH}/{user_id}/media_publish",
                data={"creation_id": container_id, "access_token": token},
            ),
            "publish",
        )
        media_id = published["id"]
        info = _check(
            client.get(f"{GRAPH}/{media_id}", params={"fields": "permalink", "access_token": token}),
            "permalink",
        )

    return {"media_id": media_id, "url": info.get("permalink", "")}


def record_post(clip_id: int, media_id: str, url: str, variant: str = "baseline") -> None:
    db().execute("DELETE FROM posts WHERE clip_id = ? AND platform = 'instagram'", (clip_id,))
    db().insert(
        "posts",
        {
            "clip_id": clip_id,
            "platform": "instagram",
            "account": "default",
            "platform_id": media_id,
            "url": url,
            "status": "published",
            "error": None,
            "published_at": now_iso(),
            "meta": json.dumps({"variant": variant}),
        },
    )
    db().execute("UPDATE clips SET status = 'published' WHERE id = ?", (clip_id,))
