"""Render a ClipForge clip as a HyperFrames motion composition.

The ffmpeg path bakes captions and the hook into the pixels. This path keeps
the geometry work in ffmpeg (``base_render``) and authors every moving overlay
in HTML: the hook, word-timed captions, and a progress bar. HyperFrames seeks
the paused timeline frame by frame, so the render is deterministic.

The composition is intentionally dependency-free: a small custom ``seek``
timeline replaces GSAP, so the project renders offline and the file stays
readable.
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
from pathlib import Path

from rich.console import Console

from . import hyperframes
from .captions import caption_groups
from .config import settings
from .db import db
from .quality import measure, validate
from .render import _words_for, base_render
from .util import clamp, ensure_dir, ffprobe, now_iso, read_json, write_json

console = Console()

BUNDLED_FONTS = {
    "Inter", "Montserrat", "Outfit", "Nunito", "Oswald", "League Gothic",
    "Archivo Black", "Space Mono", "IBM Plex Mono", "JetBrains Mono", "Roboto",
    "Poppins", "Lato",
}

POWER_WORDS = {
    "never", "no", "nobody", "nothing", "secret", "insane", "crazy", "free",
    "worst", "best", "why", "how", "stop", "everyone", "album", "million",
    "caught", "banned", "broke", "wrong",
}

HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1080, height=1920" />
<title>{{TITLE}}</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html, body { width: 1080px; height: 1920px; overflow: hidden; background: #000; }
  #root { position: relative; width: 1080px; height: 1920px; overflow: hidden; }
  #footage {
    position: absolute; inset: 0; width: 1080px; height: 1920px;
    object-fit: cover; z-index: 1;
  }
  #hook {
    position: absolute; top: {{HOOK_TOP}}px; left: 60px; width: 960px;
    text-align: center; font-family: "{{FONT}}", sans-serif; font-weight: 900;
    font-size: {{HOOK_SIZE}}px; line-height: 0.98; letter-spacing: -0.02em;
    color: #fff; text-transform: uppercase;
    text-shadow: 0 7px 0 #000, 0 2px 2px #000, 0 0 26px rgba(0, 0, 0, 0.6);
    transform-origin: 50% 0%; z-index: 20;
  }
  #hook .accent { color: {{ACCENT}}; }
  #captions {
    position: absolute; left: 0; bottom: {{CAP_BOTTOM}}px; width: 1080px;
    height: 240px; z-index: 15;
  }
  .cap {
    position: absolute; left: 40px; right: 40px; bottom: 0; text-align: center;
    font-family: "{{FONT}}", sans-serif; font-weight: 900;
    font-size: {{CAP_SIZE}}px; line-height: 1.0; letter-spacing: -0.01em;
    color: #fff; text-transform: {{CAP_CASE}};
    text-shadow: 0 5px 0 #000, 0 1px 1px #000, 0 0 18px rgba(0, 0, 0, 0.65);
    transform-origin: 50% 100%; visibility: hidden; opacity: 0;
  }
  .w { display: inline-block; color: #fff; margin: 0 0.07em; }
  #bar {
    position: absolute; top: 0; left: 0; width: 1080px; height: 8px;
    background: {{ACCENT}}; transform-origin: 0% 50%; z-index: 30; opacity: 0.95;
  }
</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{{DURATION}}"
     data-width="1080" data-height="1920" data-fps="{{FPS}}">
  <video id="footage" class="clip" data-start="0" data-duration="{{DURATION}}"
         data-has-audio="true" src="assets/base.mp4" playsinline></video>
  <div id="hook" class="clip" data-start="0" data-duration="{{DURATION}}"
       data-track-index="1">{{HOOK_HTML}}</div>
  <div id="captions">
{{CAPTION_HTML}}
  </div>
  <div id="bar" class="clip" data-start="0" data-duration="{{DURATION}}"
       data-track-index="2"></div>
</div>
<script>
  const D = {{DURATION}};
  const HOOK_END = {{HOOK_END}};
  const ACCENT = "{{ACCENT}}";
  const HOOK_ANIM = "{{HOOK_ANIM}}";
  const BAR = {{BAR}};
  const GROUPS = {{GROUPS_JSON}};

  const hook = document.getElementById("hook");
  const bar = document.getElementById("bar");
  const clamp01 = (x) => Math.max(0, Math.min(1, x));
  const easeOutBack = (x) => {
    const c = 1.70158;
    const y = x - 1;
    return 1 + (c + 1) * y * y * y + c * y * y;
  };
  const easeOutCubic = (x) => 1 - Math.pow(1 - x, 3);

  const groups = GROUPS.map((g) => {
    const el = document.getElementById(g.id);
    const words = g.words.map((t, i) => ({ el: el.querySelectorAll(".w")[i], start: t[0], end: t[1] }));
    return { el, start: g.start, end: g.end, words };
  });

  function seek(t) {
    if (t < 0) t = 0;
    if (t > D) t = D;

    const inT = clamp01((t - 0.05) / 0.42);
    const outT = clamp01((t - (HOOK_END - 0.22)) / 0.22);
    const live = t >= 0.05 && t < HOOK_END;
    hook.style.visibility = live ? "visible" : "hidden";
    hook.style.opacity = String(inT * (1 - outT));
    if (HOOK_ANIM === "none") {
      hook.style.opacity = String(1 - outT);
      hook.style.transform = "none";
    } else if (HOOK_ANIM === "slide") {
      hook.style.transform = "translateY(" + ((-70 * (1 - easeOutCubic(inT))) - 18 * outT).toFixed(2) + "px) scale(1)";
    } else {
      hook.style.transform = "translateY(" + (-14 * outT).toFixed(2) + "px) scale(" + (0.74 + 0.26 * easeOutBack(inT)).toFixed(4) + ")";
    }

    bar.style.display = BAR ? "block" : "none";
    bar.style.transform = "scaleX(" + (D > 0 ? t / D : 0).toFixed(5) + ")";

    for (const g of groups) {
      if (t < g.start || t >= g.end) {
        g.el.style.visibility = "hidden";
        g.el.style.opacity = "0";
      } else {
        g.el.style.visibility = "visible";
        const enter = clamp01((t - g.start) / 0.12);
        const exit = clamp01((t - (g.end - 0.09)) / 0.09);
        g.el.style.opacity = String((0.15 + 0.85 * enter) * (1 - exit));
        g.el.style.transform = "scale(" + (0.9 + 0.1 * easeOutBack(enter)).toFixed(4) + ")";
      }
      let activeWord = null;
      for (const w of g.words) {
        if (t >= w.start && t < w.end) activeWord = w;
      }
      for (const w of g.words) {
        if (!w.el) continue;
        const active = w === activeWord;
        w.el.style.color = active ? ACCENT : "#fff";
        w.el.style.transform = active ? "scale(1.08)" : "scale(1)";
      }
    }
  }

  const tl = { seek };
  window.__timelines = window.__timelines || {};
  window.__timelines["main"] = tl;
  seek(0);
</script>
</body>
</html>
"""


