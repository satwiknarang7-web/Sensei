"""Phase 3: chat grounded in the ticked sources, citation chips, suggested questions and my notes."""

from app.sensei import accounts, chat, gemini, limits, models, security
from tests.test_sensei_notebooks import H, app_client, new_notebook  # noqa: F401  (fixture)


def add_video(db, c, nb, video_id="abcdefghijk"):
    """A read YouTube source, written straight into the database (reading is tested elsewhere)."""
    s = db()
    user_id = s.get(models.Notebook, nb).user_id
    src = models.Source(notebook_id=nb, user_id=user_id, kind="youtube", title="Cell energy lecture",
                        url=f"https://www.youtube.com/watch?v={video_id}", status="ready", selected=True,
                        meta=models.dumps({"video_id": video_id}),
                        content=models.dumps({"segments": [
                            {"start": 0, "end": 30, "text": "Welcome to the lecture."},
                            {"start": 845, "end": 870, "text": "ATP is made in the mitochondria."}]}))
    s.add(src)
    s.commit()
    return src.id


def test_citations_become_chips_pointing_at_the_moment_or_page():
    video = models.Source(id="s1", kind="youtube", title="Lecture", meta=models.dumps({"video_id": "abcdefghijk"}))
    pdf = models.Source(id="s2", kind="pdf", title="Slides")
    text, cites = chat.link_citations(
        "ATP is made in mitochondria [1 14:05]. See the diagram [2 p.3; 1 02:10]. Ignore [3] and [a link](x).",
        [video, pdf])
    assert "[1 · 14:05](#cite-0)" in text and "[2 · p.3](#cite-1) [1 · 02:10](#cite-2)" in text
    assert "[3]" in text and "[a link](x)" in text  # unknown source and real links stay as they were
    assert cites[0] == {"n": 1, "source_id": "s1", "title": "Lecture", "kind": "youtube", "t": 845,
                        "video_id": "abcdefghijk"}
    assert cites[1]["page"] == 3 and cites[2]["t"] == 130
    assert chat._strip_chips(text).startswith("ATP is made in mitochondria [1 14:05].")


