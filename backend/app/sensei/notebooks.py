"""Notebook, source and study-output endpoints.

Every item is looked up together with its owner, so a student can only ever see or change their own
(another student's id gives the same "not found" as an id that doesn't exist).
"""

import json
import random
from datetime import timezone
from typing import List, Optional

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.db.engine import SessionLocal
from app.sensei import accounts, jobs, limits, models, safe_fetch, sources, youtube
from app.sensei.http import fail, ok

router = APIRouter()

EMOJIS = ["📘", "📗", "📙", "📕", "🧪", "🧬", "🧮", "🌍", "🎨", "🎵", "💡", "🔭", "⚙️", "🧠", "📐", "🏛️"]
NOT_FOUND = "Not found"


class NeedKey(Exception):
    pass


def _user(request: Request) -> accounts.User:
    return request.state.sensei_user


def _iso(dt) -> Optional[str]:
    """ISO time, always marked as UTC (SQLite hands times back without their time zone)."""
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _own(db, model, item_id: str, user_id: str):
    if not item_id or len(item_id) > 40:
        return None
    row = db.get(model, item_id)
    return row if row is not None and row.user_id == user_id else None


def source_out(src: models.Source, position: Optional[int] = None) -> dict:
    meta = models.loads(src.meta, {}) or {}
    return {
        "id": src.id, "notebook_id": src.notebook_id, "kind": src.kind, "title": src.title, "url": src.url,
        "status": src.status, "progress": src.progress, "error": src.error,
        "duration_seconds": src.duration_seconds, "pages": src.pages, "selected": bool(src.selected),
        "cover": meta.get("cover"), "channel": meta.get("channel"), "video_id": meta.get("video_id"),
        "queue_position": position, "size_bytes": src.size_bytes,
        "created_at": _iso(src.created_at), "updated_at": _iso(src.updated_at),
    }


def output_out(out: models.Output, position: Optional[int] = None) -> dict:
    return {
        "id": out.id, "notebook_id": out.notebook_id, "kind": out.kind, "title": out.title,
        "status": out.status, "error": out.error, "source_ids": models.loads(out.source_ids, []),
        "queue_position": position, "created_at": _iso(out.created_at),
    }


def _touch(db, notebook_id: str) -> None:
    nb = db.get(models.Notebook, notebook_id)
    if nb:
        nb.updated_at = models.now()


def _start_generation(user: accounts.User, needs_key: bool) -> None:
    """Checks before work that uses Gemini or the queue; raises LimitReached / NeedKey."""
    limits.check_generation(user)
    if needs_key and not accounts.gemini_key_for(user):
        raise NeedKey()


def _count_generation(user: accounts.User) -> None:
    limits.record(user.id, "generation")
    if accounts.uses_shared_key(user):
        limits.record("*shared*", "generation")


def _guarded(fn):
    """Turn the expected problems into messages for the student."""
    try:
        return fn()
    except limits.LimitReached as exc:
        return fail(str(exc), 429)
    except NeedKey:
        return fail("Add your free Gemini key on the Account page first.", 400, {"need_key": True})
    except (youtube.NotYouTube, safe_fetch.FetchError, sources.SourceProblem) as exc:
        return fail(str(exc), 400)


# ---------- notebooks ----------

