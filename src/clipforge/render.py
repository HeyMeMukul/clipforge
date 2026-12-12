from __future__ import annotations

from pathlib import Path

from rich.console import Console

from .captions import build_ass, build_srt
from .config import settings
from .db import db
from .features import record as record_features
from .metadata import enforce_hook_gate, generate_metadata
from .quality import measure, validate
from .reframe import plan_reframe
from .thumbnail import make_thumbnails
from .util import ensure_dir, now_iso, read_json, run, slugify, write_json

console = Console()


def _ass_filter(path: Path) -> str:
    safe = str(path).replace("\\", "/").replace("'", "\\'")
    return f"ass=filename='{safe}'"


def _filtergraph(plan: dict, ass_path: Path | None) -> str:
    ass = f",{_ass_filter(ass_path)}" if ass_path else ""
    mode = plan["mode"]
    if mode == "split":
        tw, th = plan.get("top_crop_w", 1080), plan.get("top_crop_h", 1080)
        tx, ty = plan.get("top_crop_x", 0), plan.get("top_crop_y", 0)
        bw, bh = plan.get("bot_crop_w", 640), plan.get("bot_crop_h", 480)
        bx, by = plan.get("bot_crop_x", 0), plan.get("bot_crop_y", 0)
        top_h = int(plan.get("top_h", 1080))
        bottom_h = int(plan.get("bottom_h", 1920 - top_h))
        return (
            f"[0:v]crop={tw}:{th}:{tx}:{ty},scale=1080:{top_h}:force_original_aspect_ratio=increase,crop=1080:{top_h},setsar=1[top];"
            f"[0:v]crop={bw}:{bh}:{bx}:{by},scale=1080:{bottom_h}:force_original_aspect_ratio=increase,crop=1080:{bottom_h},setsar=1[bot];"
            f"[top][bot]vstack=inputs=2{ass}[v]"
        )
    if mode == "facecam":
        return (
            f"[0:v]crop={plan['crop_w']}:{plan['crop_h']}:{plan['crop_x']}:{plan['crop_y']},"
            f"scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,setsar=1{ass}[v]"
        )
    if mode in {"face", "center"}:
        content = (
            f"crop={plan['content_crop']},"
            if plan.get("content_crop")
            else ""
        )
        return (
            f"[0:v]{content}crop={plan['crop_w']}:{plan['crop_h']}:{plan['crop_x']}:0,"
            f"scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,setsar=1{ass}[v]"
        )
    if mode == "blur":
        return (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,gblur=sigma=38[b];"
            "[fg]scale=1080:-2[f];"
            f"[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1{ass}[v]"
        )
    return (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        f"crop=1080:1920,setsar=1{ass}[v]"
    )


def _words_for(payload: dict, start: float, end: float) -> list[dict]:
    words: list[dict] = []
    for segment in payload.get("segments", []):
        for word in segment.get("words", []):
            if word["end"] <= start or word["start"] >= end:
                continue
            words.append(
                {
                    "start": max(0.0, word["start"] - start),
                    "end": max(0.0, min(word["end"], end) - start),
                    "word": word["word"],
                }
            )
    return words


def base_render(candidate_id: int, *, force: bool = False) -> Path:
    """Reframe + loudness-normalise a candidate without burned captions or hook.

    This is the clean plate for the HyperFrames motion renderer: all the
    geometry (face/center/blur/split) stays in ffmpeg, and every moving overlay
    is authored in HTML.
    """
    cand = db().one("SELECT * FROM candidates WHERE id = ?", (candidate_id,))
    if not cand:
        raise KeyError(f"Unknown candidate: {candidate_id}")
    source = db().one("SELECT * FROM sources WHERE id = ?", (cand["source_id"],))
    if not source:
        raise KeyError(f"Unknown source: {cand['source_id']}")

    campaign = settings.campaign(source["campaign"])
    out_dir = ensure_dir(settings.out_dir / slugify(campaign.get("name") or source["campaign"]))
    stem = f"clip_{candidate_id:04d}"
    out_path = out_dir / f"{stem}.base.mp4"
    if out_path.exists() and not force:
        return out_path

    start, end = float(cand["start"]), float(cand["end"])
    duration = end - start
    mode = campaign.get("reframe") or settings.get("render.reframe", "auto")
    cand_layout = dict(cand).get("layout")
    if str(mode).lower() == "auto" and cand_layout:
        mode = cand_layout
    plan = plan_reframe(
        source["path"],
        start,
        duration,
        str(mode),
        split_top_height=int(campaign.get("split_top_height", 1080)),
    )

    graph = _filtergraph(plan, None)
    audio = "[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}",
        "-i", source["path"],
        "-t", f"{duration:.3f}",
        "-filter_complex", graph + ";" + audio,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264",
        "-preset", str(settings.get("render.preset", "veryfast")),
        "-crf", "12",  # clean intermediate; HyperFrames re-encodes the final
        "-pix_fmt", "yuv420p",
        "-r", str(settings.get("render.fps", 30)),
        "-g", "30", "-keyint_min", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        str(out_path),
    ]
    console.print(f"[dim]Base plate {out_path.name} ({plan['mode']}, {duration:.1f}s)...[/dim]")
    run(cmd, timeout=60 * 30)
    return out_path


