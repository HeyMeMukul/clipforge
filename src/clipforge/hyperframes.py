"""Thin wrapper around the project-local HyperFrames CLI.

HyperFrames (Apache-2.0) renders HTML compositions to MP4 by seeking a paused
timeline in headless Chrome. ClipForge uses it for motion variants and for the
measurements that drive reference-video studies.

The wrapper is deliberately quiet about telemetry: the pipeline sets
``HYPERFRAMES_NO_TELEMETRY=1`` and ``DO_NOT_TRACK=1`` so a client render never
phones home, and no campaign data leaves the machine.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .config import ROOT

BIN_NAME = "hyperframes"
DEFAULT_TIMEOUT = 15 * 60


def _binary() -> str | None:
    override = os.getenv("HYPERFRAMES_BIN", "").strip()
    if override:
        return override
    local = ROOT / "node_modules" / ".bin" / BIN_NAME
    if local.exists():
        return str(local)
    return shutil.which(BIN_NAME)


def available() -> bool:
    return _binary() is not None


def binary() -> str | None:
    return _binary()


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    env["DO_NOT_TRACK"] = "1"
    return env


def call(
    args: list[str],
    *,
    project: Path | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    check: bool = True,
) -> subprocess.CompletedProcess:
    exe = _binary()
    if not exe:
        raise RuntimeError(
            "HyperFrames CLI not found. Run `npm install` in the repo root "
            "(it is declared in package.json), then `clipforge doctor`."
        )
    proc = subprocess.run(
        [exe, *args],
        cwd=str(project or ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=_env(),
    )
    if check and proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-2500:]
        raise RuntimeError(f"hyperframes {' '.join(args[:2])} failed: {tail}")
    return proc


def _json(cmd: list[str], *, timeout: int = DEFAULT_TIMEOUT) -> dict:
    proc = call(cmd, timeout=timeout)
    raw = (proc.stdout or "").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start >= 0 and end > start:
            return json.loads(raw[start : end + 1])
        raise RuntimeError(f"hyperframes returned no JSON: {raw[:500]}")


def probe(video: str | Path, *, timeout: int = 180) -> dict:
    return _json(["measure", "probe", str(video), "--json"], timeout=timeout)


def cuts(
    video: str | Path,
    *,
    start: float | None = None,
    end: float | None = None,
    timeout: int = 600,
) -> dict:
    cmd = ["measure", "cuts", str(video), "--json"]
    if start is not None:
        cmd += ["--start", f"{start:g}"]
    if end is not None:
        cmd += ["--end", f"{end:g}"]
    return _json(cmd, timeout=timeout)


def events(
    video: str | Path,
    *,
    start: float | None = None,
    end: float | None = None,
    timeout: int = 900,
) -> dict:
    cmd = ["measure", "events", str(video), "--map", "--json"]
    if start is not None:
        cmd += ["--start", f"{start:g}"]
    if end is not None:
        cmd += ["--end", f"{end:g}"]
    return _json(cmd, timeout=timeout)


def look(
    video: str | Path,
    *,
    start: float = 0,
    end: float | None = None,
    fps: float = 1,
    roi: str | None = None,
    timeout: int = 300,
) -> dict:
    cmd = ["measure", "look", str(video), "--start", f"{start:g}", "--fps", f"{fps:g}" if fps != int(fps) else str(int(fps)), "--json"]
    if end is not None:
        cmd += ["--end", f"{end:g}"]
    if roi:
        cmd += ["--roi", roi]
    return _json(cmd, timeout=timeout)


def render(
    project: str | Path,
    output: str | Path,
    *,
    fps: int | float = 30,
    quality: str = "looks",
    timeout: int = DEFAULT_TIMEOUT,
) -> Path:
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "render",
        ".",
        "-o",
        str(out),
        "--fps",
        str(fps),
        "--quality",
        quality,
        "--quiet",
    ]
    call(cmd, project=Path(project), timeout=timeout)
    if not out.exists():
        raise RuntimeError(f"hyperframes render produced no file at {out}")
    return out


def check(project: str | Path, *, timeout: int = 300) -> dict:
    return _json(["check", "--json"], timeout=timeout)


def version(*, timeout: int = 60) -> str | None:
    if not available():
        return None
    proc = call(["--version"], timeout=timeout, check=False)
    return (proc.stdout or "").strip().splitlines()[-1] if proc.stdout else None
