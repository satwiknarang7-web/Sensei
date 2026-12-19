"""Ask Gemini to confirm each grabbed frame really shows the described visual."""

from pathlib import Path
from typing import List

from pydantic import BaseModel

from app.sensei import gemini
from app.sensei.frames import Figure
from app.utils.logger import get_logger

logger = get_logger(__name__)

BATCH = 6


class FrameVerdict(BaseModel):
    id: str
    ok: bool
    caption: str


class FrameCheck(BaseModel):
    verdicts: List[FrameVerdict]


PROMPT = """Each image below was captured from an educational video at a moment where this visual was expected:

{items}

For every image return:
- "id": the figure id,
- "ok": true only if the image clearly shows that teaching visual and it is readable (false for a face/talking head, a blurry transition, a blank or different screen),
- "caption": a short caption (max 15 words) telling a student what to look at in the image.
"""


def check_figures(figures: List[Figure]) -> List[Figure]:
    from google.genai import types

    with_images = [f for f in figures if f.image_path]
    verdicts = {}
    for i in range(0, len(with_images), BATCH):
        batch = with_images[i:i + BATCH]
        items = "\n".join(f"- Image {n + 1} = {f.id}: {f.type}: {f.description}" for n, f in enumerate(batch))
        parts = []
        for n, f in enumerate(batch):
            parts.append(types.Part(text=f"Image {n + 1} ({f.id}):"))
            parts.append(types.Part.from_bytes(data=Path(f.image_path).read_bytes(), mime_type="image/jpeg"))
        parts.append(types.Part(text=PROMPT.format(items=items)))
        try:
            result = gemini.generate_json(parts, FrameCheck, max_output_tokens=4096)
            verdicts.update({v.id: v for v in result.verdicts})
        except Exception as exc:
            logger.warning(f"[sensei] frame check failed for a batch, keeping those frames: {exc}")

    checked: List[Figure] = []
    for f in figures:
        v = verdicts.get(f.id)
        if v and f.image_path and not v.ok:
            # Wrong frame: drop the image but keep the figure as a link to the moment.
            Path(f.image_path).unlink(missing_ok=True)
            f.image_path, f.image_url = None, None
        if v and v.caption:
            f.caption = v.caption.strip()
        checked.append(f)
    rejected = sum(1 for v in verdicts.values() if not v.ok)
    logger.info(f"[sensei] frame check: {len(verdicts)} checked, {rejected} rejected")
    return checked
