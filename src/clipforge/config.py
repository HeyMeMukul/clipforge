from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

_ENV_RE = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _expand(value: Any) -> Any:
    if isinstance(value, str):
        return _ENV_RE.sub(lambda m: os.getenv(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v) for v in value]
    return value


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _campaigns() -> dict:
    base = _read_yaml(ROOT / "config" / "campaigns.yaml").get("campaigns", {})
    local = _read_yaml(ROOT / "config" / "campaigns.local.yaml").get("campaigns", {})
    merged = dict(base)
    for key, value in local.items():
        merged[key] = _deep_merge(merged.get(key, {}), value)
    return merged


class Settings:
    def __init__(self, data: dict):
        self.data = data

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def path(self, dotted: str, default: str | None = None) -> Path:
        raw = self.get(dotted, default)
        if raw is None:
            raise KeyError(f"Missing path setting: {dotted}")
        p = Path(str(raw)).expanduser()
        return p if p.is_absolute() else (ROOT / p)

    @property
    def data_dir(self) -> Path:
        d = self.path("paths.data", "data")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def out_dir(self) -> Path:
        d = self.path("paths.out", "out")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def db_path(self) -> Path:
        return self.data_dir / "clipforge.db"

    @property
    def credentials_dir(self) -> Path:
        d = self.data_dir / "credentials"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def campaign(self, key: str) -> dict:
        campaigns = _campaigns()
        if key not in campaigns:
            raise KeyError(
                f"Unknown campaign '{key}'. Add it to config/campaigns.yaml first."
            )
        return campaigns[key]

    def campaign_keys(self) -> list[str]:
        return list(_campaigns().keys())


def load_settings() -> Settings:
    base = _read_yaml(ROOT / "config" / "settings.yaml")
    local = _read_yaml(ROOT / "config" / "settings.local.yaml")
    return Settings(_expand(_deep_merge(base, local)))


settings = load_settings()
