"""Gemini watches a public YouTube video and reports what is shown.

Returns an outline, the moments where a teaching visual (diagram, slide,
equation, code, chart, table) is shown complete, and, when no captions were
available, a timestamped account of what is said.
"""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.sensei import gemini, settings, usage
from app.utils.logger import get_logger

logger = get_logger(__name__)


class WatchSection(BaseModel):
    title: str
    start: int = Field(description="Start time in seconds from the beginning of the full video")
    end: int = Field(description="End time in seconds from the beginning of the full video")


class VisualMoment(BaseModel):
    t: int = Field(description="Second when the visual first appears (from the start of the full video)")
    complete_at: int = Field(description="Second when the visual is complete/fully drawn (from the start of the full video)")
    type: str = Field(description="One of: diagram, slide, equation, code, chart, table, demo, other")
    description: str = Field(description="What the visual shows and what it teaches, 1-3 sentences")
    on_screen_text: str = Field(description="Important text, labels or formulas visible on screen; empty if none")
    importance: str = Field(description="high, medium or low")


class NarrationSegment(BaseModel):
    start: int
    end: int
    text: str = Field(description="Faithful, detailed account of what is said in this span")


class WatchResult(BaseModel):
    sections: List[WatchSection]
    visual_moments: List[VisualMoment]
    narration: List[NarrationSegment]


WATCH_PROMPT = """You are watching part of an educational video so that a student can get study notes with the video's own diagrams.

This request covers {span} of the video. Report ALL timestamps in whole seconds measured from the START OF THE FULL VIDEO (not from the start of this part).

Return JSON with:
1. "sections": the topics taught in this part, in order, with start/end seconds.
2. "visual_moments": every moment where a TEACHING VISUAL is on screen: diagrams, whiteboard drawings, slides with real content, equations, code, charts, tables, labelled figures, important demos.
   - Skip talking heads, title cards, intros/outros, sponsor segments and decorative b-roll.
   - Report each distinct visual ONCE. For whiteboards and animated slides that build up over time, set "complete_at" to the moment it is MOST COMPLETE (just before it is erased or the slide changes).
   - "description" must say what the visual shows AND which idea it explains.
   - Copy important on-screen labels, formulas or code into "on_screen_text".
   - "importance": high = essential to understanding, medium = helpful, low = minor.
3. "narration": {narration_rule}
"""

NARRATION_ON = (
    "a timestamped, detailed and faithful account of what the speaker says, in segments of about 30-60 seconds, "
    "keeping examples, definitions, numbers and formulas. Write it in the video's spoken language."
)
NARRATION_OFF = "return an empty list (captions are already available)."


def _fmt(seconds: int) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _parts(duration: Optional[float]) -> List[Optional[tuple]]:
    """Split the video into (start, end) ranges; [None] means 'whole video in one request'."""
    if not duration or duration <= 0:
        return [None]
    size = settings.watch_part_seconds()
    total = int(duration)
    if total <= size * 1.25:
        return [None]
    return [(s, min(s + size, total)) for s in range(0, total, size)]


def _fix_offsets(result: WatchResult, start: int, end: int) -> WatchResult:
    """If Gemini returned times relative to the clip, shift them to absolute."""
    times = [m.complete_at for m in result.visual_moments] + [s.start for s in result.sections]
    if start > 0 and times and max(times) < start and max(times) <= (end - start) + 5:
        for m in result.visual_moments:
            m.t += start
            m.complete_at += start
        for s in result.sections:
            s.start += start
            s.end += start
        for n in result.narration:
            n.start += start
            n.end += start
    return result


def watch_youtube(video_url: str, duration: Optional[float], need_narration: bool) -> WatchResult:
    """Run Gemini over the whole video (in parts if long) and merge the results."""
    from google.genai import types

    merged = WatchResult(sections=[], visual_moments=[], narration=[])
    for rng in _parts(duration):
        seconds = (rng[1] - rng[0]) if rng else int(duration or 0)
        usage.check_and_add(seconds)
        if rng:
            video_part = types.Part(
                file_data=types.FileData(file_uri=video_url),
                video_metadata=types.VideoMetadata(start_offset=f"{rng[0]}s", end_offset=f"{rng[1]}s"),
            )
            span = f"{_fmt(rng[0])} to {_fmt(rng[1])}"
        else:
            video_part = types.Part(file_data=types.FileData(file_uri=video_url))
            span = "the whole video"
        prompt = WATCH_PROMPT.format(span=span, narration_rule=NARRATION_ON if need_narration else NARRATION_OFF)
        logger.info(f"[sensei] Gemini watching {video_url} ({span})")
        result = gemini.generate_json([video_part, types.Part(text=prompt)], WatchResult, low_media_resolution=True)
        if rng:
            result = _fix_offsets(result, rng[0], rng[1])
        merged.sections.extend(result.sections)
        merged.visual_moments.extend(result.visual_moments)
        merged.narration.extend(result.narration)

    merged.visual_moments.sort(key=lambda m: m.complete_at)
    merged.narration.sort(key=lambda n: n.start)
    logger.info(
        f"[sensei] watch done: {len(merged.sections)} sections, "
        f"{len(merged.visual_moments)} visual moments, {len(merged.narration)} narration segments"
    )
    return merged
