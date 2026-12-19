"""Phase 4: flashcards, quizzes and mind maps, with citations and saved progress."""

import json

from app.sensei import gemini, jobs, models, study
from tests.test_sensei_chat import add_video
from tests.test_sensei_notebooks import H, app_client, new_notebook  # noqa: F401  (fixture)


def fake_json(results):
    def generate_json(parts, schema, **kw):
        results.setdefault("prompts", []).append(parts[0])
        return results[schema.__name__]
    return generate_json


RESULTS = {
    "FlashcardSet": study.FlashcardSet(title="Cell energy", cards=[
        study.Card(front="Where is ATP made?", back="In the mitochondria.", cite="1 14:05"),
        study.Card(front="  ", back="blank fronts are dropped"),
        study.Card(front="What is ATP?", back="The cell's energy currency.", cite="7"),  # unknown source
    ]),
    "QuizSet": study.QuizSet(title="Cell energy", questions=[
        study.Question(question="Where is ATP made?", choices=["Nucleus", "Mitochondria", "Ribosome", "Wall"],
                       answer=1, explanation="The mitochondria make ATP.", cite="1 00:10"),
        study.Question(question="Broken", choices=["a", "b"], answer=5, explanation="answer out of range"),
    ]),
    "MindMap": study.MindMap(title="Cell energy", topics=[
        study.Topic(label="ATP", cite="1", subtopics=[
            study.Subtopic(label="Where", points=["Mitochondria", " "], cite="1 14:05")]),
    ]),
}


def run(c, nb, kind):
    r = c.post(f"/api/notebooks/{nb}/outputs/{kind}", json={}, headers=H)
    assert r.status_code == 200, r.text
    out = r.json()["data"]
    assert out["kind"] == kind and out["status"] == "queued"
    assert jobs.run_one("light")
    return c.get(f"/api/outputs/{out['id']}").json()["data"]


def test_flashcards_quiz_and_mind_map_are_made_with_citations(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    add_video(db, c, nb)
    seen = dict(RESULTS)
    monkeypatch.setattr(gemini, "generate_json", fake_json(seen))

    cards = run(c, nb, "flashcards")
    assert cards["status"] == "ready" and cards["title"] == "Flashcards: Cell energy"
    deck = json.loads(cards["content"])["cards"]
    assert [d["front"] for d in deck] == ["Where is ATP made?", "What is ATP?"]
    assert deck[0]["cite"]["t"] == 845 and deck[0]["cite"]["video_id"] == "abcdefghijk"
    assert deck[1]["cite"] is None
    assert "=== Source 1: Cell energy lecture (video) ===" in seen["prompts"][0]

    quiz = json.loads(run(c, nb, "quiz")["content"])["questions"]
    assert len(quiz) == 1 and quiz[0]["answer"] == 1 and quiz[0]["cite"]["t"] == 10

    # A second quiz is told what the first one already asked.
    run(c, nb, "quiz")
    assert "already seen" in seen["prompts"][-1] and "Where is ATP made?" in seen["prompts"][-1]

    mind = json.loads(run(c, nb, "mindmap")["content"])
    assert mind["title"] == "Cell energy"
    assert mind["topics"][0]["subtopics"][0] == {"label": "Where", "points": ["Mitochondria"],
                                                 "cite": mind["topics"][0]["subtopics"][0]["cite"]}
    assert mind["topics"][0]["subtopics"][0]["cite"]["t"] == 845

    assert c.post(f"/api/notebooks/{nb}/outputs/poems", json={}, headers=H).status_code == 404


def test_a_failed_study_tool_is_explained(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    add_video(db, c, nb)

    def boom(parts, schema, **kw):
        raise RuntimeError("400 API key not valid")
    monkeypatch.setattr(gemini, "generate_json", boom)
    out = c.post(f"/api/notebooks/{nb}/outputs/quiz", json={}, headers=H).json()["data"]
    jobs.run_one("light")
    detail = c.get(f"/api/outputs/{out['id']}").json()["data"]
    assert detail["status"] == "failed" and "key" in detail["error"].lower()

    seen = {"QuizSet": study.QuizSet(title="x", questions=[])}
    monkeypatch.setattr(gemini, "generate_json", fake_json(seen))
    out = c.post(f"/api/notebooks/{nb}/outputs/quiz", json={}, headers=H).json()["data"]
    jobs.run_one("light")
    detail = c.get(f"/api/outputs/{out['id']}").json()["data"]
    assert detail["status"] == "failed" and "enough" in detail["error"]


def test_study_tools_need_a_ready_ticked_source(app_client):
    c = app_client()
    nb = new_notebook(c)
    r = c.post(f"/api/notebooks/{nb}/outputs/flashcards", json={}, headers=H)
    assert r.status_code == 400 and "Tick" in r.json()["msg"]


def test_progress_is_saved_per_student_and_private(app_client, db, monkeypatch):
    c = app_client()
    nb = new_notebook(c)
    add_video(db, c, nb)
    monkeypatch.setattr(gemini, "generate_json", fake_json(dict(RESULTS)))
    out = run(c, nb, "flashcards")
    url = f"/api/outputs/{out['id']}/progress"
    assert c.get(url).json()["data"] == {}
    assert c.put(url, json={"data": {"known": [0], "again": [1]}}, headers=H).status_code == 200
    assert c.get(url).json()["data"] == {"known": [0], "again": [1]}
    assert c.put(url, json={"data": {"x": "y" * 60_000}}, headers=H).status_code == 400

    other = app_client("student2@example.com")
    assert other.get(url).status_code == 404
    assert other.put(url, json={"data": {}}, headers=H).status_code == 404

    # Deleting the deck deletes its progress too.
    c.delete(f"/api/outputs/{out['id']}", headers=H)
    assert db().query(models.StudyProgress).count() == 0
