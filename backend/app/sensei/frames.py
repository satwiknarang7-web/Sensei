"""Grab the frames Gemini pointed at.

For each visual moment, read a few frames around ``complete_at`` straight from the
YouTube stream (only seconds of video are fetched), keep the sharpest, and drop
near-duplicates. Falls back to a local video file when one was downloaded.
If YouTube blocks the server, figures are kept without an image and the notes
link to the moment in the video instead.
"""

import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from PIL import Image, ImageFilter, ImageStat

from app.sensei import settings
from app.sensei.watch import VisualMoment
from app.utils.logger import get_logger

logger = get_logger(__name__)

IMPORTANCE_RANK = {"high": 0, "medium": 1, "low": 2}


@dataclass
class Figure:
    id: str
    t: int
    type: str
    description: str
    on_screen_text: str
    importance: str
    image_path: Optional[str] = None
    image_url: Optional[str] = None
    caption: str = ""
    sharpness: float = 0.0
    hash: Optional[int] = field(default=None, repr=False)
    video_id: Optional[str] = None  # set when notes combine several videos


def _stream_url(video_url: str) -> tuple[str, dict]:
    import yt_dlp

    from app.sensei.youtube import ytdlp_options

    opts = ytdlp_options(format="bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/b")
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(video_url, download=False)
    url = info.get("url")
    if not url and info.get("requested_formats"):
        url = info["requested_formats"][0].get("url")
    if not url:
        raise RuntimeError("no stream URL returned")
    return url, info.get("http_headers") or {}


def _grab(source: str, second: float, out: Path, headers: dict) -> bool:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if source.startswith("http"):
        ua = headers.get("User-Agent")
        if ua:
            cmd += ["-user_agent", ua]
    cmd += ["-ss", f"{max(0.0, second):.2f}", "-i", source, "-frames:v", "1", "-q:v", "3", "-y", str(out)]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=90)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0 and out.exists() and out.stat().st_size > 0


def sharpness(path: Path) -> float:
    with Image.open(path) as im:
        g = im.convert("L")
        g.thumbnail((640, 640))
        return float(ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0])


def dhash(path: Path) -> int:
    with Image.open(path) as im:
        g = im.convert("L").resize((9, 8))
        px = list(g.get_flattened_data() if hasattr(g, "get_flattened_data") else g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return bits


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def select_moments(moments: List[VisualMoment]) -> List[VisualMoment]:
    """Keep the most important moments (up to SENSEI_MAX_FIGURES), in time order."""
    ranked = sorted(moments, key=lambda m: (IMPORTANCE_RANK.get(m.importance.lower(), 1), m.complete_at))
    keep = ranked[: settings.max_figures()]
    return sorted(keep, key=lambda m: m.complete_at)


def grab_figures(video_url: str, moments: List[VisualMoment], output_dir: str, image_base_url: str,
                 task_id: str, local_video: Optional[str] = None) -> List[Figure]:
    figures = [
        Figure(
            id=f"f_{i + 1:03d}", t=int(m.complete_at), type=m.type, description=m.description,
            on_screen_text=m.on_screen_text, importance=m.importance,
        )
        for i, m in enumerate(select_moments(moments))
    ]
    if not figures:
        return []

    source, headers = None, {}
    if local_video and Path(local_video).exists():
        source = local_video
    else:
        try:
            source, headers = _stream_url(video_url)
        except Exception as exc:
            logger.warning(f"[sensei] cannot read the video stream ({exc}); figures will link to the video instead")

    if not source:
        return figures

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_task = "".join(c for c in (task_id or "task") if c.isalnum() or c in "-_")[:40]
    kept: List[Figure] = []
    failures = 0
    for fig in figures:
        best: Optional[tuple[float, Path]] = None
        for offset in (-1.0, 0.0, 1.0):
            tmp = out_dir / f"sensei_{safe_task}_{fig.id}_{uuid.uuid4().hex[:6]}.jpg"
            if _grab(source, fig.t + offset, tmp, headers):
                score = sharpness(tmp)
                if best is None or score > best[0]:
                    if best:
                        best[1].unlink(missing_ok=True)
                    best = (score, tmp)
                else:
                    tmp.unlink(missing_ok=True)
        if not best:
            failures += 1
            kept.append(fig)
            if failures >= 3 and not any(f.image_path for f in kept):
                logger.warning("[sensei] frame grabs keep failing; skipping the rest")
                kept.extend(f for f in figures if f not in kept)
                break
            continue
        fig.sharpness, path = best
        fig.hash = dhash(path)
        # Near-duplicate of an earlier figure (same slide/board)? Keep the later, more complete one.
        dup = next((k for k in kept if k.hash is not None and _hamming(k.hash, fig.hash) <= 6), None)
        if dup:
            Path(dup.image_path).unlink(missing_ok=True)
            dup.image_path, dup.t, dup.hash, dup.sharpness = str(path), fig.t, fig.hash, fig.sharpness
            dup.description = fig.description if len(fig.description) > len(dup.description) else dup.description
            continue
        fig.image_path = str(path)
        kept.append(fig)

    for fig in kept:
        if fig.image_path:
            fig.image_url = f"{image_base_url.rstrip('/')}/{Path(fig.image_path).name}"
    logger.info(f"[sensei] figures: {sum(1 for f in kept if f.image_path)} with images, "
                f"{sum(1 for f in kept if not f.image_path)} link-only")
    return kept
