from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from pathlib import Path

from ..config import settings
from ..db import db


def _credentials():
    from google.auth.exceptions import RefreshError
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request

    scopes = [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.force-ssl",
        "https://www.googleapis.com/auth/yt-analytics.readonly",
    ]
    token_path = settings.credentials_dir / "youtube_token.json"
    secret_path = settings.credentials_dir / "client_secret.json"

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), scopes)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                # A revoked/expired refresh token must fall through to a fresh consent
                # flow, not crash with invalid_grant and leave the user stuck.
                creds = None
        if not creds or not creds.valid:
            if not secret_path.exists():
                raise FileNotFoundError(
                    f"Missing {secret_path}. Follow docs/CREDENTIALS.md to create a Google "
                    "OAuth desktop client, then save the JSON there."
                )
            from google_auth_oauthlib.flow import InstalledAppFlow

            flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), scopes)
            creds = flow.run_local_server(port=0, prompt="consent")
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _build():
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=_credentials(), cache_discovery=False)


def _analytics():
    from googleapiclient.discovery import build

    return build("youtubeAnalytics", "v2", credentials=_credentials(), cache_discovery=False)


def _today_count() -> int:
    """Count posts made on today's date in the project timezone (not UTC)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(str(settings.get("project.timezone", "Asia/Kolkata")))
    today = datetime.now(tz).date()
    rows = db().query(
        "SELECT published_at FROM posts WHERE platform = 'youtube' AND published_at IS NOT NULL"
    )
    count = 0
    for row in rows:
        try:
            stamp = datetime.fromisoformat(str(row["published_at"]))
        except ValueError:
            continue
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=tz)
        if stamp.astimezone(tz).date() == today:
            count += 1
    return count


def upload(
    clip: dict,
    *,
    privacy: str | None = None,
    publish_at: str | None = None,
    dry_run: bool = False,
) -> dict:
    limit = int(settings.get("publish.youtube.daily_limit", 2))
    # Every upload consumes API quota *now*, even when publishAt is in the future.
    # The old "scheduled ahead doesn't count" exemption is what let a queue push
    # 10 uploads in 13 minutes and then die on uploadLimitExceeded.
    if _today_count() >= limit and not dry_run:
        raise RuntimeError(
            f"YouTube daily upload limit reached ({limit}). "
            "Schedule the rest for tomorrow; do not raise the limit to force volume."
        )

    description = clip["description"] or ""
    if "#shorts" not in description.lower():
        description = description.rstrip() + "\n\n#Shorts"

    body = {
        "snippet": {
            "title": clip["title"],
            "description": description,
            "tags": [h.lstrip("#") for h in (clip["hashtags"] or "").split()],
            "categoryId": str(settings.get("publish.youtube.category_id", "24")),
            "defaultLanguage": "en",
        },
        "status": {
            "privacyStatus": privacy or str(settings.get("publish.youtube.privacy", "public")),
            "selfDeclaredMadeForKids": bool(settings.get("publish.youtube.made_for_kids", False)),
            "containsSyntheticMedia": bool(settings.get("publish.youtube.synthetic_media", False)),
        },
    }
    if publish_at:
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at

    if dry_run:
        return {"dry_run": True, "body": body, "file": clip["path"]}

    from googleapiclient.http import MediaFileUpload

    yt = _build()
    media = MediaFileUpload(clip["path"], chunksize=-1, resumable=True, mimetype="video/mp4")
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()
    video_id = response["id"]

    # YouTube occasionally reports an id that does not resolve; fall back to the
    # newest upload with the same title so posts/thumbnails never point at a ghost.
    try:
        found = yt.videos().list(part="id", id=video_id).execute().get("items", [])
        if not found:
            ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
            uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
            recent = yt.playlistItems().list(
                part="snippet", playlistId=uploads, maxResults=5
            ).execute().get("items", [])
            wanted = (body["snippet"]["title"] or "").strip()
            for item in recent:
                if (item["snippet"].get("title") or "").strip() == wanted:
                    video_id = item["snippet"]["resourceId"]["videoId"]
                    break
    except Exception:  # noqa: BLE001 - verification is best effort
        pass

    actual_privacy = (response.get("status") or {}).get("privacyStatus")
    warning = None
    if actual_privacy == "private" and body["status"]["privacyStatus"] != "private":
        warning = (
            "YouTube forced this upload to private. The Google Cloud project has not passed "
            "the YouTube API compliance audit. Use `clipforge export` + manual upload, or wait "
            "for the audit. See docs/YOUTUBE_AUDIT.md."
        )

    # Custom thumbnail (Shorts support it). Failure here must never block the post.
    thumbnail_state = "none"
    thumb = clip.get("thumb_path")
    if thumb and Path(thumb).exists():
        try:
            yt.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb, mimetype="image/jpeg"),
            ).execute()
            thumbnail_state = "set"
        except Exception as exc:  # noqa: BLE001 - cosmetic, never fatal
            thumbnail_state = f"failed: {type(exc).__name__}"
            warning = f"{warning + ' | ' if warning else ''}thumbnail not set ({thumbnail_state})"

    db().execute("DELETE FROM posts WHERE clip_id = ? AND platform = 'youtube'", (clip["id"],))
    db().insert(
        "posts",
        {
            "clip_id": clip["id"],
            "platform": "youtube",
            "account": "default",
            "platform_id": video_id,
            "url": f"https://youtube.com/shorts/{video_id}",
            "status": "published",
            "error": None,
            "published_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "meta": json.dumps(
                {
                    "variant": clip.get("variant", "baseline"),
                    "requested_privacy": body["status"]["privacyStatus"],
                    "actual_privacy": actual_privacy,
                    "publish_at": publish_at,
                    "thumbnail": thumbnail_state,
                }
            ),
        },
    )
    db().execute("UPDATE clips SET status = 'published' WHERE id = ?", (clip["id"],))
    result = {"video_id": video_id, "url": f"https://youtube.com/shorts/{video_id}"}
    if warning:
        result["warning"] = warning
        result["privacy"] = actual_privacy
    return result


def stats(video_ids: list[str]) -> dict[str, dict]:
    if not video_ids:
        return {}
    yt = _build()
    out: dict[str, dict] = {}
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i : i + 50]
        resp = yt.videos().list(part="statistics,status", id=",".join(chunk)).execute()
        for item in resp.get("items", []):
            s = item.get("statistics", {})
            out[item["id"]] = {
                "views": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)),
                "comments": int(s.get("commentCount", 0)),
                "privacy": item.get("status", {}).get("privacyStatus"),
            }
    return out


def retention(video_ids: list[str], days: int = 28) -> dict[str, dict]:
    """Per-video retention metrics from the YouTube Analytics API."""
    if not video_ids:
        return {}
    try:
        yta = _analytics()
    except Exception:  # noqa: BLE001 - not authorised yet
        return {}
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days)
    out: dict[str, dict] = {}
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i : i + 50]
        try:
            resp = yta.reports().query(
                ids="channel==MINE",
                startDate=start.isoformat(),
                endDate=end.isoformat(),
                metrics=(
                    "views,averageViewDuration,averageViewPercentage,"
                    "shares,subscribersGained"
                ),
                dimensions="video",
                filters="video==" + ",".join(chunk),
                maxResults=200,
            ).execute()
        except Exception:  # noqa: BLE001 - analytics scope/API not ready
            continue
        headers = [h["name"] for h in resp.get("columnHeaders", [])]
        for row in resp.get("rows", []):
            item = dict(zip(headers, row))
            video_id = item.get("video")
            if not video_id:
                continue
            out[video_id] = {
                "views": int(item.get("views", 0) or 0),
                "avg_view_duration": float(item.get("averageViewDuration", 0) or 0),
                "avg_view_pct": float(item.get("averageViewPercentage", 0) or 0),
                "shares": int(item.get("shares", 0) or 0),
                "follows": int(item.get("subscribersGained", 0) or 0),
            }
    return out


def list_comments(video_id: str, max_results: int = 50) -> list[dict]:
    yt = _build()
    resp = yt.commentThreads().list(
        part="snippet,replies",
        videoId=video_id,
        maxResults=max_results,
        order="time",
        textFormat="plainText",
    ).execute()
    out: list[dict] = []
    for thread in resp.get("items", []):
        top = thread["snippet"]["topLevelComment"]
        snippet = top["snippet"]
        replies = thread.get("replies", {}).get("comments", [])
        out.append(
            {
                "comment_id": top["id"],
                "author": snippet.get("authorDisplayName"),
                "text": snippet.get("textDisplay"),
                "like_count": snippet.get("likeCount", 0),
                "published_at": snippet.get("publishedAt"),
                "already_replied": len(replies) > 0,
            }
        )
    return out


def reply(comment_id: str, text: str) -> dict:
    yt = _build()
    return yt.comments().insert(
        part="snippet",
        body={"snippet": {"parentId": comment_id, "textOriginal": text}},
    ).execute()
