"""Phase 1 foundations: the video queue, limits, the request guard, the safe fetcher and the v1 migration."""

import json
import socket
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.sensei import accounts, jobs, limits, migrate, models, safe_fetch, security

H = {"X-Sensei": "1"}


@pytest.fixture()
def owner_env(monkeypatch):
    monkeypatch.setenv("SENSEI_ADMIN_EMAILS", "owner@example.com")
    monkeypatch.delenv("SENSEI_SIGNUP_CODE", raising=False)
    monkeypatch.delenv("SENSEI_PROXY_SECRET", raising=False)


@pytest.fixture()
def client(db, owner_env):
    import main

    return TestClient(main.app)  # no `with`: skips startup (ffmpeg, Neon restore, workers)


def student(email="student@example.com"):
    return accounts.sign_up(email, "a-long-test-pass", "Student")[0]


# ---------- queue ----------

def _register(log, kind="t.video", lane="video"):
    jobs.register(kind, lane, lambda job_id, target, user: log.append(target))


def test_queue_positions_and_two_video_slots(db, owner_env):
    log = []
    _register(log)
    ids = [jobs.enqueue("t.video", "u1", f"s{i}") for i in range(4)]
    assert [jobs.position(i) for i in ids] == [1, 2, 3, 4]

    first, second = jobs._claim("video"), jobs._claim("video")
    assert {first.target_id, second.target_id} == {"s0", "s1"}
    assert jobs._claim("video") is None  # both slots busy: the third waits instead of failing
    assert jobs.position(ids[2]) == 1 and jobs.position(ids[3]) == 2
    assert jobs.queue_positions(["s2", "s3", "s0"]) == {"s2": 1, "s3": 2}

    jobs._finish(first.id, "done")
    assert jobs.run_one("video") and log == ["s2"]


def test_cancel_and_restart_recovery(db, owner_env):
    log = []
    _register(log)
    a = jobs.enqueue("t.video", "u1", "a")
    b = jobs.enqueue("t.video", "u1", "b")
    assert jobs.cancel("b", "someone-else") is False  # only the owner can cancel
    assert jobs.cancel("b", "u1") is True
    assert jobs.position(b) is None

    jobs._claim("video")  # "a" is running when the server stops
    jobs.recover()
    assert jobs.position(a) == 1
    with pytest.raises(jobs.JobCancelled):
        jobs.check_cancelled(b)


def test_failed_handler_is_recorded(db, owner_env):
    def boom(*_):
        raise RuntimeError("Gemini said no")
    jobs.register("t.boom", "light", boom)
    job_id = jobs.enqueue("t.boom", "u1", "x")
    jobs.run_one("light")
    s = db()
    job = s.get(models.Job, job_id)
    assert job.status == "failed" and "Gemini said no" in job.error


def test_video_slots_follow_owner_setting(db, owner_env):
    _register([])
    for i in range(3):
        jobs.enqueue("t.video", "u1", f"v{i}")
    limits.save({"concurrent_videos": 1})
    assert jobs._claim("video") is not None
    assert jobs._claim("video") is None


# ---------- limits ----------

def test_limits_defaults_save_and_clamp(db, owner_env):
    assert limits.get("daily_generations") == 10
    limits.save({"daily_generations": 99999, "signup_mode": "invite"})
    assert limits.get("daily_generations") == 1000  # clamped to the allowed maximum
    assert limits.signup_mode() == "invite"
    with pytest.raises(ValueError):
        limits.save({"rm_rf": 1})


def test_daily_limit_blocks_students_not_owner(db, owner_env):
    limits.save({"daily_generations": 2})
    kid = student()
    owner = accounts.sign_up("owner@example.com", "a-long-test-pass")[0]
    for _ in range(2):
        limits.check_generation(kid)
        limits.record(kid.id, "generation")
    with pytest.raises(limits.LimitReached):
        limits.check_generation(kid)
    for _ in range(5):
        limits.record(owner.id, "generation")
    limits.check_generation(owner)  # owners are exempt


def test_notebook_source_and_size_limits(db, owner_env):
    kid = student()
    limits.save({"max_notebooks": 1, "max_sources_per_notebook": 1})
    s = db()
    nb = models.Notebook(user_id=kid.id, title="Biology")
    s.add(nb)
    s.commit()
    with pytest.raises(limits.LimitReached):
        limits.check_new_notebook(kid)
    s.add(models.Source(notebook_id=nb.id, user_id=kid.id, kind="text", title="t", status="ready"))
    s.commit()
    with pytest.raises(limits.LimitReached):
        limits.check_new_source(kid, nb.id)
    with pytest.raises(limits.LimitReached):
        limits.check_video_length(kid, 3 * 3600)
    with pytest.raises(limits.LimitReached):
        limits.check_pdf(kid, 10 * 1024 * 1024, 5)


def test_signup_modes_and_account_cap(db, owner_env):
    limits.save({"signup_mode": "closed"})
    with pytest.raises(accounts.AccountError):
        student()
    accounts.sign_up("owner@example.com", "a-long-test-pass")  # the owner can still join
    limits.save({"signup_mode": "open", "max_accounts": 2})
    student("one@example.com")
    with pytest.raises(accounts.AccountError, match="full"):
        student("two@example.com")


# ---------- request guard ----------

