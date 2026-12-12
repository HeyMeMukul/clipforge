from __future__ import annotations

import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .config import settings
from .util import clamp, ensure_dir, ffprobe, run, short_hash


def _sample_frames(path: str, start: float, duration: float, tmp: Path) -> list[Path]:
    ensure_dir(tmp)
    for old in tmp.glob("*.jpg"):
        old.unlink()
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{duration:.3f}",
            "-i",
            path,
            "-vf",
            "fps=2,scale=480:-2",
            "-q:v",
            "4",
            str(tmp / "f_%04d.jpg"),
        ]
    )
    return sorted(tmp.glob("f_*.jpg"))


def _face_boxes(frames: list[Path]) -> list[tuple[float, float, float, float]]:
    frontal = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    profile = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_profileface.xml"
    )
    boxes: list[tuple[float, float, float, float]] = []
    for frame_path in frames:
        img = cv2.imread(str(frame_path))
        if img is None:
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = frontal.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=3, minSize=(20, 20))
        if len(faces) == 0:
            faces = profile.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=3, minSize=(20, 20))
        if len(faces) == 0:
            continue
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        boxes.append((x / img.shape[1], y / img.shape[0], w / img.shape[1], h / img.shape[0]))
    return boxes


def _content_box(
    path: str, start: float, duration: float, width: int, height: int
) -> tuple[int, int, int, int] | None:
    """Detect baked-in letterbox/pillarbox so a cinematic source fills the frame."""
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-ss", f"{start:.3f}", "-t",
            f"{max(1.0, min(duration, 12.0)):.3f}", "-i", path,
            "-vf", "cropdetect=24:16:0", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    matches = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", (proc.stderr or "") + (proc.stdout or ""))
    if not matches:
        return None
    w, h, x, y = Counter(matches).most_common(1)[0][0]
    cw, ch, cx, cy = int(w), int(h), int(x), int(y)
    if cw < width * 0.5 or ch < height * 0.5:
        return None
    if cw >= width - 2 and ch >= height - 2:
        return None
    return cw, ch, cx, cy


def plan_reframe(
    path: str,
    start: float,
    duration: float,
    mode: str | None = None,
    split_top_height: int = 1080,
) -> dict:
    info = ffprobe(path)
    width, height = info["width"], info["height"]
    resolved = (mode or str(settings.get("render.reframe", "auto"))).lower()

    if height >= width:
        return {"mode": "none", "crop_x": 0, "crop_w": width, "crop_h": height, "face_ratio": 0.0}

    crop_w = int(height * 9 / 16) // 2 * 2
    if crop_w >= width - 2:
        return {"mode": "blur", "crop_x": 0, "crop_w": width, "crop_h": height, "face_ratio": 0.0}

    if resolved == "blur":
        return {
            "mode": "blur",
            "crop_x": max(0, (width - crop_w) // 2),
            "crop_w": crop_w,
            "crop_h": height,
            "face_ratio": 0.0,
        }

    tmp = settings.data_dir / "tmp" / f"reframe_{short_hash(path + str(start))}"
    try:
        frames = _sample_frames(path, start, duration, tmp)
        boxes = _face_boxes(frames)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    ratio = len(boxes) / max(len(frames), 1)

    # 1. Streamer split layout: top = gameplay (1080x1080), bottom = facecam (1080x840)
    is_streamer_pip = False
    if boxes:
        fc_cx = float(np.median([b[0] + b[2] / 2 for b in boxes])) * width
        fc_cy = float(np.median([b[1] + b[3] / 2 for b in boxes])) * height
        fc_w = float(np.median([b[2] for b in boxes])) * width
        fc_h = float(np.median([b[3] for b in boxes])) * height
        # Face in a corner or small PIP = streamer setup
        if (fc_cx < width * 0.4 or fc_cx > width * 0.6 or fc_h < height * 0.5):
            is_streamer_pip = True

    if resolved == "facecam":
        if boxes:
            cam_h = int(clamp(fc_h * 3.0, height * 0.35, height))
            cam_w = int(clamp(cam_h * 4 / 3, width * 0.25, width))
            cam_x = int(clamp(fc_cx - cam_w / 2, 0, width - cam_w))
            cam_y = int(clamp(fc_cy - cam_h / 2, 0, height - cam_h))
        else:
            cam_w = int(width * 0.4)
            cam_h = int(cam_w * 3 / 4)
            cam_x = 0
            cam_y = max(0, height - cam_h)
        return {
            "mode": "facecam",
            "crop_x": cam_x,
            "crop_y": cam_y,
            "crop_w": cam_w,
            "crop_h": cam_h,
            "face_ratio": round(ratio, 2),
        }

    if resolved == "split" or (resolved == "auto" and is_streamer_pip and ratio >= 0.3):
        if boxes:
            cam_h = int(clamp(fc_h * 2.5, height * 0.3, height * 0.9))
            cam_w = int(clamp(cam_h * 1080 / 840, width * 0.25, width))
            cam_x = int(clamp(fc_cx - cam_w / 2, 0, width - cam_w))
            cam_y = int(clamp(fc_cy - cam_h / 2, 0, height - cam_h))
        else:
            # Fallback bottom-left facecam for streamer streams
            cam_w = int(width * 0.35)
            cam_h = int(cam_w * 840 / 1080)
            cam_x = 0
            cam_y = max(0, height - cam_h)

        # Gaming split: 70/30 gameplay/facecam by default, not the old 50/50.
        top_h = int(clamp(split_top_height, 720, 1500))
        top_w = 1080
        target_aspect = top_w / top_h
        if width / height > target_aspect:
            game_h = height
            game_w = int(height * target_aspect)
        else:
            game_w = width
            game_h = int(width / target_aspect)
        game_w -= game_w % 2
        game_h -= game_h % 2
        game_x = max(0, (width - game_w) // 2)
        game_y = 0

        return {
            "mode": "split",
            "top_crop_w": game_w,
            "top_crop_h": game_h,
            "top_crop_x": game_x,
            "top_crop_y": game_y,
            "top_h": top_h,
            "bottom_h": 1920 - top_h,
            "bot_crop_w": cam_w,
            "bot_crop_h": cam_h,
            "bot_crop_x": cam_x,
            "bot_crop_y": cam_y,
            "face_ratio": round(ratio, 2),
        }

    # 2. Talking head: vertical 9:16 crop centered on face
    if (resolved == "face" and boxes) or (resolved == "auto" and ratio >= 0.5 and not is_streamer_pip):
        center_px = float(np.median([b[0] + b[2] / 2 for b in boxes])) * width
        crop_x = int(clamp(center_px - crop_w / 2, 0, width - crop_w))
        return {
            "mode": "face",
            "crop_x": crop_x,
            "crop_w": crop_w,
            "crop_h": height,
            "face_ratio": round(ratio, 2),
        }

    # 3. Default for gaming/action without webcam: dynamic center crop (fill screen).
    # Detect baked-in cinematic bars first so the action is not squeezed by black.
    content = _content_box(path, start, duration, width, height)
    if content:
        cw, ch, cx, cy = content
        content_crop_w = int(ch * 9 / 16) // 2 * 2
        return {
            "mode": "center",
            "crop_x": max(0, (cw - content_crop_w) // 2),
            "crop_w": content_crop_w,
            "crop_h": ch,
            "content_crop": f"{cw}:{ch}:{cx}:{cy}",
            "face_ratio": round(ratio, 2),
        }

    return {
        "mode": "center",
        "crop_x": max(0, (width - crop_w) // 2),
        "crop_w": crop_w,
        "crop_h": height,
        "face_ratio": round(ratio, 2),
    }
