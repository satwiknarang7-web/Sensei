"""Reading sources in the background: YouTube videos, PDFs and web pages.

Each handler runs in a queue worker (see jobs.py) with the student's own Gemini key, updates the source's
progress line as it goes so the student can watch it, and checks between steps whether it was cancelled.
Pasted text needs no reading and is ready as soon as it is added.
"""

import io
import re
import shutil
import tempfile
from typing import List, Optional

from pydantic import BaseModel

from app.db.engine import SessionLocal
from app.sensei import accounts, gemini, jobs, limits, models, safe_fetch, settings, youtube
from app.sensei.context import acting_as
from app.utils.logger import get_logger

logger = get_logger(__name__)

PDF_MAGIC = b"%PDF-"


class SourceProblem(Exception):
    """A problem with the source itself; the message is shown to the student."""


# ---------- small helpers ----------

def _update(source_id: str, **fields) -> None:
    db = SessionLocal()
    try:
        src = db.get(models.Source, source_id)
        if src is None:
            raise jobs.JobCancelled()
        for k, v in fields.items():
            setattr(src, k, v)
        src.updated_at = models.now()
        db.commit()
    finally:
        db.close()


def _load(source_id: str) -> models.Source:
    db = SessionLocal()
    try:
        src = db.get(models.Source, source_id)
        if src is None:
            raise jobs.JobCancelled()
        db.expunge(src)
        return src
    finally:
        db.close()


def _step(job_id: str, source_id: str, text: str) -> None:
    jobs.check_cancelled(job_id)
    _update(source_id, status="processing", progress=text)


def _run(job_id: str, source_id: str, user_id: str, work) -> None:
    """Common wrapper: the student's key, cancellation, and friendly failure messages."""
    user = accounts.get_user(user_id)
    if user is None:
        raise jobs.JobCancelled()
    try:
        with acting_as(user.id, accounts.gemini_key_for(user)):
            work(user)
    except jobs.JobCancelled:
        raise
    except (SourceProblem, limits.LimitReached, youtube.NotYouTube, safe_fetch.FetchError) as exc:
        _update(source_id, status="failed", progress=None, error=str(exc), upload=None)
        raise
    except Exception as exc:
        logger.exception(f"[sources] {source_id} failed")
        _update(source_id, status="failed", progress=None, error=gemini.friendly_error(exc), upload=None)
        raise


# ---------- YouTube ----------

def _store_figures(source_id: str, user_id: str, figures) -> int:
    """Save grabbed frames in the database (the free server's disk is wiped on restart)."""
    from pathlib import Path

    total = 0
    db = SessionLocal()
    try:
        db.query(models.Figure).filter_by(source_id=source_id).delete()
        for f in figures:
            data = None
            if f.image_path and Path(f.image_path).is_file():
                data = Path(f.image_path).read_bytes()
                total += len(data)
            db.add(models.Figure(
                source_id=source_id, user_id=user_id, figure_key=f.id, t=int(f.t),
                caption=f.caption or None, data=data,
                info=models.dumps({"type": f.type, "description": f.description,
                                   "on_screen_text": f.on_screen_text, "importance": f.importance}),
            ))
        db.commit()
    finally:
        db.close()
    return total