def test_cookie_session_flow(client):
    r = client.post("/api/auth/signup", json={"email": "student@example.com", "password": "a-long-test-pass"}, headers=H)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "sensei_session=" in cookie and "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert "token" not in r.json()["data"]  # the session never reaches page scripts
    assert client.get("/api/auth/me").json()["data"]["email"] == "student@example.com"
    assert client.post("/api/auth/logout", headers=H).status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_changes_need_the_safety_header(client):
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "whatever-pass"})
    assert r.status_code == 403
    assert client.get("/api/sensei/status").status_code == 200  # reads don't need it


def test_owner_routes_are_owner_only(client):
    client.post("/api/auth/signup", json={"email": "student@example.com", "password": "a-long-test-pass"}, headers=H)
    assert client.get("/api/owner/limits").status_code == 403
    client.post("/api/auth/logout", headers=H)
    client.post("/api/auth/signup", json={"email": "owner@example.com", "password": "a-long-test-pass"}, headers=H)
    r = client.put("/api/owner/limits", json={"values": {"daily_chat_messages": 50}}, headers=H)
    assert r.status_code == 200 and limits.get("daily_chat_messages") == 50


def test_proxy_secret_required_when_set(client, monkeypatch):
    monkeypatch.setenv("SENSEI_PROXY_SECRET", "s3cret-value")
    assert client.get("/api/sensei/status").status_code == 403
    r = client.get("/api/sensei/status", headers={"x-sensei-proxy": "s3cret-value"})
    assert r.status_code == 200


def test_client_ip_only_trusted_from_proxy(client, monkeypatch):
    from starlette.requests import Request

    def req(headers):
        return Request({"type": "http", "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
                        "client": ("10.0.0.9", 1), "method": "GET", "path": "/", "query_string": b""})
    assert security.client_ip(req({"x-sensei-client-ip": "1.2.3.4"})) == "10.0.0.9"
    monkeypatch.setenv("SENSEI_PROXY_SECRET", "s3cret-value")
    assert security.client_ip(req({"x-sensei-proxy": "s3cret-value", "x-sensei-client-ip": "1.2.3.4"})) == "1.2.3.4"


def test_login_is_rate_limited(client):
    body = {"email": "nobody@example.com", "password": "wrong-password"}
    codes = [client.post("/api/auth/login", json=body, headers=H).status_code for _ in range(12)]
    assert 429 in codes
    assert client.post("/api/auth/login", json=body, headers=H).headers.get("retry-after")


def test_security_headers_and_no_docs(client):
    r = client.get("/api/sensei/status")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "no-store" in r.headers["cache-control"]
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_oversized_fields_are_refused(client):
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "x" * 5000}, headers=H)
    assert r.status_code == 422


# ---------- safe fetch ----------

@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.com/x", "http://127.0.0.1/", "http://localhost/",
    "http://169.254.169.254/latest/meta-data/", "http://10.0.0.5/", "http://[::1]/",
    "http://user:pw@example.com/", "http://example.com:8080/",
])
def test_unsafe_urls_refused(url):
    with pytest.raises(safe_fetch.FetchError):
        safe_fetch.check_url(url)


def test_dns_pointing_inside_is_refused(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.1.10", 80))])
    with pytest.raises(safe_fetch.FetchError):
        safe_fetch.check_url("http://innocent.example.com/")


def test_public_address_allowed(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.215.14", 443))])
    assert safe_fetch.check_url("https://example.com/page")


def test_ipv4_mapped_ipv6_is_checked():
    assert safe_fetch._bad_ip("::ffff:127.0.0.1")
    assert not safe_fetch._bad_ip("8.8.8.8")


# ---------- migration ----------

def test_v1_notes_become_notebooks(db, owner_env, tmp_path, monkeypatch):
    kid = student()
    monkeypatch.setenv("NOTE_OUTPUT_DIR", str(tmp_path))
    (tmp_path / "task1.json").write_text(json.dumps({
        "markdown": "# Photosynthesis\n\n## Light *Content-[01:05]\n\nLight becomes sugar.",
        "audio_meta": {"title": "Photosynthesis", "video_id": "abcdefghijk", "platform": "youtube", "duration": 600},
        "transcript": {"language": "en", "segments": [{"start": 0, "end": 5, "text": "Hello"}]},
    }), encoding="utf-8")
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    accounts.record_task("task1", kid.id)
    accounts.record_task("broken", kid.id)

    assert migrate.run_once() == 1
    assert migrate.run_once() == 0  # only once
    s = db()
    nb = s.query(models.Notebook).filter_by(user_id=kid.id).one()
    src = s.query(models.Source).filter_by(notebook_id=nb.id).one()
    out = s.query(models.Output).filter_by(notebook_id=nb.id).one()
    assert nb.title == "Photosynthesis"
    assert src.url == "https://www.youtube.com/watch?v=abcdefghijk" and src.status == "ready"
    assert models.loads(src.content)["segments"][0]["text"] == "Hello"
    assert out.kind == "notes" and "Light becomes sugar" in out.content
    assert "[▶ Watch from 01:05](https://www.youtube.com/watch?v=abcdefghijk&t=65s)" in out.content


def test_workers_pick_up_new_work_without_polling(db, owner_env):
    import threading
    import time

    done = threading.Event()
    jobs.register("t.wake", "light", lambda *a: done.set())
    worker = threading.Thread(target=jobs._worker, args=("light",), daemon=True)
    worker.start()
    time.sleep(0.3)  # the worker is now asleep (its fallback check is 30 minutes away)
    jobs.enqueue("t.wake", "u1", "w")
    assert done.wait(5), "enqueue should wake a sleeping worker at once"
    jobs.stop()
    worker.join(5)
    jobs._stop.clear()