def _hex(value, fallback: str) -> str:
    text = str(value or "").strip()
    return text if re.fullmatch(r"#[0-9a-fA-F]{6}", text) else fallback


def _options(style: dict | None) -> dict:
    style = style or {}
    recipe = style.get("recipe") or {}
    motion = dict(recipe.get("motion") or {})
    motion.update(style.get("motion") or {})  # hand-edited DNA wins
    uppercase = motion.get("caption_uppercase")
    if uppercase is None:
        uppercase = recipe.get("caption_uppercase", settings.get("render.caption_uppercase", True))
    font = str(motion.get("font") or "Inter")
    return {
        "label": style.get("label"),
        "accent": _hex(motion.get("accent"), "#FFE600"),
        "font": font if font in BUNDLED_FONTS else "Inter",
        "caption_size": int(clamp(float(motion.get("caption_size") or settings.get("render.caption_size", 78)), 52, 112)),
        "hook_size": int(clamp(float(motion.get("hook_size") or settings.get("render.hook_size", 88)), 56, 120)),
        "group_words": int(clamp(float(motion.get("words_per_group") or 3), 1, 6)),
        "uppercase": bool(uppercase),
        "hook_anim": str(motion.get("hook_animation") or "pop").lower(),
        "progress_bar": bool(motion.get("progress_bar", True)),
    }


def _wrap_lines(hook: str, max_chars: int = 18, max_lines: int = 3) -> list[str]:
    words = [w for w in re.split(r"\s+", hook.strip()) if w]
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    if not lines:
        return []
    if len(lines) == max_lines and len(" ".join(words)) > len(" ".join(lines)):
        lines[-1] = lines[-1].rstrip(" .,") + "..."
    return lines