class NotebookBody(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    emoji: Optional[str] = Field(None, max_length=16)


def _list_notebooks(user_id: str) -> list:
    from sqlalchemy import func

    db = SessionLocal()
    try:
        counts = dict(db.query(models.Source.notebook_id, func.count(models.Source.id))
                      .filter(models.Source.user_id == user_id).group_by(models.Source.notebook_id).all())
        rows = (db.query(models.Notebook).filter_by(user_id=user_id)
                .order_by(models.Notebook.updated_at.desc()).all())
        return [{"id": nb.id, "title": nb.title, "emoji": nb.emoji, "source_count": counts.get(nb.id, 0),
                 "created_at": _iso(nb.created_at), "updated_at": _iso(nb.updated_at)} for nb in rows]
    finally:
        db.close()


@router.get("/notebooks")
async def list_notebooks(request: Request):
    return ok(await run_in_threadpool(_list_notebooks, _user(request).id))


@router.post("/notebooks")
async def create_notebook(body: NotebookBody, request: Request):
    user = _user(request)

    def work():
        limits.check_new_notebook(user)
        db = SessionLocal()
        try:
            nb = models.Notebook(user_id=user.id, title=(body.title or "").strip() or "Untitled notebook",
                                 emoji=body.emoji or random.choice(EMOJIS))
            db.add(nb)
            db.commit()
            return ok({"id": nb.id, "title": nb.title, "emoji": nb.emoji, "source_count": 0,
                       "created_at": _iso(nb.created_at), "updated_at": _iso(nb.updated_at)})
        finally:
            db.close()

    return await run_in_threadpool(_guarded, work)


def _notebook_detail(notebook_id: str, user_id: str):
    db = SessionLocal()
    try:
        nb = _own(db, models.Notebook, notebook_id, user_id)
        if nb is None:
            return None
        srcs = (db.query(models.Source).filter_by(notebook_id=nb.id)
                .order_by(models.Source.created_at.asc()).all())
        outs = (db.query(models.Output).filter_by(notebook_id=nb.id)
                .order_by(models.Output.created_at.desc()).all())
        waiting = [s.id for s in srcs if s.status == "queued"] + [o.id for o in outs if o.status == "queued"]
        positions = jobs.queue_positions(waiting)
        return {
            "id": nb.id, "title": nb.title, "emoji": nb.emoji,
            "created_at": _iso(nb.created_at), "updated_at": _iso(nb.updated_at),
            "sources": [source_out(s, positions.get(s.id)) for s in srcs],
            "outputs": [output_out(o, positions.get(o.id)) for o in outs],
        }
    finally:
        db.close()


@router.get("/notebooks/{notebook_id}")
async def get_notebook(notebook_id: str, request: Request):
    data = await run_in_threadpool(_notebook_detail, notebook_id, _user(request).id)
    return ok(data) if data else fail(NOT_FOUND, 404)


@router.patch("/notebooks/{notebook_id}")
async def update_notebook(notebook_id: str, body: NotebookBody, request: Request):
    def work():
        db = SessionLocal()
        try:
            nb = _own(db, models.Notebook, notebook_id, _user(request).id)
            if nb is None:
                return fail(NOT_FOUND, 404)
            if body.title is not None:
                nb.title = body.title.strip() or "Untitled notebook"
            if body.emoji:
                nb.emoji = body.emoji
            nb.updated_at = models.now()
            db.commit()
            return ok({"id": nb.id, "title": nb.title, "emoji": nb.emoji})
        finally:
            db.close()

    return await run_in_threadpool(work)


def delete_notebook_data(db, notebook_id: str, user_id: str) -> None:
    source_ids = [s.id for s in db.query(models.Source.id).filter_by(notebook_id=notebook_id).all()]
    output_ids = [o.id for o in db.query(models.Output.id).filter_by(notebook_id=notebook_id).all()]
    for target in source_ids + output_ids:
        jobs.cancel(target, user_id)
    if source_ids:
        db.query(models.Figure).filter(models.Figure.source_id.in_(source_ids)).delete(synchronize_session=False)
    if output_ids:
        db.query(models.StudyProgress).filter(models.StudyProgress.output_id.in_(output_ids)).delete(
            synchronize_session=False)
    for model in (models.Source, models.Output, models.ChatMessage, models.UserNote):
        db.query(model).filter_by(notebook_id=notebook_id).delete(synchronize_session=False)
    db.query(models.Notebook).filter_by(id=notebook_id).delete(synchronize_session=False)


@router.delete("/notebooks/{notebook_id}")
async def delete_notebook(notebook_id: str, request: Request):
    def work():
        db = SessionLocal()
        try:
            user_id = _user(request).id
            if _own(db, models.Notebook, notebook_id, user_id) is None:
                return fail(NOT_FOUND, 404)
            delete_notebook_data(db, notebook_id, user_id)
            db.commit()
            return ok(msg="Notebook deleted")
        finally:
            db.close()

    return await run_in_threadpool(work)


# ---------- adding sources ----------

class UrlBody(BaseModel):
    url: str = Field(..., max_length=2000)


class TextBody(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    text: str = Field(..., max_length=2_100_000)


def _add_source(request: Request, notebook_id: str, *, kind: str, title: str, url: Optional[str] = None,
                meta: Optional[dict] = None, job: Optional[str] = None, needs_key: bool = False,
                content: Optional[str] = None, upload: Optional[bytes] = None, pages: Optional[int] = None,
                count: bool = True, extra_bytes: int = 0):
    user = _user(request)
    db = SessionLocal()
    try:
        nb = _own(db, models.Notebook, notebook_id, user.id)
        if nb is None:
            return fail(NOT_FOUND, 404)
        limits.check_new_source(user, nb.id, extra_bytes)
        if count:
            _start_generation(user, needs_key)
        if kind == "youtube":
            for s in db.query(models.Source).filter_by(notebook_id=nb.id, kind="youtube").all():
                if (models.loads(s.meta, {}) or {}).get("video_id") == (meta or {}).get("video_id") \
                        and s.status not in ("failed", "cancelled"):
                    return fail("That video is already in this notebook.", 400)
        src = models.Source(notebook_id=nb.id, user_id=user.id, kind=kind, title=title[:300], url=url,
                            status="queued" if job else "ready", meta=models.dumps(meta or {}),
                            content=content, upload=upload, pages=pages,
                            size_bytes=len(content.encode("utf-8")) if content else len(upload or b""))
        db.add(src)
        _touch(db, nb.id)
        db.commit()
        if job:
            jobs.enqueue(job, user.id, src.id)
            if count:
                _count_generation(user)
        position = jobs.queue_positions([src.id]).get(src.id)
        return ok(source_out(src, position), msg="Added" if not job else "Added to the queue")
    finally:
        db.close()


@router.post("/notebooks/{notebook_id}/sources/youtube")
async def add_youtube(notebook_id: str, body: UrlBody, request: Request):
    def work():
        video_id = youtube.parse_video_id(body.url)
        return _add_source(request, notebook_id, kind="youtube", title="YouTube video",
                           url=youtube.watch_url(video_id), job="source.youtube", needs_key=True,
                           meta={"video_id": video_id, "cover": youtube.cover_url(video_id), "auto_notes": True})

    return await run_in_threadpool(_guarded, work)


@router.post("/notebooks/{notebook_id}/sources/web")
async def add_web(notebook_id: str, body: UrlBody, request: Request):
    def work():
        url = body.url.strip()
        if "://" not in url:
            url = "https://" + url
        safe_fetch.check_url(url)
        try:
            youtube.parse_video_id(url)
            raise sources.SourceProblem("That's a YouTube link: use the YouTube tab for videos.")
        except youtube.NotYouTube:
            pass
        from urllib.parse import urlsplit

        return _add_source(request, notebook_id, kind="web", title=urlsplit(url).hostname or url, url=url,
                           job="source.web")

    return await run_in_threadpool(_guarded, work)


@router.post("/notebooks/{notebook_id}/sources/text")
async def add_text(notebook_id: str, body: TextBody, request: Request):
    def work():
        text = sources._clean(body.text)
        if len(text) < 20:
            raise sources.SourceProblem("Paste a bit more text (at least a sentence or two).")
        limits.check_text_length(_user(request), len(text))
        title = (body.title or "").strip() or (text.splitlines()[0][:80] if text else "Pasted text")
        content = models.dumps({"text": text})
        return _add_source(request, notebook_id, kind="text", title=title, content=content, count=False,
                           extra_bytes=len(content.encode("utf-8")))

    return await run_in_threadpool(_guarded, work)


@router.post("/notebooks/{notebook_id}/sources/pdf")
async def add_pdf(notebook_id: str, request: Request, file: UploadFile = File(...)):
    user = _user(request)
    cap = limits.get("max_pdf_mb") * 1024 * 1024
    data = await file.read(cap + 1)
    await file.close()

    def work():
        pages = sources.pdf_page_count(data)
        limits.check_pdf(user, len(data), pages)
        name = (file.filename or "Document.pdf").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        title = name[:-4] if name.lower().endswith(".pdf") else name
        return _add_source(request, notebook_id, kind="pdf", title=title or "Document", job="source.pdf",
                           upload=data, pages=pages, extra_bytes=len(data))

    if len(data) > cap:
        return fail(f"PDFs can be up to {limits.get('max_pdf_mb')} MB.", 413)
    return await run_in_threadpool(_guarded, work)


# ---------- one source ----------

class SourcePatch(BaseModel):
    title: Optional[str] = Field(None, max_length=300)
    selected: Optional[bool] = None


def _source_detail(source_id: str, user_id: str):
    db = SessionLocal()
    try:
        src = _own(db, models.Source, source_id, user_id)
        if src is None:
            return None
        data = source_out(src, jobs.queue_positions([src.id]).get(src.id))
        content = models.loads(src.content, {}) or {}
        data["content"] = content
        figs = db.query(models.Figure).filter_by(source_id=src.id).order_by(models.Figure.t.asc()).all()
        data["figures"] = [{
            "id": f.id, "t": f.t, "caption": f.caption, "has_image": f.data is not None,
            "description": (models.loads(f.info, {}) or {}).get("description", ""),
        } for f in figs]
        return data
    finally:
        db.close()


@router.get("/sources/{source_id}")
async def get_source(source_id: str, request: Request):
    data = await run_in_threadpool(_source_detail, source_id, _user(request).id)
    return ok(data) if data else fail(NOT_FOUND, 404)


@router.patch("/sources/{source_id}")
async def update_source(source_id: str, body: SourcePatch, request: Request):
    def work():
        db = SessionLocal()
        try:
            src = _own(db, models.Source, source_id, _user(request).id)
            if src is None:
                return fail(NOT_FOUND, 404)
            if body.title is not None and body.title.strip():
                src.title = body.title.strip()
            if body.selected is not None:
                src.selected = body.selected
            db.commit()
            return ok(source_out(src))
        finally:
            db.close()

    return await run_in_threadpool(work)


@router.post("/sources/{source_id}/cancel")
async def cancel_source(source_id: str, request: Request):
    def work():
        user_id = _user(request).id
        db = SessionLocal()
        try:
            src = _own(db, models.Source, source_id, user_id)
            if src is None:
                return fail(NOT_FOUND, 404)
            if src.status not in ("queued", "processing"):
                return fail("This source isn't waiting or being read.", 400)
            jobs.cancel(src.id, user_id)
            src.status, src.progress, src.upload = "cancelled", None, None
            db.commit()
            return ok(source_out(src), msg="Cancelled")
        finally:
            db.close()

    return await run_in_threadpool(work)


@router.post("/sources/{source_id}/retry")
async def retry_source(source_id: str, request: Request):
    user = _user(request)

    def work():
        db = SessionLocal()
        try:
            src = _own(db, models.Source, source_id, user.id)
            if src is None:
                return fail(NOT_FOUND, 404)
            if src.status not in ("failed", "cancelled"):
                return fail("Only failed or cancelled sources can be tried again.", 400)
            if src.kind == "pdf" and not src.upload:
                return fail("Upload the PDF again: the file isn't kept after a failed read.", 400)
            job = {"youtube": "source.youtube", "pdf": "source.pdf", "web": "source.web"}.get(src.kind)
            if not job:
                return fail("This source doesn't need reading.", 400)
            _start_generation(user, needs_key=src.kind == "youtube")
            src.status, src.error, src.progress = "queued", None, None
            db.commit()
            jobs.enqueue(job, user.id, src.id)
            _count_generation(user)
            return ok(source_out(src, jobs.queue_positions([src.id]).get(src.id)), msg="Added to the queue again")
        finally:
            db.close()

    return await run_in_threadpool(_guarded, work)


@router.delete("/sources/{source_id}")
async def delete_source(source_id: str, request: Request):
    def work():
        user_id = _user(request).id
        db = SessionLocal()
        try:
            src = _own(db, models.Source, source_id, user_id)
            if src is None:
                return fail(NOT_FOUND, 404)
            jobs.cancel(src.id, user_id)
            db.query(models.Figure).filter_by(source_id=src.id).delete(synchronize_session=False)
            _touch(db, src.notebook_id)
            db.delete(src)
            db.commit()
            return ok(msg="Source removed")
        finally:
            db.close()

    return await run_in_threadpool(work)


@router.get("/figures/{figure_id}")
async def get_figure(figure_id: str, request: Request):
    def work():
        db = SessionLocal()
        try:
            fig = _own(db, models.Figure, figure_id, _user(request).id)
            if fig is None or fig.data is None:
                return fail(NOT_FOUND, 404)
            return Response(content=bytes(fig.data), media_type=fig.mime or "image/jpeg",
                            headers={"Cache-Control": "private, max-age=604800, immutable"})
        finally:
            db.close()

    return await run_in_threadpool(work)


# ---------- study outputs ----------

class OutputBody(BaseModel):
    source_ids: Optional[List[str]] = Field(None, max_length=100)


OUTPUT_KINDS = {"notes": "Study notes", "flashcards": "Flashcards", "quiz": "Quiz", "mindmap": "Mind map"}
OUTPUT_MESSAGES = {"notes": "Writing your notes", "flashcards": "Making your flashcards",
                   "quiz": "Writing your quiz", "mindmap": "Drawing your mind map"}


def create_notes_output(user: accounts.User, notebook_id: str, source_ids: Optional[List[str]],
                        count: bool = True):
    return create_output(user, notebook_id, source_ids, "notes", count)


def create_output(user: accounts.User, notebook_id: str, source_ids: Optional[List[str]], kind: str,
                  count: bool = True):
    if kind not in OUTPUT_KINDS:
        return fail(NOT_FOUND, 404)
    db = SessionLocal()
    try:
        nb = _own(db, models.Notebook, notebook_id, user.id)
        if nb is None:
            return fail(NOT_FOUND, 404)
        query = db.query(models.Source).filter_by(notebook_id=nb.id, user_id=user.id, status="ready")
        chosen = [s for s in query.order_by(models.Source.created_at.asc()).all()
                  if (s.id in source_ids if source_ids else s.selected)]
        if not chosen:
            waiting = db.query(models.Source).filter(models.Source.notebook_id == nb.id,
                                                     models.Source.status.in_(("queued", "processing"))).count()
            return fail("Wait until your sources have been read, then try again." if waiting
                        else "Tick at least one ready source first.", 400)
        if count:
            _start_generation(user, needs_key=True)
        label = OUTPUT_KINDS[kind]
        title = f"{label}: {chosen[0].title}" if len(chosen) == 1 else f"{label}: {len(chosen)} sources"
        out = models.Output(notebook_id=nb.id, user_id=user.id, kind=kind, title=title[:300],
                            source_ids=models.dumps([s.id for s in chosen]), status="queued")
        db.add(out)
        _touch(db, nb.id)
        db.commit()
        jobs.enqueue(f"output.{kind}", user.id, out.id)
        if count:
            _count_generation(user)
        return ok(output_out(out, jobs.queue_positions([out.id]).get(out.id)), msg=OUTPUT_MESSAGES[kind])
    finally:
        db.close()


@router.post("/notebooks/{notebook_id}/outputs/{kind}")
async def make_output(notebook_id: str, kind: str, body: OutputBody, request: Request):
    user = _user(request)
    return await run_in_threadpool(_guarded, lambda: create_output(user, notebook_id, body.source_ids, kind))


def _output_detail(output_id: str, user_id: str):
    db = SessionLocal()
    try:
        out = _own(db, models.Output, output_id, user_id)
        if out is None:
            return None
        data = output_out(out, jobs.queue_positions([out.id]).get(out.id))
        data["content"] = out.content
        return data
    finally:
        db.close()


@router.get("/outputs/{output_id}")
async def get_output(output_id: str, request: Request):
    data = await run_in_threadpool(_output_detail, output_id, _user(request).id)
    return ok(data) if data else fail(NOT_FOUND, 404)


class ProgressBody(BaseModel):
    data: dict


def _progress(output_id: str, user_id: str, data: Optional[dict] = None):
    """A student's flashcard sorting or quiz results for one output (stored as they send it, size-capped)."""
    db = SessionLocal()
    try:
        if _own(db, models.Output, output_id, user_id) is None:
            return fail(NOT_FOUND, 404)
        row = db.query(models.StudyProgress).filter_by(output_id=output_id, user_id=user_id).first()
        if data is None:
            return ok(models.loads(row.data, {}) if row else {})
        text = json.dumps(data, ensure_ascii=False)
        if len(text.encode("utf-8")) > 50_000:
            return fail("That progress is too large to save.", 400)
        if row is None:
            row = models.StudyProgress(user_id=user_id, output_id=output_id)
            db.add(row)
        row.data = text
        row.updated_at = models.now()
        db.commit()
        return ok(data)
    finally:
        db.close()


@router.get("/outputs/{output_id}/progress")
async def get_progress(output_id: str, request: Request):
    return await run_in_threadpool(_progress, output_id, _user(request).id)


@router.put("/outputs/{output_id}/progress")
async def save_progress(output_id: str, body: ProgressBody, request: Request):
    return await run_in_threadpool(_progress, output_id, _user(request).id, body.data)


@router.delete("/outputs/{output_id}")
async def delete_output(output_id: str, request: Request):
    def work():
        user_id = _user(request).id
        db = SessionLocal()
        try:
            out = _own(db, models.Output, output_id, user_id)
            if out is None:
                return fail(NOT_FOUND, 404)
            jobs.cancel(out.id, user_id)
            db.query(models.StudyProgress).filter_by(output_id=out.id).delete(synchronize_session=False)
            db.delete(out)
            db.commit()
            return ok(msg="Deleted")
        finally:
            db.close()

    return await run_in_threadpool(work)