def _prior_metadata(existing, campaign: dict | None = None) -> dict | None:
    """Re-renders must not churn titles/hooks a human already reviewed."""
    if not existing or not existing["title"]:
        return None
    pack = read_json(Path(existing["packaging"]), {}) if existing["packaging"] else {}
    hook = existing["hook"] or pack.get("hook") or ""
    cover = pack.get("cover_text") or hook
    if campaign:
        hook = enforce_hook_gate(hook, campaign)
        cover = enforce_hook_gate(cover, campaign)
    return {
        "title": existing["title"],
        "hook": hook,
        "cover_text": cover,
        "description": existing["description"] or "",
        "hashtags": existing["hashtags"] or "",
        "title_variants": pack.get("title_variants", []),
        "hook_variants": pack.get("hook_variants", []),
        "disclosure": pack.get("disclosure") or settings.get("project.disclosure", "#ad"),
    }


def render_candidate(candidate_id: int, *, force: bool = False) -> int:
    cand = db().one("SELECT * FROM candidates WHERE id = ?", (candidate_id,))
    if not cand:
        raise KeyError(f"Unknown candidate: {candidate_id}")
    source = db().one("SELECT * FROM sources WHERE id = ?", (cand["source_id"],))
    if not source:
        raise KeyError(f"Unknown source: {cand['source_id']}")

    existing = db().one("SELECT * FROM clips WHERE candidate_id = ?", (candidate_id,))
    if existing and Path(existing["path"]).exists() and not force:
        return int(existing["id"])

    campaign = settings.campaign(source["campaign"])
    campaign_slug = slugify(campaign.get("name") or source["campaign"])
    out_dir = ensure_dir(settings.out_dir / campaign_slug)
    stem = f"clip_{candidate_id:04d}"

    start, end = float(cand["start"]), float(cand["end"])
    duration = end - start

    # A window transcript (Whisper re-run for this cut) beats full-source auto-captions.
    # Gaming sources are long Hinglish VODs: the base full-source pass mangles short
    # reaction windows, so re-transcribe each cut with the larger window model.
    source_dir = Path(source["path"]).parent
    window_path = source_dir / f"window_{candidate_id:04d}.json"
    full_payload = read_json(source_dir / "transcript.json", {})
    profile = str(campaign.get("prompt_profile") or "")
    if not window_path.exists() and (
        full_payload.get("parser") == "youtube-vtt" or profile == "gaming"
    ):
        from .transcribe import transcribe_window

        write_json(window_path, transcribe_window(source["path"], start, end))

    windowed = window_path.exists()
    payload = read_json(window_path, {}) if windowed else full_payload
    words = _words_for(payload, 0.0, duration) if windowed else _words_for(payload, start, end)
    if len(words) < 5 and str(campaign.get("prompt_profile") or "") != "gaming":
        raise RuntimeError("Not enough word timestamps in this window; pick another candidate.")

    # Use the words that are actually inside the cut. Using whole segments here
    # leaks text past the out-point into QC, the audit and duplicate detection.
    transcript_text = " ".join(w["word"] for w in words).strip()

    meta = _prior_metadata(existing, campaign) or generate_metadata(
        transcript_text,
        campaign,
        cand["hook"] or cand["title"] or "",
        source_title=source["title"] or "",
    )
    hook = meta["hook"]
    cover = meta.get("cover_text") or hook
    cand_layout = dict(cand).get("layout")

    ass_path = out_dir / f"{stem}.ass"
    srt_path = out_dir / f"{stem}.srt"
    build_srt(words, srt_path)

    mode = campaign.get("reframe") or settings.get("render.reframe", "auto")
    if str(mode).lower() == "auto" and cand_layout:
        mode = cand_layout
    plan = plan_reframe(
        source["path"],
        start,
        duration,
        str(mode),
        split_top_height=int(campaign.get("split_top_height", 1080)),
    )
    caption_y = None
    if plan["mode"] == "split":
        caption_y = max(240, int(plan.get("top_h", 1080)) - 110)
    build_ass(words, hook, ass_path, duration, caption_y=caption_y)

    out_path = out_dir / f"{stem}.mp4"
    graph = _filtergraph(plan, ass_path)
    audio = "[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}",
        "-i", source["path"],
        "-t", f"{duration:.3f}",
        "-filter_complex", graph + ";" + audio,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264",
        "-preset", str(settings.get("render.preset", "veryfast")),
        "-crf", str(settings.get("render.crf", 18)),
        "-pix_fmt", "yuv420p",
        "-r", str(settings.get("render.fps", 30)),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        str(out_path),
    ]
    console.print(f"[dim]Rendering {out_path.name} ({plan['mode']}, {duration:.1f}s)...[/dim]")
    run(cmd, timeout=60 * 30)

    thumbs = make_thumbnails(
        str(out_path), cover, out_dir, int(settings.get("render.thumbnail_count", 3)), stem
    )
    metrics = measure(out_path)
    campaign_disclosure = campaign["disclosure"] if "disclosure" in campaign else None
    qc = validate(
        metrics,
        meta["title"],
        meta["description"],
        meta["hashtags"],
        transcript_text,
        exclude_clip_id=int(existing["id"]) if existing else None,
        disclosure=campaign_disclosure,
        hook=hook,
    )
    qc["reframe"] = plan

    packaging = write_json(
        out_dir / f"{stem}.packaging.json",
        {
            "title": meta["title"],
            "hook": hook,
            "cover_text": cover,
            "description": meta["description"],
            "hashtags": meta["hashtags"],
            "title_variants": meta.get("title_variants", []),
            "hook_variants": meta.get("hook_variants", []),
            "disclosure": meta.get("disclosure"),
        },
    )

    style_label = settings.get("style_label") or (
        existing["style_label"] if existing and "style_label" in existing.keys() else None
    )
    data = {
        "candidate_id": candidate_id,
        "source_id": source["id"],
        "path": str(out_path),
        "srt_path": str(srt_path),
        "ass_path": str(ass_path),
        "thumb_path": str(thumbs[0]),
        "duration": round(duration, 2),
        "hook": hook,
        "title": meta["title"],
        "description": meta["description"],
        "hashtags": meta["hashtags"],
        "transcript_text": transcript_text,
        "status": "draft",
        "qc": str(write_json(out_dir / f"{stem}.qc.json", qc)),
        "packaging": str(packaging),
        "style_label": style_label,
        "created_at": now_iso(),
    }

    db().execute(
        """INSERT INTO clips
           (candidate_id, source_id, path, srt_path, ass_path, thumb_path, duration, hook,
            title, description, hashtags, transcript_text, status, qc, packaging,
            style_label, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(candidate_id) DO UPDATE SET
             path=excluded.path, srt_path=excluded.srt_path, ass_path=excluded.ass_path,
             thumb_path=excluded.thumb_path, duration=excluded.duration, hook=excluded.hook,
             title=excluded.title, description=excluded.description, hashtags=excluded.hashtags,
             transcript_text=excluded.transcript_text, qc=excluded.qc,
             packaging=excluded.packaging, style_label=excluded.style_label""",
        (
            data["candidate_id"], data["source_id"], data["path"], data["srt_path"],
            data["ass_path"], data["thumb_path"], data["duration"], data["hook"],
            data["title"], data["description"], data["hashtags"], data["transcript_text"],
            data["status"], data["qc"], data["packaging"], data["style_label"],
            data["created_at"],
        ),
    )
    db().execute("UPDATE candidates SET status = 'rendered' WHERE id = ?", (candidate_id,))
    clip = db().one("SELECT id FROM clips WHERE candidate_id = ?", (candidate_id,))
    record_features(int(clip["id"]))

    flag = "[green]QC OK[/green]" if qc["ok"] else f"[red]QC FAIL[/red] {qc['issues']}"
    console.print(f"  {flag}  warnings={qc['warnings']}")
    return int(clip["id"])
