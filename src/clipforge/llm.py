from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from .config import Settings


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_json(text: str) -> dict:
    cleaned = _strip_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


class LLM:
    """Three modes:

    - agent: call the local OpenCode JSON agent (no API key, default)
    - api:   call an OpenAI-compatible endpoint with an API key
    - off:   no model; pipeline falls back to heuristics
    """

    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.mode = str(cfg.get("llm.mode", "agent")).lower()
        self.key_env = str(cfg.get("llm.api_key_env", "OPENAI_API_KEY"))
        self.key = os.getenv(self.key_env, "")
        self.base_url = str(cfg.get("llm.base_url", "https://api.openai.com/v1")).rstrip("/")
        self.model = str(cfg.get("llm.model", "gpt-4o-mini"))
        self.bridge = None

        if self.mode == "agent":
            from .agent_bridge import AgentBridge

            self.bridge = AgentBridge(cfg)
            self.enabled = self.bridge.available
        elif self.mode == "api":
            self.enabled = bool(self.key)
        else:
            self.enabled = False

    def _chat(self, system: str, user: str, *, json_mode: bool, temperature: float) -> str:
        if not self.enabled:
            raise RuntimeError(
                "LLM disabled. Set llm.mode to agent, api, or off in config/settings.yaml."
            )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": int(self.cfg.get("llm.max_tokens", 2500)),
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        with httpx.Client(timeout=120) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"LLM error {resp.status_code}: {resp.text[:800]}")
        return resp.json()["choices"][0]["message"]["content"]

    def json(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
        kind: str = "generic",
    ) -> dict:
        if not self.enabled:
            raise RuntimeError(
                "LLM disabled. Set llm.mode=agent (no key needed) or llm.mode=api + a key."
            )
        if self.mode == "agent":
            return self.bridge.run(system, user, kind=kind)

        temp = float(self.cfg.get("llm.temperature", 0.4)) if temperature is None else temperature
        last_error: Exception | None = None
        for _ in range(2):
            try:
                raw = self._chat(system, user, json_mode=True, temperature=temp)
                return parse_json(raw)
            except Exception as exc:  # noqa: BLE001 - retry once with a stricter nudge
                last_error = exc
                user = user + "\n\nReturn ONLY a valid JSON object. No prose, no code fences."
        raise RuntimeError(f"LLM returned invalid JSON twice: {last_error}")

    def text(self, system: str, user: str, *, temperature: float | None = None) -> str:
        temp = float(self.cfg.get("llm.temperature", 0.4)) if temperature is None else temperature
        return self._chat(system, user, json_mode=False, temperature=temp)
