from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import yaml
from rich.console import Console
from rich.table import Table

from . import __version__
from .config import ROOT, settings
from .db import db
from .util import ensure_dir, now_iso, read_json, slugify, write_json

console = Console()


def _prompt(name: str) -> str:
    return (ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8")


def cmd_init(_args) -> None:
    for sub in ("sources", "tmp", "credentials", "replies"):
        ensure_dir(settings.data_dir / sub)
    ensure_dir(settings.out_dir)
    db()
    console.print("[green]Initialised.[/green]")
    console.print(f"  data: {settings.data_dir}")
    console.print(f"  out:  {settings.out_dir}")
    console.print("Next: copy .env.example to .env and run `clipforge doctor`.")


def cmd_doctor(_args) -> None:
    table = Table(title="ClipForge doctor")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Detail", overflow="fold")

    def add(name: str, ok: bool, detail: str = "") -> None:
        table.add_row(name, "[green]OK[/green]" if ok else "[red]FAIL[/red]", detail)

    add("ffmpeg", shutil.which("ffmpeg") is not None, shutil.which("ffmpeg") or "install ffmpeg")
    add("ffprobe", shutil.which("ffprobe") is not None, shutil.which("ffprobe") or "install ffmpeg")

    imports = []
    for module in ("faster_whisper", "cv2", "PIL", "fastapi", "googleapiclient", "yt_dlp"):
        try:
            __import__(module)
            imports.append(module)
        except Exception:  # noqa: BLE001
            pass
    add("python deps", len(imports) == 6, ", ".join(imports) or "run pip install -e .")

    key_env = str(settings.get("llm.api_key_env", "OPENAI_API_KEY"))
    import os

    mode = str(settings.get("llm.mode", "agent")).lower()
    if mode == "agent":
        binary = shutil.which(str(settings.get("agent.binary", "opencode")))
        add("LLM mode", True, "agent (local OpenCode, no API key)")
        add("OpenCode binary", bool(binary), binary or "opencode not on PATH")
        agent_file = ROOT / ".opencode" / "agents" / f"{settings.get('agent.agent')}.md"
        add("JSON agent", agent_file.exists(), str(agent_file))
    elif mode == "api":
        add("LLM mode", True, "api")
        add("LLM key", bool(os.getenv(key_env)), f"{key_env} is {'' if os.getenv(key_env) else 'missing'}")
    else:
        add("LLM mode", True, "off (heuristics only)")

    if settings.get("publish.instagram.enabled"):
        ig_ok = bool(os.getenv("IG_USER_ID") and os.getenv("META_ACCESS_TOKEN"))
        add("Instagram", ig_ok, "IG_USER_ID + META_ACCESS_TOKEN" if ig_ok else "missing credentials")
    else:
        add("Instagram", True, "disabled (enable after Meta setup)")
    secret = settings.credentials_dir / "client_secret.json"
    token = settings.credentials_dir / "youtube_token.json"
    add("YouTube OAuth", secret.exists(), str(secret) if secret.exists() else "missing client_secret.json")
    token_ok = token.exists()
    token_detail = str(token) if token.exists() else "not authorised yet"
    if token.exists():
        try:
            from .publish.youtube import _credentials

            _credentials()
            token_detail = "valid (refreshed)"
        except Exception as exc:  # noqa: BLE001 - surface the auth failure, don't hide it
            token_ok = False
            token_detail = f"invalid: {str(exc).splitlines()[0][:140]}"
    add("YouTube token", token_ok, token_detail)

    node = shutil.which("node")
    add("Node.js 22+", bool(node), node or "install Node.js 22+ for HyperFrames")
    from . import hyperframes

    add(
        "HyperFrames",
        hyperframes.available(),
        hyperframes.version() or "run `npm install` in the repo root",
    )

    font_ok = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf").exists()
    add("caption font", font_ok, "DejaVu Sans" if font_ok else "install fonts-dejavu")

    usage = shutil.disk_usage(ROOT)
    add("free disk", usage.free > 5 * 1024**3, f"{usage.free / 1024**3:.1f} GiB free")

    try:
        campaigns = settings.campaign_keys()
        add("campaigns", bool(campaigns), ", ".join(campaigns))
    except Exception as exc:  # noqa: BLE001
        add("campaigns", False, str(exc))

    db()
    add("database", True, str(settings.db_path))
    console.print(table)


def cmd_ingest(args) -> None:
    from .ingest import ingest

    sid = ingest(args.source, args.campaign, args.title, rights=getattr(args, "rights", "unknown"))
    console.print(f"[green]Source ready:[/green] {sid}")


def cmd_transcribe(args) -> None:
    from .transcribe import transcribe

    if args.vtt:
        from .vtt import transcribe_vtt

        payload = transcribe_vtt(args.source_id, args.vtt)
        console.print(
            f"[green]VTT transcript[/green] {payload['word_count']} words, "
            f"{len(payload['segments'])} segments"
        )
        return
    transcribe(args.source_id, force=args.force)


def cmd_find(args) -> None:
    from .highlights import find_highlights
    from .styles import apply as apply_style

    if getattr(args, "style", None):
        apply_style(args.style)
    rows = find_highlights(args.source_id, top_n=args.top, min_score=args.min_score)
    table = Table(title="Ranked candidates")
    table.add_column("candidate")
    table.add_column("score")
    table.add_column("window")
    table.add_column("hook", overflow="fold")
    for row in rows:
        table.add_row(
            str(row["candidate_id"]),
            f"{row['llm_score']:.1f}",
            f"{row['start']:.1f}-{row['end']:.1f}",
            (row.get("hook") or "")[:90],
        )
    console.print(table)


def cmd_recaption(args) -> None:
    from .render import render_candidate
    from .transcribe import transcribe_window

    rows = db().query(
        "SELECT c.id, c.candidate_id, c.source_id, cand.start, cand.end, s.path AS source_path "
        "FROM clips c JOIN candidates cand ON cand.id = c.candidate_id "
        "JOIN sources s ON s.id = c.source_id WHERE c.id IN (%s) ORDER BY c.id"
        % ",".join("?" * len(args.clip_ids)),
        tuple(args.clip_ids),
    )
    if len(rows) != len(args.clip_ids):
        missing = set(args.clip_ids) - {int(r["id"]) for r in rows}
        raise SystemExit(f"Unknown clip ids: {sorted(missing)}")

    for row in rows:
        windows = transcribe_window(
            row["source_path"], float(row["start"]), float(row["end"])
        )
        out = Path(row["source_path"]).parent / f"window_{int(row['candidate_id']):04d}.json"
        write_json(out, windows)
        words = sum(len(seg["words"]) for seg in windows["segments"])
        console.print(
            f"[dim]clip {row['id']}: {words} words re-transcribed -> {out.name}[/dim]"
        )
        clip_id = render_candidate(int(row["candidate_id"]), force=True)
        console.print(f"[green]Re-rendered:[/green] id={clip_id}")


def cmd_render(args) -> None:
    from .render import render_candidate
    from .styles import apply as apply_style

    if getattr(args, "style", None):
        apply_style(args.style)
    ids: list[int] = []
    if args.candidate:
        ids = args.candidate
    elif args.source_id:
        rows = db().query(
            "SELECT id FROM candidates WHERE source_id = ? AND status != 'rendered' "
            "ORDER BY score DESC LIMIT ?",
            (args.source_id, args.top),
        )
        ids = [int(r["id"]) for r in rows]
    else:
        raise SystemExit("Pass a source id or --candidate")

    for cid in ids:
        clip_id = render_candidate(cid, force=args.force)
        console.print(f"[green]Clip ready:[/green] id={clip_id}  -> review with `clipforge review`")


def cmd_run(args) -> None:
    from .highlights import find_highlights
    from .ingest import ingest
    from .render import render_candidate
    from .styles import apply as apply_style
    from .transcribe import transcribe

    if args.style:
        apply_style(args.style)
    sid = ingest(
        args.source,
        args.campaign,
        args.title,
        rights=getattr(args, "rights", "unknown"),
    )
    transcribe(sid)
    rows = find_highlights(sid, top_n=max(args.top * 2, 6))
    rendered = []
    for row in rows:
        if len(rendered) >= args.top:
            break
        rendered.append(render_candidate(int(row["candidate_id"])))
    if not rendered:
        console.print("[yellow]No clip passed the quality bar. Try a longer source.[/yellow]")
        return
    console.print(f"[green]{len(rendered)} clip(s) ready.[/green] Run `clipforge review` then approve.")


def cmd_review(args) -> None:
    from .review_app import run

    console.print(f"[green]Review UI:[/green] http://127.0.0.1:{args.port}")
    run(port=args.port)


def cmd_publish(args) -> None:
    from .clock import next_slot_iso
    from .publisher import publish_clip

    schedule = args.schedule
    if getattr(args, "schedule_next", False):
        schedule = next_slot_iso()
        console.print(f"[dim]Scheduling on YouTube for {schedule} (next 18:30 IST)[/dim]")
    try:
        result = publish_clip(
            args.clip_id,
            platform=args.platform,
            privacy=args.privacy,
            schedule=schedule,
            force=args.force,
            variant=getattr(args, "variant", "baseline"),
            dry_run=args.dry_run,
        )
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    console.print(result)


def cmd_track(_args) -> None:
    from .analytics import report, track_youtube

    rows = track_youtube()
    console.print(f"[green]Updated[/green] {len(rows)} post(s).")
    table = Table(title="Earnings (estimated)")
    table.add_column("post")
    table.add_column("campaign")
    table.add_column("views", justify="right")
    table.add_column("est. $", justify="right")
    table.add_column("eligible")
    for row in report():
        table.add_row(
            str(row["post_id"]),
            str(row["campaign"]),
            f"{row['views']:,}",
            f"{row['est_earnings']:.2f}",
            "yes" if row["eligible"] else "below min",
        )
    console.print(table)


def cmd_submit(args) -> None:
    from . import submissions

    if args.record:
        sid = submissions.record(args.post_id, notes=args.notes)
        console.print(f"[green]Recorded submission[/green] #{sid}. Paste the link into Vyro.")
        return
    if args.status:
        submissions.set_status(args.post_id, args.status, args.notes)
        console.print("[green]Status updated.[/green]")
        return

    info = submissions.brief(args.post_id, open_browser=args.open, copy=args.copy)
    table = Table(title=f"Campaign submission brief - post {args.post_id}")
    table.add_column("Field")
    table.add_column("Value", overflow="fold")
    for key in (
        "program", "campaign", "campaign_url", "post_url", "title", "views", "min_views",
        "min_views_per_clip", "min_views_bounty", "payout_per_million", "est_earnings",
        "payout_method", "bounty_type", "post_window", "disclosure",
    ):
        table.add_row(key, str(info.get(key)))
    table.add_row("must_do", "; ".join(info.get("must_do") or []))
    table.add_row("must_not", "; ".join(info.get("must_not") or []))
    console.print(table)
    console.print(
        "\n[bold]Manual steps (do not automate this against any campaign platform):[/bold]\n"
        "  1. Open the campaign dashboard.\n"
        "  2. Paste the post URL.\n"
        "  3. Confirm #ad is visible.\n"
        "  4. Submit, then run: clipforge submit <post_id> --record\n"
    )


def cmd_replies(args) -> None:
    from . import engagement

    if args.send:
        console.print(engagement.send(args.post_id, args.send))
        return
    if args.edit:
        engagement.manual_edit(args.post_id, args.edit[0], args.edit[1])
        console.print("Draft updated.")
        return

    drafts = engagement.draft(args.post_id)
    table = Table(title=f"Comment drafts - post {args.post_id}")
    table.add_column("comment_id")
    table.add_column("action")
    table.add_column("reply", overflow="fold")
    table.add_column("reason", overflow="fold")
    for item in drafts:
        table.add_row(item["comment_id"], item["action"], item["text"], item["reason"])
    console.print(table)
    console.print("Send one with: clipforge replies <post_id> --send <comment_id>")


def cmd_agent(args) -> None:
    from .agent_bridge import AgentBridge

    bridge = AgentBridge(settings)
    if not bridge.available:
        raise SystemExit("opencode binary not found. Install it or set agent.binary.")
    if args.check:
        console.print(bridge.probe())
        return
    logs = sorted(bridge.log_dir.glob("*.result.json"))
    console.print(f"agent={bridge.agent} model={bridge.model or '(default)'} tasks={len(logs)}")
    console.print(f"logs: {bridge.log_dir}")


def cmd_audit(args) -> None:
    from .llm import LLM

    row = db().one(
        """SELECT c.*, s.campaign, s.meta AS source_meta, s.title AS source_title,
                  cand.layout, cand.score AS candidate_score, cand.why
           FROM clips c
           JOIN sources s ON s.id = c.source_id
           LEFT JOIN candidates cand ON cand.id = c.candidate_id
           WHERE c.id = ?""",
        (args.clip_id,),
    )
    if not row:
        raise SystemExit(f"Unknown clip {args.clip_id}")
    clip = dict(row)
    campaign = settings.campaign(clip["campaign"])
    payload = {
        "campaign": campaign.get("name"),
        "must_do": campaign.get("must_do", []),
        "must_not": campaign.get("must_not", []),
        "title": clip["title"],
        "hook": clip["hook"],
        "description": clip["description"],
        "duration": clip["duration"],
        "transcript": clip["transcript_text"],
        "qc": read_json(clip["qc"], {}) if clip.get("qc") else {},
        "source_title": clip.get("source_title"),
        "layout": (
            clip.get("layout")
            or (
                read_json(Path(clip["packaging"]), {}).get("layout")
                if clip.get("packaging")
                else None
            )
        ),
        "source_rights": (
            json.loads(clip["source_meta"] or "{}").get("rights", "unknown")
            if clip.get("source_meta")
            else "unknown"
        ),
    }
    prompt_name = (
        "clip_doctor_gaming"
        if str(campaign.get("prompt_profile") or "") == "gaming"
        else "clip_doctor"
    )
    result = LLM(settings).json(
        _prompt(prompt_name),
        json.dumps(payload, ensure_ascii=False),
        kind="clip_doctor",
    )
    out = Path(clip["path"]).with_suffix(".audit.json")
    write_json(out, result)
    console.print(json.dumps(result, indent=2, ensure_ascii=False))
    console.print(f"[dim]Saved {out}[/dim]")


def cmd_brief(args) -> None:
    from .llm import LLM

    source = Path(args.file).expanduser()
    if not source.exists():
        raise SystemExit(f"Brief not found: {source}")
    parsed = LLM(settings).json(
        _prompt("brief_parser"),
        source.read_text(encoding="utf-8"),
        kind="brief_parser",
    )
    key = slugify(str(args.key or parsed.get("key") or "campaign"))
    parsed["key"] = key
    path = ROOT / "config" / "campaigns.local.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = data or {}
    data.setdefault("campaigns", {})[key] = parsed
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    console.print(f"[green]Added campaign[/green] '{key}' -> {path}")
    console.print(yaml.safe_dump({key: parsed}, sort_keys=False, allow_unicode=True))


def cmd_coach(_args) -> None:
    from .lab import coach_payload
    from .llm import LLM

    payload = coach_payload()
    if payload["sample_size"] == 0:
        raise SystemExit("No published metrics yet. Post, run `clipforge track`, then coach.")
    result = LLM(settings).json(
        _prompt("virality_analyst"),
        json.dumps(payload, ensure_ascii=False),
        kind="virality_analyst",
    )
    console.print(json.dumps(result, indent=2, ensure_ascii=False))


def cmd_library(args) -> None:
    """One flat folder with every final clip, its thumbnail, and an index."""
    import csv
    import shutil
    from clipforge.publish.youtube import _build

    lib = ensure_dir(settings.out_dir / "library")
    rows = db().query(
        """SELECT c.id, c.path, c.thumb_path, c.duration, c.hook, c.title, c.status,
                  s.campaign, p.url, p.platform_id
           FROM clips c
           JOIN sources s ON s.id = c.source_id
           LEFT JOIN posts p ON p.clip_id = c.id AND p.platform = 'youtube'
           ORDER BY c.id"""
    )

    views: dict[str, str] = {}
    if not args.no_views and rows:
        try:
            yt = _build()
            ids = [r["platform_id"] for r in rows if r["platform_id"]]
            if ids:
                resp = yt.videos().list(part="statistics", id=",".join(ids)).execute()
                views = {
                    item["id"]: item["statistics"].get("viewCount", "0")
                    for item in resp.get("items", [])
                }
        except Exception as exc:  # noqa: BLE001
            console.print(f"[yellow]views unavailable:[/yellow] {type(exc).__name__}")

    index = lib / "index.csv"
    with index.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["clip", "file", "campaign", "duration", "status", "views", "url", "hook", "title"])
        for r in rows:
            src = Path(r["path"])
            if not src.exists():
                continue
            stem = f"{r['id']:03d}_{slugify(r['hook'] or r['title'] or 'clip', 40)}"
            video = lib / f"{stem}.mp4"
            if not video.exists():
                shutil.copy2(src, video)
            if r["thumb_path"] and Path(r["thumb_path"]).exists():
                thumb = lib / f"{stem}.jpg"
                if not thumb.exists():
                    shutil.copy2(r["thumb_path"], thumb)
            w.writerow([
                r["id"], video.name, r["campaign"], r["duration"], r["status"],
                views.get(r["platform_id"], ""), r["url"] or "", r["hook"] or "", r["title"] or "",
            ])

    total = len([p for p in lib.glob("*.mp4")])
    size = sum(p.stat().st_size for p in lib.glob("*.mp4")) / (1024 ** 3)
    console.print(f"[green]Library:[/green] {lib}  ({total} clips, {size:.1f} GB)")
    console.print(f"[dim]index: {index}[/dim]")


