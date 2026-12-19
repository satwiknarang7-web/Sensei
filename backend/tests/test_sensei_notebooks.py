"""Phase 2: notebooks, sources (YouTube, PDF, web, text), the queue as students see it, and study notes."""

import pytest
from fastapi.testclient import TestClient

from app.sensei import accounts, gemini, jobs, limits, models, notes, safe_fetch, settings, sources, study, youtube

H = {"X-Sensei": "1"}
PASSWORD = "a-long-test-pass"


def make_pdf(text_lines):
    """A tiny real PDF with a text layer."""
    stream = "BT /F1 12 Tf 72 720 Td " + " ".join(f"({t}) Tj 0 -16 Td" for t in text_lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


@pytest.fixture()
def app_client(db, monkeypatch):
    monkeypatch.setenv("SENSEI_ADMIN_EMAILS", "owner@example.com")
    monkeypatch.delenv("SENSEI_PROXY_SECRET", raising=False)
    monkeypatch.delenv("SENSEI_SIGNUP_CODE", raising=False)
    monkeypatch.setattr(accounts, "gemini_key_for", lambda user: "test-key")
    sources.register()
    notes.register()
    study.register()
    import main

    def new_client(email="student@example.com"):
        c = TestClient(main.app)
        assert c.post("/api/auth/signup", json={"email": email, "password": PASSWORD}, headers=H).status_code == 200
        return c
    return new_client


def new_notebook(c, title="Biology"):
    r = c.post("/api/notebooks", json={"title": title}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()["data"]["id"]


def test_notebook_crud_and_listing(app_client):
    c = app_client()
    nb = new_notebook(c)
    assert c.get("/api/notebooks").json()["data"][0]["title"] == "Biology"
    assert c.patch(f"/api/notebooks/{nb}", json={"title": "Cells"}, headers=H).json()["data"]["title"] == "Cells"
    assert c.delete(f"/api/notebooks/{nb}", headers=H).status_code == 200
    assert c.get(f"/api/notebooks/{nb}").status_code == 404


def test_students_cannot_see_each_others_notebooks(app_client):
    alice, bob = app_client("alice@example.com"), app_client("bob@example.com")
    nb = new_notebook(alice)
    src = alice.post(f"/api/notebooks/{nb}/sources/text", json={"text": "Mitochondria make energy for the cell."},
                     headers=H).json()["data"]["id"]
    assert bob.get(f"/api/notebooks/{nb}").status_code == 404
    assert bob.get(f"/api/sources/{src}").status_code == 404
    assert bob.delete(f"/api/sources/{src}", headers=H).status_code == 404
    assert bob.post(f"/api/notebooks/{nb}/sources/text", json={"text": "x" * 50}, headers=H).status_code == 404
    assert bob.get("/api/notebooks").json()["data"] == []


def test_text_source_is_ready_at_once_and_can_be_unticked(app_client):
    c = app_client()
    nb = new_notebook(c)
    r = c.post(f"/api/notebooks/{nb}/sources/text", json={"title": "Lecture", "text": "Photosynthesis turns light into sugar."},
               headers=H).json()["data"]
    assert r["status"] == "ready" and r["selected"] is True
    assert c.patch(f"/api/sources/{r['id']}", json={"selected": False}, headers=H).json()["data"]["selected"] is False
    assert c.get(f"/api/sources/{r['id']}").json()["data"]["content"]["text"].startswith("Photosynthesis")


def test_strict_youtube_links(app_client):
    assert youtube.parse_video_id("https://youtu.be/dQw4w9WgXcQ?t=3") == "dQw4w9WgXcQ"
    assert youtube.parse_video_id("youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert youtube.parse_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=x") == "dQw4w9WgXcQ"
    for bad in ["https://evil.com/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/playlist?list=PL1",
                "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ", "javascript:alert(1)"]:
        with pytest.raises(youtube.NotYouTube):
            youtube.parse_video_id(bad)
    c = app_client()
    nb = new_notebook(c)
    r = c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": "https://evil.com/x"}, headers=H)
    assert r.status_code == 400 and "YouTube" in r.json()["msg"]


def test_third_video_waits_in_line(app_client, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    ids = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"]
    added = [c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": f"https://youtu.be/{v}"}, headers=H).json()["data"]
             for v in ids]
    assert [a["queue_position"] for a in added] == [1, 2, 3]
    jobs._claim("video")
    jobs._claim("video")  # both slots busy
    listing = {s["video_id"]: s for s in c.get(f"/api/notebooks/{nb}").json()["data"]["sources"]}
    assert listing["ccccccccccc"]["status"] == "queued" and listing["ccccccccccc"]["queue_position"] == 1
    r = c.post(f"/api/sources/{listing['ccccccccccc']['id']}/cancel", headers=H)
    assert r.json()["data"]["status"] == "cancelled"
    dup = c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": "https://youtu.be/aaaaaaaaaaa"}, headers=H)
    assert dup.status_code == 400


def test_youtube_source_is_read_then_notes_are_written(app_client, monkeypatch):
    monkeypatch.setattr(settings, "watch_enabled", lambda: False)
    monkeypatch.setattr(youtube, "video_info", lambda vid: youtube.VideoInfo(vid, "Cell biology", 600, "Prof", "c"))
    monkeypatch.setattr(youtube, "fetch_captions", lambda vid: {"language": "en", "from": "captions", "segments": [
        {"start": 0, "end": 30, "text": "Cells are the unit of life."},
        {"start": 250, "end": 280, "text": "Mitochondria make ATP."}]})
    captured = {}

    def fake_notes(parts, **kw):
        captured["prompt"] = parts[0]
        return "# Cells\n\n## 1. Mitochondria *Content-[1@04:16]\n\nThey make ATP."
    monkeypatch.setattr(gemini, "generate_text", fake_notes)

    c = app_client()
    nb = new_notebook(c)
    src = c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"}, headers=H).json()["data"]
    assert jobs.run_one("video")
    detail = c.get(f"/api/sources/{src['id']}").json()["data"]
    assert detail["status"] == "ready" and detail["title"] == "Cell biology"
    assert detail["content"]["segments"][1]["text"] == "Mitochondria make ATP."

    outputs = c.get(f"/api/notebooks/{nb}").json()["data"]["outputs"]
    assert len(outputs) == 1 and outputs[0]["status"] == "queued"  # notes started automatically
    assert jobs.run_one("light")
    out = c.get(f"/api/outputs/{outputs[0]['id']}").json()["data"]
    assert out["status"] == "ready" and out["title"] == "Cells"
    assert "[▶ Watch from 04:16](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=256s)" in out["content"]
    assert "## 1. Mitochondria\n" in out["content"]
    assert "[04:10] Mitochondria make ATP." in captured["prompt"]


def test_pdf_upload_is_checked_and_read(app_client):
    c = app_client()
    nb = new_notebook(c)
    fake = c.post(f"/api/notebooks/{nb}/sources/pdf", files={"file": ("x.pdf", b"MZ not a pdf", "application/pdf")}, headers=H)
    assert fake.status_code == 400 and "isn't a PDF" in fake.json()["msg"]
    lines = ["Newton's first law says an object keeps moving unless a force acts on it."] * 3
    r = c.post(f"/api/notebooks/{nb}/sources/pdf", files={"file": ("Physics notes.pdf", make_pdf(lines), "application/pdf")},
               headers=H).json()["data"]
    assert r["title"] == "Physics notes" and r["status"] == "queued" and r["pages"] == 1
    assert jobs.run_one("light")
    detail = c.get(f"/api/sources/{r['id']}").json()["data"]
    assert detail["status"] == "ready", detail["error"]
    assert "Newton" in detail["content"]["pages"][0]["text"]
    s = sources.SessionLocal()
    assert s.get(models.Source, r["id"]).upload is None  # the file isn't kept after reading


def test_pdf_size_limit(app_client):
    c = app_client()
    nb = new_notebook(c)
    big = b"%PDF-1.4\n" + b"0" * (4 * 1024 * 1024 + 10)
    assert c.post(f"/api/notebooks/{nb}/sources/pdf", files={"file": ("big.pdf", big, "application/pdf")},
                  headers=H).status_code == 413


def test_web_page_is_read(app_client, monkeypatch):
    html = ("<html><head><title>Plate tectonics</title><script>alert(1)</script></head><body><nav>Menu</nav>"
            "<article><h1>Plate tectonics</h1>" + "<p>The crust is split into plates that move slowly.</p>" * 10 +
            "</article><footer>Copyright</footer></body></html>").encode()
    monkeypatch.setattr(safe_fetch, "check_url", lambda u: u)
    monkeypatch.setattr(safe_fetch, "fetch", lambda url, **kw: safe_fetch.Fetched(url, "text/html", html))
    c = app_client()
    nb = new_notebook(c)
    r = c.post(f"/api/notebooks/{nb}/sources/web", json={"url": "example.org/plates"}, headers=H).json()["data"]
    assert jobs.run_one("light")
    detail = c.get(f"/api/sources/{r['id']}").json()["data"]
    assert detail["title"] == "Plate tectonics"
    text = detail["content"]["text"]
    assert "plates that move" in text and "alert" not in text and "Menu" not in text and "Copyright" not in text


def test_daily_limit_and_missing_key(app_client, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    limits.save({"daily_generations": 1})
    assert c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": "https://youtu.be/aaaaaaaaaaa"}, headers=H).status_code == 200
    r = c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": "https://youtu.be/bbbbbbbbbbb"}, headers=H)
    assert r.status_code == 429 and "limit" in r.json()["msg"]
    limits.save({"daily_generations": 10})
    monkeypatch.setattr(accounts, "gemini_key_for", lambda user: None)
    r = c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": "https://youtu.be/ccccccccccc"}, headers=H)
    assert r.status_code == 400 and r.json()["data"] == {"need_key": True}


def test_figures_are_private(app_client, db):
    alice, bob = app_client("alice@example.com"), app_client("bob@example.com")
    nb = new_notebook(alice)
    src = alice.post(f"/api/notebooks/{nb}/sources/text", json={"text": "some text for the figure test"}, headers=H).json()["data"]
    s = db()
    owner = s.get(models.Source, src["id"]).user_id
    fig = models.Figure(source_id=src["id"], user_id=owner, figure_key="f_001", t=5, data=b"\xff\xd8jpeg")
    s.add(fig)
    s.commit()
    assert alice.get(f"/api/figures/{fig.id}").content == b"\xff\xd8jpeg"
    assert bob.get(f"/api/figures/{fig.id}").status_code == 404


def test_deleting_a_notebook_removes_everything(app_client, db):
    c = app_client()
    nb = new_notebook(c)
    c.post(f"/api/notebooks/{nb}/sources/text", json={"text": "Some text about volcanoes and lava."}, headers=H)
    c.post(f"/api/notebooks/{nb}/sources/youtube", json={"url": "https://youtu.be/aaaaaaaaaaa"}, headers=H)
    c.delete(f"/api/notebooks/{nb}", headers=H)
    s = db()
    assert s.query(models.Source).count() == 0
    assert s.query(models.Job).filter_by(status="queued").count() == 0


def test_notes_need_a_ready_ticked_source(app_client):
    c = app_client()
    nb = new_notebook(c)
    r = c.post(f"/api/notebooks/{nb}/outputs/notes", json={}, headers=H)
    assert r.status_code == 400 and "Tick" in r.json()["msg"]


def test_generate_text_accepts_plain_strings():
    """Callers pass strings; the request sent to Gemini must hold real Part objects."""
    from google.genai import types

    from app.sensei import gemini

    parts = gemini._as_parts(["hello", types.Part.from_bytes(data=b"%PDF-1.4", mime_type="application/pdf")])
    assert all(isinstance(p, types.Part) for p in parts)
    types.Content(role="user", parts=parts)  # would raise if a plain string slipped through
    assert parts[0].text == "hello"
