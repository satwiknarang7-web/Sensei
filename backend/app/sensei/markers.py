"""Figure markers: tell the note writer which figures exist, then swap markers for images."""

import re
from typing import List

from app.sensei.frames import Figure

FIGURE_MARKER = re.compile(r"\*?Figure-\[(f_\d{3})\]\*?")


def fmt_time(seconds: int) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def youtube_link(video_id: str, seconds: int) -> str:
    return f"https://www.youtube.com/watch?v={video_id}&t={int(seconds)}s"


def figure_prompt_block(figures: List[Figure]) -> str:
    if not figures:
        return ""
    lines = [
        "FIGURES FROM THE VIDEO (these are real frames/moments from the video):",
        "Place each relevant figure on its own line, RIGHT AFTER the paragraph it explains, using exactly this marker: "
        "*Figure-[f_XXX]  (example: *Figure-[f_003]). Use every high-importance figure. Use each marker at most once. "
        "Do not invent figure ids and do not describe the image again after the marker.",
        "",
    ]
    for f in figures:
        text = f" | on screen: {f.on_screen_text}" if f.on_screen_text else ""
        lines.append(f"- {f.id} @ {fmt_time(f.t)} [{f.type}, {f.importance}] {f.description}{text}")
    return "\n".join(lines)


def _render(fig: Figure, number: int, video_id: str) -> str:
    title = fig.caption or fig.description
    link = youtube_link(fig.video_id or video_id, fig.t)
    if fig.image_url:
        return (
            f"\n![Figure {number}: {title}]({fig.image_url})\n\n"
            f"*Figure {number} — {title} · [watch this moment ({fmt_time(fig.t)})]({link})*\n"
        )
    return f"\n> 📺 **Figure {number} — {fig.description}** · [watch it in the video ({fmt_time(fig.t)})]({link})\n"


def replace_figure_markers(markdown: str, figures: List[Figure], video_id: str = "") -> str:
    """Swap *Figure-[f_XXX] markers for images/links; list unused important figures at the end."""
    by_id = {f.id: f for f in figures}
    used: List[str] = []

    def repl(m: re.Match) -> str:
        fid = m.group(1)
        fig = by_id.get(fid)
        if not fig or fid in used:
            return ""
        used.append(fid)
        return _render(fig, len(used), video_id)

    out = FIGURE_MARKER.sub(repl, markdown)

    leftovers = [f for f in figures if f.id not in used and (f.image_url or f.importance.lower() == "high")]
    if leftovers:
        out = out.rstrip() + "\n\n## More figures from the video\n"
        for f in leftovers:
            used.append(f.id)
            out += _render(f, len(used), video_id)
    return out