def cmd_edit(args) -> None:
    import json

    layout = json.loads(Path(args.recipe).read_text(encoding="utf-8")).get("layout")
    if layout == "stack":
        from .edit_stack import render_stack_edit

        out = render_stack_edit(args.recipe)
    else:
        from .edit import render_edit

        out = render_edit(args.recipe)
    console.print(f"[dim]upload: {out}[/dim]")


def cmd_export(args) -> None:
    from .export import export

    path = export(args.clip_id, variant=args.variant)
    console.print(f"[green]Export ready:[/green] {path}")
    console.print("Upload video.mp4 in YouTube Studio, then:")
    console.print(f"  clipforge attach {args.clip_id} <youtube-url-or-id>")


def cmd_attach(args) -> None:
    import re

    clip = db().one("SELECT * FROM clips WHERE id = ?", (args.clip_id,))
    if not clip:
        raise SystemExit(f"Unknown clip {args.clip_id}")
    raw = args.video_id.strip()
    match = re.search(r"(?:v=|shorts/|youtu\.be/|embed/)([A-Za-z0-9_-]{6,})", raw)
    video_id = match.group(1) if match else raw
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,}", video_id):
        raise SystemExit("Pass a YouTube video ID or URL.")
    db().execute(
        "DELETE FROM posts WHERE clip_id = ? AND platform = 'youtube'", (args.clip_id,)
    )
    db().insert(
        "posts",
        {
            "clip_id": args.clip_id,
            "platform": "youtube",
            "account": "manual",
            "platform_id": video_id,
            "url": f"https://youtube.com/shorts/{video_id}",
            "status": "published",
            "error": None,
            "published_at": now_iso(),
            "meta": None,
        },
    )
    db().execute("UPDATE clips SET status = 'published' WHERE id = ?", (args.clip_id,))
    console.print(f"[green]Attached[/green] {video_id} to clip {args.clip_id}. Run `clipforge track`.")