def _hook_html(hook: str, cap: int) -> tuple[str, int]:
    lines = _wrap_lines(hook)
    if not lines:
        return "", 0
    accent_line = len(lines) - 1
    for idx, line in enumerate(lines):
        if any(w.strip(".,!?;:").lower() in POWER_WORDS for w in line.split()):
            accent_line = idx
            break
    rendered: list[str] = []
    for idx, line in enumerate(lines):
        parts = line.split()
        if idx == accent_line and parts:
            target = next(
                (i for i, w in enumerate(parts) if w.strip(".,!?;:").lower() in POWER_WORDS),
                len(parts) - 1,
            )
            safe = [html.escape(part) for part in parts]
            safe[target] = f'<span class="accent">{safe[target]}</span>'
            rendered.append(" ".join(safe))
        else:
            rendered.append(html.escape(line))
    longest = max(len(line) for line in lines)
    size = int(clamp(940 / (0.60 * max(longest, 1)), 44, cap))
    return "<br>".join(rendered), size


def _caption_html(groups: list[dict], uppercase: bool) -> tuple[str, list[dict]]:
    blocks: list[str] = []
    payload: list[dict] = []
    for idx, group in enumerate(groups):
        cid = f"cap{idx}"
        words = group["words"]
        spans = " ".join(
            f'<span class="w">{html.escape(w["word"].upper() if uppercase else w["word"])}</span>'
            for w in words
        )
        duration = max(0.12, group["end"] - group["start"])
        blocks.append(
            f'    <div id="{cid}" class="cap clip" data-start="{group["start"]:.3f}" '
            f'data-duration="{duration:.3f}" data-track-index="3">{spans}</div>'
        )
        payload.append(
            {
                "id": cid,
                "start": round(group["start"], 3),
                "end": round(group["end"], 3),
                "words": [[round(w["start"], 3), round(w["end"], 3)] for w in words],
            }
        )
    return "\n".join(blocks), payload


def _load_words(clip: dict, duration: float) -> list[dict]:
    source = db().one("SELECT * FROM sources WHERE id = ?", (clip["source_id"],))
    if not source:
        raise KeyError(f"Unknown source: {clip['source_id']}")
    candidate = db().one("SELECT start, end FROM candidates WHERE id = ?", (clip["candidate_id"],))
    if not candidate:
        raise KeyError(f"Unknown candidate: {clip['candidate_id']}")
    source_dir = Path(source["path"]).parent
    candidate_id = int(clip["candidate_id"])
    window_path = source_dir / f"window_{candidate_id:04d}.json"
    if window_path.exists():
        return _words_for(read_json(window_path, {}), 0.0, duration)
    return _words_for(
        read_json(source_dir / "transcript.json", {}),
        float(candidate["start"]),
        float(candidate["end"]),
    )


def _composition(clip: dict, words: list[dict], duration: float, opts: dict) -> str:
    hook_html, hook_size = _hook_html(clip.get("hook") or "", opts["hook_size"])
    raw_groups = caption_groups(
        words,
        max_words=opts["group_words"],
        max_chars=18 if opts["group_words"] <= 3 else 22,
    )
    groups: list[dict] = []
    for group in raw_groups:
        start = min(max(0.0, group["start"]), max(0.0, duration - 0.15))
        end = min(group["end"], duration)
        if end - start < 0.12:
            continue
        groups.append(
            {
                "start": start,
                "end": end,
                "words": [
                    {
                        "word": word["word"],
                        "start": min(max(start, word["start"]), end),
                        "end": min(max(start, word["end"]), end),
                    }
                    for word in group["words"]
                ],
            }
        )
    caption_html, payload = _caption_html(groups, opts["uppercase"])
    hook_end = min(6.5, max(3.5, duration * 0.28), max(0.2, duration - 0.2))
    fps = int(settings.get("render.fps", 30))
    replacements = {
        "TITLE": html.escape(clip.get("title") or "ClipForge motion clip"),
        "DURATION": f"{duration:.3f}",
        "HOOK_END": f"{hook_end:.3f}",
        "HOOK_TOP": str(int(settings.get("render.hook_top", 140))),
        "CAP_BOTTOM": str(int(settings.get("render.safe_margin_bottom", 340))),
        "CAP_SIZE": str(opts["caption_size"]),
        "HOOK_SIZE": str(hook_size or opts["hook_size"]),
        "CAP_CASE": "uppercase" if opts["uppercase"] else "none",
        "ACCENT": opts["accent"],
        "FONT": opts["font"],
        "HOOK_ANIM": opts["hook_anim"] if opts["hook_anim"] in {"pop", "slide", "none"} else "pop",
        "BAR": "true" if opts["progress_bar"] else "false",
        "HOOK_HTML": hook_html,
        "CAPTION_HTML": caption_html,
        "GROUPS_JSON": json.dumps(payload, separators=(",", ":")),
        "FPS": str(fps),
    }
    out = HTML_TEMPLATE
    for key, value in replacements.items():
        out = out.replace("{{" + key + "}}", value)
    return out


