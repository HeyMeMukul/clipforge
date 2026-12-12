from __future__ import annotations

from pathlib import Path

from .config import ROOT, settings
from .db import db
from .llm import LLM
from .publish import youtube
from .util import now_iso, read_json, write_json


def _prompt() -> str:
    return (ROOT / "prompts" / "replies.md").read_text(encoding="utf-8")


def draft(post_id: int, limit: int | None = None) -> list[dict]:
    post = db().one("SELECT * FROM posts WHERE id = ?", (post_id,))
    if not post:
        raise KeyError(f"Unknown post: {post_id}")
    clip = db().one(
        "SELECT c.*, s.campaign FROM clips c JOIN sources s ON s.id = c.source_id "
        "WHERE c.id = ?",
        (post["clip_id"],),
    )
    try:
        campaign = settings.campaign(clip["campaign"]) if clip else {}
    except KeyError:
        campaign = {}
    comments = youtube.list_comments(post["platform_id"])
    open_comments = [
        c for c in comments if not c["already_replied"] and "youtube.com" not in (c["text"] or "")
    ][: limit or int(settings.get("publish.youtube.reply_limit", 8))]

    llm = LLM(settings)
    drafts: list[dict] = []
    if llm.enabled and open_comments:
        user = (
            f"VIDEO: {clip['title'] if clip else ''}\n"
            f"CAMPAIGN TONE: {campaign.get('tone', '')}\n\n"
            f"COMMENTS (JSON):\n"
            + str([{"comment_id": c["comment_id"], "text": c["text"][:300]} for c in open_comments])
        )
        try:
            data = llm.json(_prompt(), user, temperature=0.5, kind="replies")
            for item in data.get("replies", []):
                drafts.append(
                    {
                        "comment_id": str(item.get("comment_id")),
                        "action": item.get("action", "skip"),
                        "text": str(item.get("text", ""))[:280],
                        "reason": str(item.get("reason", ""))[:120],
                        "sent": False,
                    }
                )
        except Exception:  # noqa: BLE001
            drafts = []

    if not drafts:
        for c in open_comments:
            drafts.append(
                {
                    "comment_id": c["comment_id"],
                    "action": "review",
                    "text": "",
                    "reason": "LLM disabled - write manually",
                    "sent": False,
                }
            )

    out = settings.data_dir / "replies" / f"post_{post_id}.json"
    write_json(out, drafts)
    return drafts


def send(post_id: int, comment_id: str) -> dict:
    path = settings.data_dir / "replies" / f"post_{post_id}.json"
    drafts = read_json(path, [])
    item = next((d for d in drafts if d["comment_id"] == comment_id), None)
    if not item:
        raise KeyError("Draft not found. Run `clipforge replies <post_id>` first.")
    if not item.get("text") or item["action"] != "reply":
        raise RuntimeError("This draft is not sendable. Edit the text and set action='reply'.")

    today = db().one(
        "SELECT COUNT(*) AS n FROM replies WHERE date(created_at) = date('now') AND status='sent'"
    )
    limit = int(settings.get("publish.youtube.reply_limit", 8))
    if today and int(today["n"]) >= limit:
        raise RuntimeError(f"Daily reply limit reached ({limit}).")

    result = youtube.reply(comment_id, item["text"])
    db().insert(
        "replies",
        {
            "post_id": post_id,
            "comment_id": comment_id,
            "text": item["text"],
            "status": "sent",
            "created_at": now_iso(),
        },
    )
    item["sent"] = True
    write_json(path, drafts)
    return result


def manual_edit(post_id: int, comment_id: str, text: str) -> None:
    path = settings.data_dir / "replies" / f"post_{post_id}.json"
    drafts = read_json(path, [])
    for item in drafts:
        if item["comment_id"] == comment_id:
            item["text"] = text[:280]
            item["action"] = "reply"
            break
    write_json(path, drafts)