def cmd_lab(_args) -> None:
    from .lab import report

    data = report()
    if not data.get("sample_size"):
        console.print(f"[yellow]{data.get('message', 'No data yet.')}[/yellow]")
        console.print("Publish clips, run `clipforge track`, then `clipforge lab`.")
        return

    console.print(
        f"sample={data['sample_size']}  median_views={data['overall_median_views']}  "
        f"total_views={data['total_views']}"
    )
    for name, groups in data["groups"].items():
        if not groups:
            continue
        table = Table(title=name)
        table.add_column("group")
        table.add_column("n", justify="right")
        table.add_column("median views", justify="right")
        table.add_column("lift", justify="right")
        for group in groups:
            table.add_row(
                group["group"], str(group["n"]), f"{group['median_views']:,}",
                f"{group['lift_pct']:+.1f}%",
            )
        console.print(table)
    console.print(f"[dim]{data['caveat']}[/dim]")


def cmd_features(args) -> None:
    from .features import record, record_all

    if args.all:
        count = record_all()
        console.print(f"[green]Recorded features for {count} clip(s).[/green]")
        return
    if not args.clip_id:
        raise SystemExit("Pass a clip id or --all")
    console.print(json.dumps(record(args.clip_id), indent=2, ensure_ascii=False))


def cmd_study(args) -> None:
    from .study import study

    label = args.label or Path(args.source).stem
    study(args.source, label, transcript=not args.no_transcribe, force=args.force)


