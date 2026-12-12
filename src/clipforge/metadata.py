from __future__ import annotations

import json
import re

from .config import ROOT, settings
from .llm import LLM
from .util import wrap_text

BANNED = ("link in bio", "dm me", "click the link", "guaranteed", "free money")
GENERIC_HYPE = (
    "you won't believe", "you wont believe", "wait for it", "can't believe",
    "cannot believe", "what just happened", "insane", "crazy", "epic",
    "must watch", "watch till the end", "goes wrong", "best ", "funniest",
)


def _prompt(profile: str = "default") -> str:
    filename = "metadata_gaming.md" if profile == "gaming" else "metadata.md"
    return (ROOT / "prompts" / filename).read_text(encoding="utf-8")


def _generic(text: str) -> bool:
    low = (text or "").lower()
    return any(phrase in low for phrase in GENERIC_HYPE)


def _sanitise_hashtags(raw) -> list[str]:
    if isinstance(raw, str):
        raw = raw.split()
    tags: list[str] = []
    for item in raw or []:
        tag = re.sub(r"[^A-Za-z0-9_]", "", str(item).lstrip("#"))
        if tag and len(tag) < 30:
            tags.append("#" + tag)
    seen: set[str] = set()
    out: list[str] = []
    for tag in tags:
        key = tag.lower()
        if key not in seen:
            seen.add(key)
            out.append(tag)
    return out[:6]


def _clean_list(value, limit: int, max_len: int) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value[:limit]:
        text = re.sub(r"\s+", " ", str(item)).strip().strip('"')
        if text:
            out.append(text[:max_len])
    return out


def enforce_hook_gate(hook: str, campaign: dict, limit: int = 70) -> str:
    """Campaigns can require on-screen text to mention a theme (e.g. the album)."""
    hook = re.sub(r"\s+", " ", hook or "").strip()[:limit]
    keywords = [str(k).lower() for k in (campaign.get("hook_keywords") or [])]
    if keywords and hook and not any(k in hook.lower() for k in keywords):
        prefix = str(campaign.get("hook_fallback_prefix") or "").strip()
        if prefix:
            hook = f"{prefix} {hook}"[:limit]
    return hook