def _project_json() -> dict:
    return {
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {
            "blocks": "compositions",
            "components": "compositions/components",
            "assets": "assets",
        },
        "media": {"autoProxy": True},
    }


def render_motion(
    clip_id: int,
    *,
    force: bool = False,
    style: dict | None = None,
    quality: str = "looks",
) -> tuple[Path, dict]:
    row = db().one(
        """SELECT c.*, s.campaign AS campaign, s.path AS source_path
           FROM clips c JOIN sources s ON s.id = c.source_id WHERE c.id = ?""",
        (clip_id,),
    )
    if not row:
        raise KeyError(f"Unknown clip: {clip_id}")
    clip = dict(row)
    if not clip.get("candidate_id"):
        raise RuntimeError("Motion needs a candidate-linked clip (run `clipforge run` first).")
    if not hyperframes.available():
        raise RuntimeError(
            "HyperFrames is not installed. Run `npm install` in the repo root, then retry."
        )

    base = base_render(int(clip["candidate_id"]), force=force)
    duration = float(ffprobe(base)["duration"])
    out_path = Path(base).with_name(f"{Path(base).stem.removesuffix('.base')}_motion.mp4")
    project = ensure_dir(settings.data_dir / "hyperframes" / f"clip_{clip_id:04d}")
    assets = ensure_dir(project / "assets")
    asset = assets / "base.mp4"
    if force or not asset.exists() or asset.stat().st_mtime < base.stat().st_mtime:
        asset.unlink(missing_ok=True)
        try:
            os.link(base, asset)
        except OSError:
            shutil.copy2(base, asset)

    opts = _options(style)
    words = _load_words(clip, duration)
    if len(words) < 4:
        raise RuntimeError("Not enough word timings for a motion render.")
    (project / "index.html").write_text(_composition(clip, words, duration, opts), encoding="utf-8")
    write_json(project / "hyperframes.json", _project_json())
    write_json(
        project / "clipforge.json",
        {
            "clip_id": clip_id,
            "candidate_id": clip["candidate_id"],
            "source_id": clip["source_id"],
            "campaign": clip["campaign"],
            "hook": clip.get("hook"),
            "duration": round(duration, 3),
            "generated_at": now_iso(),
            "style": opts.get("label"),
            "options": opts,
        },
    )

    console.print(f"[dim]HyperFrames motion render ({duration:.1f}s, {opts['font']})...[/dim]")
    rendered = hyperframes.render(
        project,
        project / "render.mp4",
        fps=int(settings.get("render.fps", 30)),
        quality=quality,
        timeout=max(1200, int(duration * 25)),
    )
    if out_path.exists():
        out_path.unlink()
    shutil.move(str(rendered), out_path)

    metrics = measure(out_path)
    qc = validate(
        metrics,
        clip["title"] or "",
        clip["description"] or "",
        clip["hashtags"] or "",
        "",  # a variant of an existing clip is not a transcript duplicate
        disclosure=settings.campaign(clip["campaign"]).get("disclosure", None),
        hook=clip["hook"] or "",
    )
    qc["variant_of"] = clip_id
    qc_path = out_path.with_suffix(".motion.qc.json")
    write_json(qc_path, qc)
    db().execute(
        "UPDATE clips SET motion_path = ?, motion_project = ? WHERE id = ?",
        (str(out_path), str(project), clip_id),
    )
    flag = "[green]QC OK[/green]" if qc["ok"] else f"[red]QC FAIL[/red] {qc['issues']}"
    console.print(f"  {flag}  warnings={qc['warnings']}")
    return out_path, qc
