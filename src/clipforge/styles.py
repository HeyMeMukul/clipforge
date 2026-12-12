"""Reference style profiles produced by `clipforge study`.

A style profile is a JSON document with two halves:

- measurements of the reference video (cut cadence, pacing, transcript stats,
  palette, caption-band activity);
- a bounded render recipe that this module can apply to ClipForge's own render
  settings.

Only the recipe touches the pipeline. It can change pacing, caption scale and
case, reframe preference, and motion accents. It can never change the campaign
brief, the disclosure rule, or the human-review gate.
"""

from __future__ import annotations

import re
from pathlib import Path

from .config import settings
from .util import clamp, read_json, slugify, write_json

ALLOWED_REFRAME = {"auto", "face", "blur", "center", "split"}
ALLOWED_HOOK_ANIM = {"pop", "slide", "none"}
HEX_RE = re.compile(r"#[0-9a-fA-F]{6}")


def refs_dir() -> Path:
    root = settings.data_dir / "references"
    root.mkdir(parents=True, exist_ok=True)
    return root


def ref_dir(label: str) -> Path:
    return refs_dir() / slugify(label, 40)


def style_path(label: str) -> Path:
    return ref_dir(label) / "style_dna.json"


def list_styles() -> list[dict]:
    out: list[dict] = []
    for path in sorted(refs_dir().glob("*/style_dna.json")):
        dna = read_json(path, {}) or {}
        if not dna:
            continue
        out.append(
            {
                "label": dna.get("label") or path.parent.name,
                "source": (dna.get("source") or {}).get("url")
                or (dna.get("source") or {}).get("path", ""),
                "duration_s": (dna.get("source") or {}).get("duration_s"),
                "hook": (dna.get("analysis") or {}).get("hook_archetype", ""),
                "path": str(path),
            }
        )
    return out


def load_style(label: str) -> dict:
    path = style_path(label)
    dna = read_json(path, {}) or {}
    if not dna:
        raise KeyError(f"No style '{label}'. Run `clipforge study <video> --label {label}` first.")
    return dna


def _readable_accent(value: str) -> bool:
    """An accent must be a real colour, not near-white or near-black."""
    text = value.strip().lstrip("#")
    if len(text) != 6:
        return False
    r, g, b = (int(text[i : i + 2], 16) for i in (0, 2, 4))
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    sat = max(r, g, b) - min(r, g, b)
    return 55 <= luma <= 225 and sat >= 45


def _bounded_recipe(recipe: dict) -> dict:
    out: dict = {}
    if not isinstance(recipe, dict):
        return out
    if recipe.get("max_duration_s") is not None:
        out["max_duration_s"] = round(clamp(float(recipe["max_duration_s"]), 8, 60), 1)
    if recipe.get("min_duration_s") is not None:
        out["min_duration_s"] = round(clamp(float(recipe["min_duration_s"]), 6, 40), 1)
    if recipe.get("caption_size") is not None:
        out["caption_size"] = int(clamp(float(recipe["caption_size"]), 52, 112))
    if recipe.get("hook_size") is not None:
        out["hook_size"] = int(clamp(float(recipe["hook_size"]), 56, 120))
    if recipe.get("caption_uppercase") is not None:
        out["caption_uppercase"] = bool(recipe["caption_uppercase"])
    if str(recipe.get("reframe", "")).lower() in ALLOWED_REFRAME:
        out["reframe"] = str(recipe["reframe"]).lower()

    motion = recipe.get("motion")
    if isinstance(motion, dict):
        clean: dict = {}
        if str(motion.get("accent", "")).strip():
            accent = str(motion["accent"]).strip()
            if HEX_RE.fullmatch(accent) and _readable_accent(accent):
                clean["accent"] = accent.upper()
        if motion.get("font"):
            clean["font"] = str(motion["font"])[:40]
        if motion.get("caption_size") is not None:
            clean["caption_size"] = int(clamp(float(motion["caption_size"]), 52, 112))
        if motion.get("hook_size") is not None:
            clean["hook_size"] = int(clamp(float(motion["hook_size"]), 56, 120))
        if motion.get("words_per_group") is not None:
            clean["words_per_group"] = int(clamp(float(motion["words_per_group"]), 1, 6))
        if str(motion.get("hook_animation", "")).lower() in ALLOWED_HOOK_ANIM:
            clean["hook_animation"] = str(motion["hook_animation"]).lower()
        if motion.get("progress_bar") is not None:
            clean["progress_bar"] = bool(motion["progress_bar"])
        if clean:
            out["motion"] = clean
    return out