def generate_metadata(
    transcript: str,
    campaign: dict,
    hook_hint: str = "",
    *,
    platform: str = "youtube",
    source_title: str = "",
) -> dict:
    disclosure = (
        str(campaign["disclosure"])
        if "disclosure" in campaign
        else str(settings.get("project.disclosure", "#ad"))
    )
    tags = _sanitise_hashtags(list(campaign.get("hashtags", [])) + ([disclosure] if disclosure else []))
    if disclosure and disclosure.lstrip("#").lower() not in [t.lstrip("#").lower() for t in tags]:
        tags.insert(0, disclosure)

    profile = str(campaign.get("prompt_profile") or "default")
    title_max = int(campaign.get("title_max", 60 if profile == "gaming" else 95))
    hook_max = int(campaign.get("hook_max", 45 if profile == "gaming" else 50))

    llm = LLM(settings)
    style = settings.get("style") or {}
    style_analysis = style.get("analysis") or {}
    style_block = ""
    if style:
        style_block = (
            f"STYLE PACKAGING (from a reference; form only): "
            f"{json.dumps(style_analysis.get('packaging') or {})}\n"
            f"STYLE TONE: {style_analysis.get('tone', '')}\n"
            "Never reuse the reference's title, hook text, or creator identity.\n"
        )
    data: dict | None = None
    user = ""
    if llm.enabled:
        user = (
            f"PLATFORM: {platform}\n"
            f"CAMPAIGN: {campaign.get('name')}\n"
            f"PROFILE: {profile}\n"
            f"SOURCE TITLE: {source_title or 'unknown'}\n"
            f"TONE: {campaign.get('tone')}\n"
            f"TITLE STYLE: {campaign.get('title_style')}\n"
            f"MUST NOT: {campaign.get('must_not')}\n"
            f"MUST DO: {campaign.get('must_do')}\n"
            f"HOOK REQUIREMENT: {campaign.get('hook_requirement', '')}\n"
            f"AUDIENCE: {campaign.get('audience')}\n"
            f"REQUIRED DISCLOSURE: {disclosure}\n"
            f"SUGGESTED HASHTAGS: {' '.join(tags)}\n"
            f"HOOK HINT: {hook_hint}\n"
            f"BANNED HYPE: {'; '.join(GENERIC_HYPE) if profile == 'gaming' else 'none'}\n"
            f"{style_block}\n"
            f"CLIP TRANSCRIPT:\n{transcript[:1800]}"
        )
        try:
            data = llm.json(_prompt(profile), user, temperature=0.7, kind="metadata")
        except Exception:  # noqa: BLE001 - fall back to a safe template
            data = None

    def read(data: dict) -> tuple:
        return (
            str(data.get("title", "")).strip().strip('"'),
            str(data.get("hook", "")).strip().strip('"'),
            str(data.get("cover_text", "")).strip().strip('"'),
            str(data.get("description", "")).strip(),
            _sanitise_hashtags(data.get("hashtags") or tags),
            _clean_list(data.get("title_variants"), 3, title_max),
            _clean_list(data.get("hook_variants"), 3, hook_max),
        )

    first = re.split(r"(?<=[.!?])\s+", transcript.strip())[0] if transcript.strip() else "Clip"
    if data:
        title, hook, cover_text, description, hashtags, title_variants, hook_variants = read(data)

        # A gaming title that says "insane" or "can't believe" is a failed title.
        # Ask once for a specific rewrite; never let the generic version through.
        if profile == "gaming" and (_generic(title) or _generic(hook)) and llm.enabled:
            repair = user + (
                "\n\nREWRITE: your previous answer used a banned generic phrase. "
                "Name the exact creator, visible action, and result. Do not use any "
                "phrase from BANNED HYPE. If the transcript cannot support a specific "
                "claim, write a shorter true line instead of inventing one."
            )
            try:
                data2 = llm.json(_prompt(profile), repair, temperature=0.5, kind="metadata")
                if data2:
                    title, hook, cover_text, description, hashtags, title_variants, hook_variants = read(data2)
            except Exception:  # noqa: BLE001
                pass
    else:
        title = (hook_hint or source_title or first)[:title_max]
        hook = (hook_hint or first)[:hook_max]
        cover_text = ""
        description = f"{first[:180]}"
        hashtags = tags
        title_variants = []
        hook_variants = []

    if profile == "gaming":
        if _generic(title):
            title = (hook_hint or source_title or first)[:title_max]
        if _generic(hook):
            hook = (hook_hint or first)[:hook_max]

    if not hashtags:
        hashtags = tags
    if disclosure and disclosure.lower() not in [t.lower() for t in hashtags]:
        hashtags.insert(0, disclosure)

    if disclosure and disclosure.lower() not in description.lower():
        description = f"{description}\n\n{disclosure}".strip()
    if not any(h.lower() in description.lower() for h in hashtags[:3]):
        keep = hashtags[:4] if profile == "gaming" else hashtags
        description = f"{description}\n\n{' '.join(keep)}".strip()

    for phrase in BANNED:
        if phrase in description.lower() or phrase in title.lower():
            description = re.sub(phrase, "", description, flags=re.I)
            title = re.sub(phrase, "", title, flags=re.I)

    title = re.sub(r"\s+", " ", title).strip()[:title_max]
    hook = enforce_hook_gate(hook, campaign, limit=hook_max)

    return {
        "title": title or (hook_hint or source_title or "Clip")[:title_max],
        "hook": hook or (hook_hint or "Clip")[:hook_max],
        "cover_text": cover_text or (hook or title or "Clip")[:40],
        "description": description.strip(),
        "hashtags": " ".join(hashtags[:6]),
        "title_variants": title_variants,
        "hook_variants": hook_variants,
        "disclosure": disclosure,
        "hook_lines": wrap_text(hook or title, 19, 3),
    }