def test_chat_answers_from_ticked_sources_with_citations(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    add_video(db, c, nb)
    seen = {}

    def fake_generate(parts, **kw):
        seen["prompt"], seen["system"] = parts[0], kw.get("system")
        return "ATP comes from the mitochondria [1 14:05]."
    monkeypatch.setattr(gemini, "generate_text", fake_generate)

    r = c.post(f"/api/notebooks/{nb}/chat", json={"message": "Where is ATP made?"}, headers=H)
    assert r.status_code == 200, r.text
    answer = r.json()["data"]["answer"]
    assert answer["content"] == "ATP comes from the mitochondria [1 · 14:05](#cite-0)."
    assert answer["citations"][0]["t"] == 845
    assert "=== Source 1: Cell energy lecture (video) ===" in seen["prompt"]
    assert "[14:05] ATP is made in the mitochondria." in seen["prompt"]
    assert "Student: Where is ATP made?" in seen["prompt"] and "Cite every fact" in seen["system"]

    # The next question carries the conversation so far, with chips back in plain form.
    c.post(f"/api/notebooks/{nb}/chat", json={"message": "And why?"}, headers=H)
    assert "Sensei: ATP comes from the mitochondria [1 14:05]." in seen["prompt"]

    history = c.get(f"/api/notebooks/{nb}/chat").json()["data"]
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert c.delete(f"/api/notebooks/{nb}/chat", headers=H).status_code == 200
    assert c.get(f"/api/notebooks/{nb}/chat").json()["data"] == []


def test_chat_needs_a_ticked_source_a_key_and_respects_the_daily_limit(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    r = c.post(f"/api/notebooks/{nb}/chat", json={"message": "Hi"}, headers=H)
    assert r.status_code == 400 and "Tick" in r.json()["msg"]

    add_video(db, c, nb)
    monkeypatch.setattr(gemini, "generate_text", lambda parts, **kw: "Answer [1].")
    limits.save({"daily_chat_messages": 1})
    assert c.post(f"/api/notebooks/{nb}/chat", json={"message": "One"}, headers=H).status_code == 200
    r = c.post(f"/api/notebooks/{nb}/chat", json={"message": "Two"}, headers=H)
    assert r.status_code == 429 and "limit" in r.json()["msg"]

    limits.save({"daily_chat_messages": 100})
    monkeypatch.setattr(accounts, "gemini_key_for", lambda user: None)
    r = c.post(f"/api/notebooks/{nb}/chat", json={"message": "Three"}, headers=H)
    assert r.status_code == 400 and r.json()["data"] == {"need_key": True}


def test_a_failed_answer_is_explained_and_not_saved(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    add_video(db, c, nb)

    def refuse(parts, **kw):
        raise RuntimeError("400 API key not valid. Please pass a valid API key.")
    monkeypatch.setattr(gemini, "generate_text", refuse)
    r = c.post(f"/api/notebooks/{nb}/chat", json={"message": "Hello?"}, headers=H)
    assert r.status_code == 400 and "key was refused" in r.json()["msg"]
    assert c.get(f"/api/notebooks/{nb}/chat").json()["data"] == []
    assert limits.used_today(db().query(models.Notebook).one().user_id, "chat") == 0


def test_chat_is_private(app_client, db, monkeypatch):
    alice, bob = app_client("alice@example.com"), app_client("bob@example.com")
    nb = new_notebook(alice)
    add_video(db, alice, nb)
    monkeypatch.setattr(gemini, "generate_text", lambda parts, **kw: "Answer.")
    alice.post(f"/api/notebooks/{nb}/chat", json={"message": "Secret question"}, headers=H)
    assert bob.get(f"/api/notebooks/{nb}/chat").status_code == 404
    assert bob.post(f"/api/notebooks/{nb}/chat", json={"message": "x"}, headers=H).status_code == 404
    assert bob.delete(f"/api/notebooks/{nb}/chat", headers=H).status_code == 404


def test_suggested_questions_are_cached_per_set_of_sources(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    add_video(db, c, nb)
    calls = []

    def fake(parts, **kw):
        calls.append(1)
        return "1. What is ATP?\n- Where are mitochondria?\nWhy do cells need energy?\nok"
    monkeypatch.setattr(gemini, "generate_text", fake)
    chat._suggestions.clear()
    first = c.get(f"/api/notebooks/{nb}/chat/suggestions").json()["data"]
    assert first == ["What is ATP?", "Where are mitochondria?", "Why do cells need energy?"]
    assert c.get(f"/api/notebooks/{nb}/chat/suggestions").json()["data"] == first and len(calls) == 1


def test_chat_has_its_own_rate_limit(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    add_video(db, c, nb)
    monkeypatch.setattr(gemini, "generate_text", lambda parts, **kw: "Answer.")
    codes = [c.post(f"/api/notebooks/{nb}/chat", json={"message": f"q{i}"}, headers=H).status_code
             for i in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
    assert any(rule[1].startswith("re:") for rule in security.RULES)


def test_my_notes_crud_and_privacy(app_client):
    alice, bob = app_client("alice@example.com"), app_client("bob@example.com")
    nb = new_notebook(alice)
    note = alice.post(f"/api/notebooks/{nb}/notes", json={"title": "", "body": "ATP [1 · 14:05](#cite-0)"},
                      headers=H).json()["data"]
    assert note["title"] == "Untitled note"
    assert alice.patch(f"/api/notes/{note['id']}", json={"title": "Energy"}, headers=H).json()["data"]["title"] == "Energy"
    assert alice.get(f"/api/notebooks/{nb}/notes").json()["data"][0]["body"].startswith("ATP")
    assert bob.patch(f"/api/notes/{note['id']}", json={"body": "hacked"}, headers=H).status_code == 404
    assert bob.delete(f"/api/notes/{note['id']}", headers=H).status_code == 404
    assert bob.get(f"/api/notebooks/{nb}/notes").status_code == 404
    assert alice.delete(f"/api/notes/{note['id']}", headers=H).status_code == 200
    assert alice.get(f"/api/notebooks/{nb}/notes").json()["data"] == []


def test_times_are_always_marked_as_utc():
    from datetime import datetime

    from app.sensei.notebooks import _iso

    assert _iso(datetime(2026, 1, 2, 3, 4, 5)) == "2026-01-02T03:04:05+00:00"
    assert _iso(None) is None