def validate(dna: dict) -> list[str]:
    issues: list[str] = []
    if not dna.get("label"):
        issues.append("missing label")
    source = dna.get("source") or {}
    if not source.get("duration_s"):
        issues.append("missing source.duration_s")
    recipe = dna.get("recipe") or {}
    if not isinstance(recipe, dict):
        issues.append("recipe is not an object")
    else:
        if recipe.get("max_duration_s") is not None:
            value = float(recipe["max_duration_s"])
            if not 8 <= value <= 60:
                issues.append(f"max_duration_s {value} outside 8-60")
        if recipe.get("min_duration_s") is not None:
            value = float(recipe["min_duration_s"])
            if not 6 <= value <= 40:
                issues.append(f"min_duration_s {value} outside 6-40")
        if recipe.get("max_duration_s") and recipe.get("min_duration_s"):
            if float(recipe["min_duration_s"]) >= float(recipe["max_duration_s"]):
                issues.append("min_duration_s must be below max_duration_s")
    return issues


def save_style(dna: dict) -> Path:
    label = slugify(str(dna.get("label") or "reference"), 40)
    dna["label"] = label
    dna["recipe"] = _bounded_recipe(dna.get("recipe") or {})
    issues = validate(dna)
    if issues:
        raise ValueError("Invalid style DNA: " + "; ".join(issues))
    return write_json(style_path(label), dna)


def apply(label: str | None) -> dict | None:
    """Apply a style's recipe to this process's render settings."""
    if not label:
        return None
    dna = load_style(label)
    recipe = _bounded_recipe(dna.get("recipe") or {})
    dna["recipe"] = recipe  # hand back the sanitised profile to callers
    overrides = {
        "max_duration": recipe.get("max_duration_s"),
        "min_duration": recipe.get("min_duration_s"),
        "caption_size": recipe.get("caption_size"),
        "hook_size": recipe.get("hook_size"),
        "caption_uppercase": recipe.get("caption_uppercase"),
        "reframe": recipe.get("reframe"),
    }
    render = dict(settings.data.get("render") or {})
    for key, value in overrides.items():
        if value is not None:
            render[key] = value
    settings.data["render"] = render
    settings.data["style"] = dna
    settings.data["style_label"] = label
    return dna


def summary(dna: dict) -> str:
    source = dna.get("source") or {}
    fmt = dna.get("format") or {}
    analysis = dna.get("analysis") or {}
    recipe = dna.get("recipe") or {}
    window = fmt.get("analyzed_window_s") or source.get("duration_s")
    window_note = (
        f"  [cut scan: first {window}s]"
        if window and source.get("duration_s") and float(window) < float(source["duration_s"])
        else ""
    )
    lines = [
        f"label:       {dna.get('label')}",
        f"source:      {source.get('url') or source.get('path')}",
        f"duration:    {source.get('duration_s')}s  {source.get('width')}x{source.get('height')} @ {source.get('fps')}fps",
        f"cuts/10s:    {fmt.get('cuts_per_10s')}   median shot {fmt.get('median_shot_s')}s   ({fmt.get('pacing')}){window_note}",
        f"first 3s:    {fmt.get('first_3s')}",
        f"hook:        {analysis.get('hook_archetype', 'unknown')} - {analysis.get('opening_move', '')}",
        f"captions:    {analysis.get('caption_style_guess', 'unknown')}",
        f"recipe:      {recipe}",
    ]
    return "\n".join(lines)
