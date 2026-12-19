"""Sensei's diagram-aware steps, called from BiliNote's NoteGenerator.

watch (Gemini) -> grab frames -> check frames -> figure list for the note writer.
"""

from dataclasses import dataclass, field
from typing import List, Optional

import requests

from app.models.audio_model import AudioDownloadResult
from app.models.transcriber_model import TranscriptResult, TranscriptSegment
from app.sensei import settings
from app.sensei.frame_check import check_figures
from app.sensei.frames import Figure, grab_figures
from app.sensei.markers import figure_prompt_block
from app.sensei.watch import watch_youtube
from app.utils.logger import get_logger
from app.utils.url_parser import extract_video_id

logger = get_logger(__name__)

SENSEI_STYLE = "sensei"


@dataclass
class VisualResult:
    figures: List[Figure] = field(default_factory=list)
    narration_transcript: Optional[TranscriptResult] = None
    prompt_block: str = ""


def is_sensei_job(style: Optional[str], platform: str) -> bool:
    return style == SENSEI_STYLE and platform == "youtube" and settings.watch_enabled()


def youtube_meta_fallback(video_url: str) -> AudioDownloadResult:
    """Basic metadata from YouTube's public oEmbed endpoint (no download, no key)."""
    video_id = extract_video_id(video_url, "youtube")
    title, cover = video_id, f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    try:
        r = requests.get(
            "https://www.youtube.com/oembed",
            params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
            timeout=15,
        )
        if r.ok:
            data = r.json()
            title = data.get("title") or title
            cover = data.get("thumbnail_url") or cover
    except Exception as exc:
        logger.warning(f"[sensei] oEmbed lookup failed: {exc}")
    return AudioDownloadResult(
        file_path="", title=title, duration=0, cover_url=cover, platform="youtube",
        video_id=video_id, raw_info={"tags": []}, video_path=None,
    )


def run_visuals(video_url: str, audio_meta: AudioDownloadResult, need_narration: bool, task_id: str,
                image_dir: str, image_base_url: str, local_video: Optional[str] = None) -> VisualResult:
    video_id = audio_meta.video_id or extract_video_id(video_url, "youtube")
    canonical = f"https://www.youtube.com/watch?v={video_id}"
    watched = watch_youtube(canonical, audio_meta.duration, need_narration)

    result = VisualResult()
    if need_narration and watched.narration:
        segments = [TranscriptSegment(start=float(n.start), end=float(n.end), text=n.text) for n in watched.narration]
        result.narration_transcript = TranscriptResult(
            language=None,
            full_text="\n".join(s.text for s in segments),
            segments=segments,
            raw={"source": "gemini-watch"},
        )

    figures = grab_figures(canonical, watched.visual_moments, image_dir, image_base_url, task_id, local_video)
    if figures and settings.frame_check_enabled():
        figures = check_figures(figures)
    result.figures = figures
    result.prompt_block = figure_prompt_block(figures)
    return result
