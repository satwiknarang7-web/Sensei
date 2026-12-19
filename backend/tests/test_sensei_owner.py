"""Phase 5: the owner dashboard, pausing and deleting accounts, download-my-data and delete-my-account."""

import json

from app.sensei import accounts, models
from tests.test_sensei_chat import add_video
from tests.test_sensei_notebooks import H, PASSWORD, app_client, new_notebook  # noqa: F401  (fixture)


def student_with_stuff(app_client, db, email="student@example.com"):
    c = app_client(email)
    nb = new_notebook(c)
    add_video(db, c, nb)
    c.post(f"/api/notebooks/{nb}/notes", json={"title": "Week 1", "body": "Neurons hold numbers"}, headers=H)
    return c, nb


def test_only_the_owner_sees_the_dashboard(app_client, db):
    student, _ = student_with_stuff(app_client, db)
    assert student.get("/api/owner/overview").status_code == 403
    assert student.get("/api/owner/users").status_code == 403

    owner = app_client("owner@example.com")
    data = owner.get("/api/owner/overview").json()["data"]
    assert data["people"]["accounts"] == 2 and data["people"]["active_today"] >= 1
    assert data["content"]["notebooks"] == 1 and data["content"]["sources"] == 1 and data["content"]["my_notes"] == 1
    assert data["setup"]["signup_mode"] == "open" and data["setup"]["proxy_secret_set"] is False

    users = owner.get("/api/owner/users?q=STUDENT").json()["data"]
    assert users["total"] == 1
    row = users["users"][0]
    assert row["email"] == "student@example.com" and row["notebooks"] == 1 and not row["paused"]
    assert "password_hash" not in json.dumps(users) and "gemini_key" not in json.dumps(row).replace("has_gemini_key", "")


def test_owner_can_pause_and_unpause_a_student(app_client, db):
    student, _ = student_with_stuff(app_client, db)
    owner = app_client("owner@example.com")
    sid = owner.get("/api/owner/users?q=student").json()["data"]["users"][0]["id"]

    assert owner.post(f"/api/owner/users/{sid}/pause", json={"paused": True}, headers=H).status_code == 200
    assert student.get("/api/notebooks").status_code == 401  # signed out everywhere
    r = student.post("/api/auth/login", json={"email": "student@example.com", "password": PASSWORD}, headers=H)
    assert r.status_code == 400 and "paused" in r.json()["msg"]
    assert owner.get("/api/owner/overview").json()["data"]["people"]["paused"] == 1

    owner.post(f"/api/owner/users/{sid}/pause", json={"paused": False}, headers=H)
    r = student.post("/api/auth/login", json={"email": "student@example.com", "password": PASSWORD}, headers=H)
    assert r.status_code == 200


def test_owner_accounts_are_protected(app_client, db):
    owner = app_client("owner@example.com")
    me = owner.get("/api/auth/me").json()["data"]["id"]
    assert owner.post(f"/api/owner/users/{me}/pause", json={"paused": True}, headers=H).status_code == 400
    assert owner.delete(f"/api/owner/users/{me}", headers=H).status_code == 400
    assert owner.delete("/api/owner/users/nobody", headers=H).status_code == 404


def test_owner_can_delete_a_student_and_everything_they_own(app_client, db):
    student_with_stuff(app_client, db)
    other, _ = student_with_stuff(app_client, db, "student2@example.com")
    owner = app_client("owner@example.com")
    sid = owner.get("/api/owner/users?q=student@").json()["data"]["users"][0]["id"]
    assert owner.delete(f"/api/owner/users/{sid}", headers=H).status_code == 200
    s = db()
    assert s.query(accounts.SenseiUser).filter_by(id=sid).count() == 0
    for table in (models.Notebook, models.Source, models.UserNote, models.UsageEvent):
        assert s.query(table).filter_by(user_id=sid).count() == 0
    assert other.get("/api/notebooks").json()["data"][0]["title"] == "Biology"  # others untouched


def test_download_my_data_has_everything_but_secrets(app_client, db):
    c, nb = student_with_stuff(app_client, db)
    c.put("/api/account/gemini_key", json={"api_key": "x"}, headers=H)  # (validation may refuse; not needed)
    r = c.get("/api/account/export")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    data = r.json()
    assert data["account"]["email"] == "student@example.com"
    book = data["notebooks"][0]
    assert book["title"] == "Biology" and book["sources"][0]["title"] == "Cell energy lecture"
    assert book["sources"][0]["content"]["segments"][1]["text"] == "ATP is made in the mitochondria."
    assert book["my_notes"][0] == {"title": "Week 1", "body": "Neurons hold numbers", "updated_at": book["my_notes"][0]["updated_at"]}
    text = r.text
    assert "password" not in text.replace("Your password", "") and "gemini_key_enc" not in text

    other = app_client("student2@example.com")
    assert other.get("/api/account/export").json()["notebooks"] == []


def test_delete_my_account_needs_my_password(app_client, db):
    c, _ = student_with_stuff(app_client, db)
    r = c.post("/api/account/delete", json={"password": "wrong password"}, headers=H)
    assert r.status_code == 400
    r = c.post("/api/account/delete", json={"password": PASSWORD}, headers=H)
    assert r.status_code == 200
    assert c.get("/api/notebooks").status_code == 401
    assert db().query(models.Notebook).count() == 0
    r = c.post("/api/auth/login", json={"email": "student@example.com", "password": PASSWORD}, headers=H)
    assert r.status_code == 400

    owner = app_client("owner@example.com")
    assert owner.post("/api/account/delete", json={"password": PASSWORD}, headers=H).status_code == 400
