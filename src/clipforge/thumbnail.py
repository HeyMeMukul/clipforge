from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont
import numpy as np

from .util import ensure_dir, ffprobe, run, wrap_text

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _frame(clip_path: str, position: float, out_path: Path) -> Path:
    run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-ss", f"{position:.2f}",
            "-i", clip_path,
            "-frames:v", "1", "-q:v", "2",
            str(out_path),
        ]
    )
    return out_path


def _gradient(size: tuple[int, int], top_alpha: int, bottom_alpha: int) -> Image.Image:
    width, height = size
    alpha = np.zeros(height, dtype=np.uint8)
    band = max(1, int(height * 0.32))
    alpha[:band] = np.linspace(top_alpha, 0, band).astype(np.uint8)
    alpha[-band:] = np.linspace(0, bottom_alpha, band).astype(np.uint8)
    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    rgba[..., 3] = np.tile(alpha[:, None], (1, width))
    return Image.fromarray(rgba, "RGBA")


def make_thumbnails(
    clip_path: str,
    hook: str,
    out_dir: Path,
    count: int = 3,
    stem: str = "clip",
) -> list[Path]:
    ensure_dir(out_dir)
    duration = ffprobe(clip_path)["duration"]
    positions = [0.3, 0.5, 0.7][:count]
    thumbs: list[Path] = []
    lines = wrap_text(hook.upper(), 16, 3)
    scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))

    font = None
    for size in range(112, 48, -4):
        candidate = _font(size)
        if all(scratch.textlength(line, font=candidate) + 24 <= 970 for line in lines):
            font = candidate
            break
    font = font or _font(48)
    stroke = max(4, font.size // 13)

    for idx, pos in enumerate(positions, start=1):
        raw = out_dir / f"_raw_{stem}_{idx}.jpg"
        seek = min(max(4.2, duration * pos), max(0.1, duration - 0.6))
        _frame(clip_path, seek, raw)
        base = Image.open(raw).convert("RGB").resize((1080, 1920), Image.LANCZOS)
        base = ImageEnhance.Contrast(base).enhance(1.06)
        base = ImageEnhance.Color(base).enhance(1.08)
        frame = base.convert("RGBA")
        frame.alpha_composite(_gradient((1080, 1920), 190, 150))

        draw = ImageDraw.Draw(frame)
        # The clip already has its hook burned in at the top. Anchor the thumbnail
        # text in the lower safe area (above the accent bar) so the two never stack.
        gap = 20
        heights = [draw.textbbox((0, 0), line, font=font, stroke_width=stroke)[3] -
                   draw.textbbox((0, 0), line, font=font, stroke_width=stroke)[1] for line in lines]
        y = 1816 - (sum(heights) + gap * (len(lines) - 1))
        for line, line_h in zip(lines, heights):
            bbox = draw.textbbox((0, 0), line, font=font, stroke_width=stroke)
            x = (1080 - (bbox[2] - bbox[0])) / 2
            draw.text((x, y), line, font=font, fill=(255, 255, 255, 255),
                      stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            y += line_h + gap

        draw.rectangle([(0, 1840), (1080, 1880)], fill=(255, 214, 0, 235))
        thumb = out_dir / f"{stem}.thumb_{idx}.jpg"
        frame.convert("RGB").save(thumb, quality=92, optimize=True)
        raw.unlink(missing_ok=True)
        thumbs.append(thumb)

    return thumbs
