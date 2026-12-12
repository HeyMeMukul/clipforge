from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import ROOT, settings
from .db import db
from .publish import instagram, youtube
from .util import read_json

app = FastAPI(title="ClipForge Review")
templates = Jinja2Templates(directory=str(ROOT / "templates"))

if settings.out_dir.exists():
    app.mount("/media", StaticFiles(directory=str(settings.out_dir)), name="media")


def media_url(path: str | None) -> str:
    if not path:
        return ""
    try:
        rel = Path(path).resolve().relative_to(settings.out_dir.resolve())
    except ValueError:
        return ""
    return "/media/" + quote(rel.as_posix())


templates.env.globals["media_url"] = media_url


def _clip_rows(status: str) -> list[dict]:
    rows = db().query(
        """SELECT c.*, s.campaign, s.title AS source_title, cand.score, cand.why
           FROM clips c
           JOIN sources s ON s.id = c.source_id
           LEFT JOIN candidates cand ON cand.id = c.candidate_id
           WHERE c.status = ?
           ORDER BY c.id DESC""",
        (status,),
    )
    out = []
    for row in rows:
        item = dict(row)
        qc_path = item.get("qc")
        item["qc_data"] = read_json(qc_path) if qc_path and Path(qc_path).exists() else {}
        item["thumb_url"] = media_url(item.get("thumb_path"))
        item["video_url"] = media_url(item.get("path"))
        item["motion_url"] = media_url(item.get("motion_path"))
        out.append(item)
    return out


@app.get("/", response_class=HTMLResponse)
def index(request: Request, status: str = "draft"):
    counts = {
        row["status"]: row["n"]
        for row in db().query("SELECT status, COUNT(*) AS n FROM clips GROUP BY status")
    }
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "clips": _clip_rows(status),
            "status": status,
            "counts": counts,
        },
    )


@app.get("/clip/{clip_id}", response_class=HTMLResponse)
def clip_detail(request: Request, clip_id: int, error: str | None = None, ok: str | None = None):
    row = db().one(
        """SELECT c.*, s.campaign, s.title AS source_title, cand.score, cand.why
           FROM clips c JOIN sources s ON s.id = c.source_id
           LEFT JOIN candidates cand ON cand.id = c.candidate_id
           WHERE c.id = ?""",
        (clip_id,),
    )
    if not row:
        return RedirectResponse("/", status_code=303)
    clip = dict(row)
    clip["qc_data"] = read_json(clip["qc"]) if clip.get("qc") and Path(clip["qc"]).exists() else {}
    clip["video_url"] = media_url(clip["path"])
    clip["thumb_url"] = media_url(clip["thumb_path"])
    clip["motion_url"] = media_url(clip.get("motion_path"))
    motion_qc_path = (
        Path(clip["motion_path"]).with_suffix(".motion.qc.json")
        if clip.get("motion_path")
        else None
    )
    clip["motion_qc_data"] = (
        read_json(motion_qc_path)
        if motion_qc_path and motion_qc_path.exists()
        else {}
    )

    thumbs = []
    if clip.get("path"):
        stem = Path(clip["path"]).with_suffix("")
        for idx in range(1, 4):
            candidate = Path(f"{stem}.thumb_{idx}.jpg")
            if candidate.exists():
                thumbs.append({"url": media_url(str(candidate)), "path": str(candidate), "n": idx})

    posts = [dict(p) for p in db().query("SELECT * FROM posts WHERE clip_id = ?", (clip_id,))]
    return templates.TemplateResponse(
        request,
        "clip.html",
        {
            "clip": clip,
            "thumbs": thumbs,
            "posts": posts,
            "error": error,
            "ok": ok,
        },
    )


@app.post("/clip/{clip_id}/save")
def save(
    clip_id: int,
    title: str = Form(...),
    hook: str = Form(""),
    description: str = Form(...),
    hashtags: str = Form(""),
    thumb_path: str = Form(""),
):
    db().execute(
        "UPDATE clips SET title=?, hook=?, description=?, hashtags=?, thumb_path=COALESCE(NULLIF(?,''), thumb_path) WHERE id=?",
        (title.strip(), hook.strip(), description.strip(), hashtags.strip(), thumb_path, clip_id),
    )
    return RedirectResponse(f"/clip/{clip_id}?ok=Saved", status_code=303)