def cmd_style(args) -> None:
    from .styles import list_styles, load_style, summary, validate

    if not args.label:
        rows = list_styles()
        if not rows:
            console.print("[yellow]No reference studies yet.[/yellow] Run:")
            console.print("  clipforge study <url-or-file> --label <name>")
            return
        table = Table(title="Reference styles")
        table.add_column("label")
        table.add_column("duration")
        table.add_column("hook")
        for row in rows:
            table.add_row(row["label"], f"{row['duration_s']}s", row["hook"])
        console.print(table)
        return

    dna = load_style(args.label)
    if args.json:
        compact = {key: value for key, value in dna.items() if key != "evidence"}
        fmt = dict(compact.get("format") or {})
        fmt.pop("shot_list", None)
        fmt.pop("cut_times", None)
        compact["format"] = fmt
        console.print_json(data=compact)
        return
    console.print(summary(dna))
    issues = validate(dna)
    if args.validate:
        console.print("[green]valid[/green]" if not issues else f"[red]{'; '.join(issues)}[/red]")


def cmd_motion(args) -> None:
    from .motion import render_motion
    from .styles import apply as apply_style

    style = apply_style(args.style) if args.style else None
    path, qc = render_motion(
        args.clip_id, force=args.force, style=style, quality=args.quality
    )
    console.print(f"[green]Motion clip:[/green] {path}")
    console.print(
        f"  duration={qc['metrics']['duration']:.1f}s  "
        f"lufs={qc['metrics']['lufs']}  "
        f"qc={'ok' if qc['ok'] else 'FAIL'}"
    )
    console.print(f"  Review it in `clipforge review`, then publish with --variant motion.")