def process_youtube(job_id: str, source_id: str, user_id: str) -> None:
    def work(user):
        src = _load(source_id)
        meta = models.loads(src.meta, {})
        video_id = meta.get("video_id") or youtube.parse_video_id(src.url or "")

        _step(job_id, source_id, "Looking up the video")
        info = youtube.video_info(video_id)
        if info.is_live:
            raise SourceProblem("Live streams can't be read. Add the video after the stream has ended.")
        limits.check_video_length(user, info.duration)
        meta.update({"video_id": video_id, "cover": info.cover, "channel": info.channel})
        _update(source_id, title=info.title, duration_seconds=info.duration, meta=models.dumps(meta))

        _step(job_id, source_id, "Reading the captions")
        captions = youtube.fetch_captions(video_id)

        watched = None
        if settings.watch_enabled():
            _step(job_id, source_id, "Watching the video" + ("" if captions else " and listening (no captions)"))
            from app.sensei.watch import watch_youtube

            watched = watch_youtube(youtube.watch_url(video_id), info.duration, need_narration=not captions)

        if captions:
            transcript = captions
        elif watched and watched.narration:
            transcript = {"language": None, "from": "gemini",
                          "segments": [{"start": n.start, "end": n.end, "text": n.text} for n in watched.narration]}
        else:
            raise SourceProblem("This video has no captions and Sensei couldn't follow what's said.")

        figure_bytes = 0
        if watched and watched.visual_moments:
            _step(job_id, source_id, "Grabbing the diagrams")
            from app.sensei.frame_check import check_figures
            from app.sensei.frames import grab_figures

            tmp = tempfile.mkdtemp(prefix="sensei_frames_")
            try:
                figures = grab_figures(youtube.watch_url(video_id), watched.visual_moments, tmp, "", source_id)
                if figures and settings.frame_check_enabled():
                    jobs.check_cancelled(job_id)
                    figures = check_figures(figures)
                figure_bytes = _store_figures(source_id, user.id, figures)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        duration = info.duration or int(max((s["end"] for s in transcript["segments"]), default=0)) or None
        content = models.dumps({
            "language": transcript.get("language"),
            "transcript_from": transcript.get("from"),
            "segments": transcript["segments"],
            "sections": [s.model_dump() for s in watched.sections] if watched else [],
        })
        jobs.check_cancelled(job_id)
        _update(source_id, status="ready", progress=None, error=None, content=content,
                duration_seconds=duration, size_bytes=len(content.encode("utf-8")) + figure_bytes)

        if meta.get("auto_notes"):  # a video added on its own gets study notes straight away, as in v1
            try:
                from app.sensei.notebooks import create_notes_output

                create_notes_output(user, src.notebook_id, [source_id], count=False)
            except Exception as exc:
                logger.warning(f"[sources] couldn't start notes for {source_id}: {exc}")

    _run(job_id, source_id, user_id, work)


# ---------- PDF ----------

class PdfPage(BaseModel):
    page: int
    text: str


class PdfPages(BaseModel):
    pages: List[PdfPage]


PDF_PROMPT = """This PDF is study material (it may be scanned, or slides). Transcribe the readable content of
every page, in order: headings, body text, bullet points, labels in figures, tables (as Markdown) and
formulas (as LaTeX). Return JSON: {"pages": [{"page": 1, "text": "..."}, ...]}. Use page numbers starting at 1."""


def pdf_page_count(data: bytes) -> int:
    """Check an upload really is a readable PDF and count its pages. Raises SourceProblem."""
    if not data.startswith(PDF_MAGIC):
        raise SourceProblem("That file isn't a PDF. Slides can be saved as PDF from PowerPoint, Keynote or Google Slides.")
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise SourceProblem("That PDF is password-protected. Save a copy without a password and upload that.")
        return len(reader.pages)
    except SourceProblem:
        raise
    except Exception:
        raise SourceProblem("That PDF couldn't be opened. It may be damaged.")


def _clean(text: str) -> str:
    text = re.sub(r"[ \t\u00a0]+", " ", text or "")
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def process_pdf(job_id: str, source_id: str, user_id: str) -> None:
    def work(user):
        src = _load(source_id)
        if not src.upload:
            raise SourceProblem("The uploaded file is missing. Remove this source and upload it again.")
        data = bytes(src.upload)
        _step(job_id, source_id, "Reading the pages")
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            reader.decrypt("")
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            if i % 10 == 0:
                jobs.check_cancelled(job_id)
            try:
                pages.append({"page": i, "text": _clean(page.extract_text() or "")})
            except Exception:
                pages.append({"page": i, "text": ""})

        chars = sum(len(p["text"]) for p in pages)
        if chars < 80 * max(1, len(pages)):  # mostly images: scanned pages or picture slides
            if not accounts.gemini_key_for(user):
                raise SourceProblem("This PDF is scanned (pictures of pages). Add your Gemini key so Sensei can read it.")
            _step(job_id, source_id, "Reading scanned pages with Gemini")
            from google.genai import types

            result = gemini.generate_json(
                [types.Part.from_bytes(data=data, mime_type="application/pdf"), types.Part(text=PDF_PROMPT)],
                PdfPages, max_output_tokens=65536)
            pages = [{"page": p.page, "text": _clean(p.text)} for p in result.pages if p.text.strip()]
            chars = sum(len(p["text"]) for p in pages)
        if chars < 20:
            raise SourceProblem("No readable text was found in this PDF.")
        limits.check_text_length(user, chars)

        content = models.dumps({"pages": pages})
        jobs.check_cancelled(job_id)
        _update(source_id, status="ready", progress=None, error=None, content=content, upload=None,
                pages=len(reader.pages), size_bytes=len(content.encode("utf-8")))

    _run(job_id, source_id, user_id, work)