@app.post("/clip/{clip_id}/approve")
def approve(
    clip_id: int,
    title: str | None = Form(None),
    hook: str | None = Form(None),
    description: str | None = Form(None),
    hashtags: str | None = Form(None),
    thumb_path: str | None = Form(None),
):
    if title is not None:
        db().execute(
            "UPDATE clips SET title=?, hook=?, description=?, hashtags=?, "
            "thumb_path=COALESCE(NULLIF(?,''), thumb_path) WHERE id=?",
            (title.strip(), (hook or "").strip(), (description or "").strip(),
             (hashtags or "").strip(), thumb_path or "", clip_id),
        )
    db().execute("UPDATE clips SET status='approved' WHERE id=?", (clip_id,))
    nxt = db().one("SELECT id FROM clips WHERE status='draft' AND id > ? ORDER BY id LIMIT 1", (clip_id,))
    return RedirectResponse(f"/clip/{nxt['id']}" if nxt else "/?status=draft", status_code=303)


@app.post("/clip/{clip_id}/reject")
def reject(clip_id: int):
    db().execute("UPDATE clips SET status='rejected' WHERE id=?", (clip_id,))
    nxt = db().one("SELECT id FROM clips WHERE status='draft' AND id > ? ORDER BY id LIMIT 1", (clip_id,))
    return RedirectResponse(f"/clip/{nxt['id']}" if nxt else "/?status=draft", status_code=303)


@app.post("/clip/{clip_id}/publish")
def publish(clip_id: int, platform: str = Form("youtube"), variant: str = Form("baseline")):
    row = db().one(
        "SELECT c.*, s.campaign AS source_campaign FROM clips c "
        "JOIN sources s ON s.id = c.source_id WHERE c.id = ?",
        (clip_id,),
    )
    if not row:
        return RedirectResponse("/", status_code=303)
    if variant == "motion":
        motion = row["motion_path"]
        if not motion or not Path(motion).exists():
            return RedirectResponse(
                f"/clip/{clip_id}?error=No motion variant. Run clipforge motion {clip_id}.",
                status_code=303,
            )
        qc_path = Path(motion).with_suffix(".motion.qc.json")
        qc = read_json(qc_path, {}) if qc_path.exists() else {}
        if qc and not qc.get("ok"):
            return RedirectResponse(
                f"/clip/{clip_id}?error=Motion QC failed: {quote('; '.join(qc.get('issues') or []))}",
                status_code=303,
            )
    existing = db().one(
        "SELECT id FROM posts WHERE clip_id = ? AND platform = ?", (clip_id, platform)
    )
    if existing:
        return RedirectResponse(
            f"/clip/{clip_id}?error=Already published to {platform}.", status_code=303
        )
    if row["status"] not in ("approved", "published"):
        return RedirectResponse(
            f"/clip/{clip_id}?error=Approve the clip before publishing.", status_code=303
        )
    campaign = settings.campaign(row["source_campaign"])
    audit = read_json(Path(row["path"]).with_suffix(".audit.json"), {})
    if campaign.get("require_audit", True) and not audit:
        return RedirectResponse(
            f"/clip/{clip_id}?error=Run clipforge audit {clip_id} before publishing.",
            status_code=303,
        )
    if audit.get("verdict") in {"fix", "reject"}:
        return RedirectResponse(
            f"/clip/{clip_id}?error=Audit verdict is {audit.get('verdict')}. Fix it first.",
            status_code=303,
        )
    clip = dict(row)
    clip["variant"] = variant
    if variant == "motion":
        clip["path"] = clip["motion_path"]
    try:
        if platform == "youtube":
            result = youtube.upload(clip)
            ok = f"Published: {result.get('url')}"
            if result.get("warning"):
                ok += f" — {result['warning']}"
        elif platform == "instagram":
            if not settings.get("publish.instagram.enabled"):
                raise RuntimeError(
                    "Instagram publishing is disabled. Set publish.instagram.enabled: true "
                    "after the Meta setup."
                )
            result = instagram.publish_reel(clip["path"], clip["description"])
            instagram.record_post(
                clip["id"], result["media_id"], result["url"], variant=variant
            )
            ok = f"Published: {result.get('url')}"
        else:
            raise RuntimeError(f"Platform '{platform}' is not supported.")
    except Exception as exc:  # noqa: BLE001
        return RedirectResponse(
            f"/clip/{clip_id}?error={quote(str(exc)[:400])}", status_code=303
        )
    return RedirectResponse(f"/clip/{clip_id}?ok={quote(ok)}", status_code=303)


def run(port: int = 8765) -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