def cmd_clock(_args) -> None:
    from .clock import clock_line

    console.print(clock_line())


def cmd_status(_args) -> None:
    from .clock import clock_line

    counts = {
        row["status"]: row["n"]
        for row in db().query("SELECT status, COUNT(*) AS n FROM clips GROUP BY status")
    }
    sources = db().one("SELECT COUNT(*) AS n FROM sources")
    posts = db().one("SELECT COUNT(*) AS n FROM posts")
    queued = db().one("SELECT COUNT(*) AS n FROM publish_queue WHERE status='pending'")
    console.print(f"[bold]ClipForge {__version__}[/bold]")
    console.print(f"[dim]{clock_line()}[/dim]")
    console.print(f"sources: {sources['n']}   posts: {posts['n']}   queued: {queued['n']}")
    for key in ("draft", "approved", "published", "rejected"):
        console.print(f"  {key}: {counts.get(key, 0)}")


def cmd_queue(args) -> None:
    from . import queue as publish_queue

    if args.action == "add":
        if not args.clip_id:
            raise SystemExit("Usage: clipforge queue add <clip_id> --at '2026-11-26T18:30:00+05:30'")
        row = publish_queue.add(args.clip_id, args.platform, args.at or None)
        console.print(
            f"[green]Queued[/green] clip {row['clip_id']} for {row['scheduled_for']}"
        )
        return
    if args.action == "list":
        rows = publish_queue.items()
        if not rows:
            console.print("Queue is empty.")
            return
        table = Table(title="Publish queue")
        table.add_column("id")
        table.add_column("clip")
        table.add_column("title", overflow="fold")
        table.add_column("platform")
        table.add_column("scheduled (UTC)")
        table.add_column("status")
        table.add_column("attempts")
        for row in rows:
            table.add_row(
                str(row["id"]),
                str(row["clip_id"]),
                (row.get("title") or "")[:50],
                str(row["platform"]),
                str(row["scheduled_for"])[:19],
                str(row["status"]),
                str(row["attempts"]),
            )
        console.print(table)
        return
    if args.action == "cancel":
        qid = args.queue_id
        if not qid and args.clip_id:
            row = db().one(
                "SELECT id FROM publish_queue WHERE clip_id=? AND status='pending'",
                (args.clip_id,),
            )
            qid = int(row["id"]) if row else None
        if not qid:
            raise SystemExit("Pass --id <queue_id> or a pending <clip_id>.")
        publish_queue.cancel(int(qid))
        console.print(f"[yellow]Cancelled[/yellow] queue item {qid}")
        return
    if args.action == "run":
        rows = publish_queue.run_due(limit=args.limit, dry_run=args.dry_run)
        if not rows:
            console.print("Nothing due.")
            return
        for row in rows:
            state = "OK" if row["ok"] else f"FAILED: {row['error']}"
            console.print(f"queue {row['id']}: {state}")
        return
    raise SystemExit(f"Unknown queue action: {args.action}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="clipforge", description="Campaign-aware clipping pipeline")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create data dirs and database")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("doctor", help="check the environment")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("ingest", help="import a source you have the right to clip")
    p.add_argument("source")
    p.add_argument("--campaign", required=True)
    p.add_argument("--title")
    p.add_argument(
        "--rights",
        default="unknown",
        choices=["own", "official", "permission", "unknown"],
        help="why you may use this footage",
    )
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("transcribe", help="word-level transcript")
    p.add_argument("source_id")
    p.add_argument("--force", action="store_true")
    p.add_argument("--vtt", help="parse a YouTube auto-caption VTT instead of Whisper")
    p.set_defaults(func=cmd_transcribe)

    p = sub.add_parser("find", help="rank highlight windows")
    p.add_argument("source_id")
    p.add_argument("--top", type=int, default=8)
    p.add_argument("--min-score", type=float, default=None)
    p.add_argument("--style", help="reference style label from `clipforge study`")
    p.set_defaults(func=cmd_find)

    p = sub.add_parser("recaption", help="re-transcribe clip windows with Whisper and re-render")
    p.add_argument("clip_ids", nargs="+", type=int)
    p.set_defaults(func=cmd_recaption)

    p = sub.add_parser("render", help="cut, reframe, caption, thumbnail")
    p.add_argument("source_id", nargs="?")
    p.add_argument("--candidate", type=int, action="append")
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--style", help="reference style label from `clipforge study`")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("run", help="ingest -> transcribe -> find -> render")
    p.add_argument("source")
    p.add_argument("--campaign", required=True)
    p.add_argument("--title")
    p.add_argument("--top", type=int, default=2)
    p.add_argument("--style", help="reference style label from `clipforge study`")
    p.add_argument(
        "--rights",
        default="unknown",
        choices=["own", "official", "permission", "unknown"],
        help="why you may use this footage",
    )
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("review", help="local review UI")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("publish", help="upload an approved clip")
    p.add_argument("clip_id", type=int)
    p.add_argument("--platform", default="youtube", choices=["youtube", "instagram"])
    p.add_argument(
        "--variant",
        default="baseline",
        choices=["baseline", "motion"],
        help="baseline = ffmpeg captions, motion = HyperFrames render",
    )
    p.add_argument("--privacy", choices=["public", "unlisted", "private"])
    p.add_argument("--schedule", help="ISO8601 publishAt timestamp")
    p.add_argument(
        "--schedule-next",
        action="store_true",
        help="schedule directly on YouTube for the next 18:30 IST slot",
    )
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_publish)

    p = sub.add_parser("track", help="refresh views + earnings estimate")
    p.set_defaults(func=cmd_track)

    p = sub.add_parser("submit", help="Vyro submission helper (manual submit)")
    p.add_argument("post_id", type=int)
    p.add_argument("--record", action="store_true")
    p.add_argument("--status", choices=["submitted", "approved", "rejected", "paid"])
    p.add_argument("--notes", default="")
    p.add_argument("--open", action="store_true")
    p.add_argument("--copy", action="store_true")
    p.set_defaults(func=cmd_submit)

    p = sub.add_parser("replies", help="draft/send comment replies")
    p.add_argument("post_id", type=int)
    p.add_argument("--send", help="comment id to reply to")
    p.add_argument("--edit", nargs=2, metavar=("COMMENT_ID", "TEXT"))
    p.set_defaults(func=cmd_replies)

    p = sub.add_parser("agent", help="OpenCode agent bridge status/probe")
    p.add_argument("--check", action="store_true", help="run a tiny JSON probe")
    p.set_defaults(func=cmd_agent)

    p = sub.add_parser("audit", help="second-opinion QC on a rendered clip")
    p.add_argument("clip_id", type=int)
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("brief", help="parse a campaign brief into config")
    p.add_argument("file")
    p.add_argument("--key", default="")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("coach", help="weekly analytics review")
    p.set_defaults(func=cmd_coach)

    p = sub.add_parser("lab", help="feature vs outcome report")
    p.set_defaults(func=cmd_lab)

    p = sub.add_parser("library", help="one flat folder with every final clip + index")
    p.add_argument("--no-views", action="store_true", help="skip the YouTube view lookup")
    p.set_defaults(func=cmd_library)

    p = sub.add_parser("edit", help="render a paced edit from a recipe")
    p.add_argument("recipe")
    p.set_defaults(func=cmd_edit)

    p = sub.add_parser("export", help="create a manual YouTube upload pack")
    p.add_argument("clip_id", type=int)
    p.add_argument("--variant", default="baseline", choices=["baseline", "motion"])
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("attach", help="attach a manually uploaded YouTube video")
    p.add_argument("clip_id", type=int)
    p.add_argument("video_id")
    p.set_defaults(func=cmd_attach)

    p = sub.add_parser("features", help="extract or refresh clip features")
    p.add_argument("clip_id", nargs="?", type=int)
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_features)

    p = sub.add_parser("study", help="measure a reference video into a style profile")
    p.add_argument("source", help="URL or local video file")
    p.add_argument("--label", help="style name (default: file name)")
    p.add_argument("--no-transcribe", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_study)

    p = sub.add_parser("style", help="list or inspect reference style profiles")
    p.add_argument("label", nargs="?")
    p.add_argument("--json", action="store_true")
    p.add_argument("--validate", action="store_true")
    p.set_defaults(func=cmd_style)

    p = sub.add_parser("motion", help="render a HyperFrames motion variant of a clip")
    p.add_argument("clip_id", type=int)
    p.add_argument("--style", help="reference style label from `clipforge study`")
    p.add_argument(
        "--quality", default="looks", choices=["draft", "looks", "delivery"]
    )
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_motion)

    p = sub.add_parser("queue", help="durable publish queue (cron-safe)")
    p.add_argument("action", choices=["add", "list", "run", "cancel"])
    p.add_argument("clip_id", nargs="?", type=int)
    p.add_argument("--at", default="", help="ISO8601 local time, e.g. 2026-11-26T18:30:00+05:30")
    p.add_argument("--platform", default="youtube")
    p.add_argument("--id", dest="queue_id", type=int)
    p.add_argument("--limit", type=int, default=1, help="max items to publish per run")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_queue)

    p = sub.add_parser("clock", help="current IST time and next 18:30 slot")
    p.set_defaults(func=cmd_clock)

    p = sub.add_parser("status", help="pipeline counts")
    p.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Error:[/red] {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