# ---------- web pages ----------

DROP_TAGS = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg", "iframe",
             "button", "template", "canvas"]


def extract_page(html: bytes, content_type: str) -> tuple[str, str]:
    """(title, readable text) from a fetched page."""
    if content_type == "text/plain":
        text = html.decode("utf-8", errors="replace")
        return "", _clean(text)
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    title = ""
    og = soup.find("meta", attrs={"property": "og:title"})
    if og and og.get("content"):
        title = og["content"]
    elif soup.title and soup.title.string:
        title = soup.title.string
    for tag in soup(DROP_TAGS):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    lines = []
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "blockquote", "td", "th", "figcaption"]):
        if el.find(["p", "li"]) and el.name not in ("li",):
            continue  # a container: its children are listed themselves
        text = el.get_text(" ", strip=True)
        if not text:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            text = "#" * int(el.name[1]) + " " + text
        elif el.name == "li":
            text = "- " + text
        lines.append(text)
    body = _clean("\n\n".join(lines)) if lines else _clean(root.get_text("\n", strip=True))
    return " ".join(title.split())[:300], body


def process_web(job_id: str, source_id: str, user_id: str) -> None:
    def work(user):
        src = _load(source_id)
        _step(job_id, source_id, "Opening the page")
        fetched = safe_fetch.fetch(src.url or "", max_bytes=5 * 1024 * 1024,
                                   allowed_types=("text/html", "application/xhtml+xml", "text/plain"))
        _step(job_id, source_id, "Picking out the text")
        title, text = extract_page(fetched.body, fetched.content_type)
        if len(text) < 200:
            raise SourceProblem("Sensei couldn't find readable text on that page. It may need JavaScript or a login; "
                                "try copying the text and using Paste text instead.")
        limits.check_text_length(user, len(text))
        content = models.dumps({"text": text, "final_url": fetched.url})
        _update(source_id, status="ready", progress=None, error=None, content=content,
                title=title or src.title, size_bytes=len(content.encode("utf-8")))

    _run(job_id, source_id, user_id, work)


# ---------- text the AI reads ----------

def fmt_time(seconds: float) -> str:
    seconds = int(seconds or 0)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def source_text(src: models.Source, max_chars: Optional[int] = None) -> str:
    """A source's content as plain lines, tagged with times (videos) or pages (PDFs) for citations."""
    content = models.loads(src.content, {}) or {}
    if src.kind == "youtube":
        lines, buf, start = [], [], None
        for seg in content.get("segments", []):
            if start is None:
                start = seg["start"]
            buf.append(seg["text"])
            if seg["end"] - start >= 20:  # group captions into ~20 second lines
                lines.append(f"[{fmt_time(start)}] {' '.join(buf)}")
                buf, start = [], None
        if buf:
            lines.append(f"[{fmt_time(start or 0)}] {' '.join(buf)}")
        text = "\n".join(lines)
    elif src.kind == "pdf":
        text = "\n\n".join(f"[page {p['page']}]\n{p['text']}" for p in content.get("pages", []))
    else:
        text = content.get("text", "")
    if max_chars and len(text) > max_chars:
        text = text[:max_chars] + "\n[…the rest of this source was left out to fit]"
    return text


def register() -> None:
    jobs.register("source.youtube", "video", process_youtube)
    jobs.register("source.pdf", "light", process_pdf)
    jobs.register("source.web", "light", process_web)
