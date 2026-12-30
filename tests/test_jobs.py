from concurrent.futures import ThreadPoolExecutor

import pytest
import redis
from fastapi.testclient import TestClient

from app import config, db_check, migrate, queueing, reconciler, store, worker
from app.main import app

client = TestClient(app)


def login(email):
    r = client.post("/api/login", json={"email": email, "password": "test-password"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def new_job(prompt="ad"):
    return store.create_job(1, prompt, "req-12345678")[0]


def age(job_id, column):
    with store.connect() as conn:
        conn.execute(f"UPDATE jobs SET {column} = now() - interval '10 minutes' WHERE id = %s", (job_id,))


def ledger(job_id):
    with store.connect() as conn:
        rows = conn.execute("SELECT kind FROM credit_ledger WHERE job_id = %s ORDER BY id", (job_id,))
        return [r["kind"] for r in rows]


def test_generate_returns_job_id_and_holds_credits(credits):
    alice = login("alice@example.com")
    r = client.post("/api/generate", json={"prompt": "ad"}, headers=alice)
    assert r.status_code == 202
    assert client.get(f"/api/jobs/{r.json()['job_id']}", headers=alice).json()["status"] == "queued"
    assert credits() == (100, 10)


def test_success_charges_once_even_if_delivered_twice(credits):
    job = new_job()
    worker.process(str(job["id"]))
    worker.process(str(job["id"]))
    assert credits() == (90, 0)
    assert ledger(job["id"]) == ["reserve", "charge"]


def test_retries_then_failure_costs_nothing(credits):
    job = new_job("force-fail")
    for _ in range(config.MAX_ATTEMPTS + 2):
        worker.process(str(job["id"]))
    assert credits() == (100, 0)
    assert ledger(job["id"]) == ["reserve", "release"]


def test_fail_then_success_charges_once(credits):
    job = new_job()
    store.claim_job(job["id"])
    store.fail_attempt(job["id"], 1, "boom")
    worker.process(str(job["id"]))
    assert credits() == (90, 0)


def test_double_click_creates_one_job(credits):
    headers = {**login("alice@example.com"), "Idempotency-Key": "same-click"}
    with ThreadPoolExecutor(5) as pool:
        replies = list(pool.map(
            lambda _: client.post("/api/generate", json={"prompt": "ad"}, headers=headers), range(5)))
    assert len({r.json()["job_id"] for r in replies}) == 1
    assert credits() == (100, 10)


def test_parallel_requests_cannot_overspend(credits):
    def attempt(_):
        try:
            return bool(new_job())
        except store.NotEnoughCredits:
            return False
    with ThreadPoolExecutor(15) as pool:
        assert sum(pool.map(attempt, range(15))) == 10
    assert credits() == (100, 100)


def test_crashed_worker_is_repaired_and_late_result_is_ignored(credits):
    job = new_job()
    store.claim_job(job["id"])
    age(job["id"], "heartbeat_at")
    assert reconciler.run_once() == 1
    second = store.claim_job(job["id"])
    assert second["attempts"] == 2
    assert store.finish_job(job["id"], 1, "late") is None
    assert store.finish_job(job["id"], 2, "ok")
    assert credits() == (90, 0)


def test_job_abandoned_on_last_attempt_releases_credits(credits):
    job = new_job()
    for attempt in range(1, config.MAX_ATTEMPTS + 1):
        store.claim_job(job["id"])
        if attempt < config.MAX_ATTEMPTS:
            store.fail_attempt(job["id"], attempt, "boom")
    age(job["id"], "heartbeat_at")
    reconciler.run_once()
    assert credits() == (100, 0)


def test_lost_message_is_requeued_only_once():
    job = new_job()
    age(job["id"], "updated_at")
    assert reconciler.run_once() == 1
    assert queueing.is_in_queue(job)
    assert reconciler.run_once() == 0


def test_redis_outage_keeps_the_job(monkeypatch):
    def down(*_, **__):
        raise redis.ConnectionError("down")
    monkeypatch.setattr(queueing.queue, "enqueue", down)
    r = client.post("/api/generate", json={"prompt": "ad"}, headers=login("alice@example.com"))
    assert r.status_code == 202


def test_bob_cannot_see_alices_job():
    job = new_job()
    bob = login("bob@example.com")
    assert client.get(f"/api/jobs/{job['id']}", headers=bob).status_code == 404
    assert client.get("/api/jobs", headers=bob).json() == []


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer junk"}])
def test_login_required(headers):
    assert client.get("/api/jobs", headers=headers).status_code == 401


def test_metrics_report_jobs_queue_and_requests():
    alice = login("alice@example.com")
    job_id = client.post("/api/generate", json={"prompt": "ad"}, headers=alice).json()["job_id"]
    client.get(f"/api/jobs/{job_id}", headers=alice)
    worker.process(str(new_job("ad 2")["id"]))
    text = client.get("/metrics").text
    assert "studio_queue_length 1.0" in text
    assert 'studio_jobs_finished_total{result="succeeded"} 1.0' in text
    assert 'path="/api/jobs/{job_id}",status="200"' in text
    assert job_id not in text


def test_only_admins_reach_admin_pages():
    assert client.get("/api/admin/summary").status_code == 401
    assert client.get("/api/admin/summary", headers=login("alice@example.com")).status_code == 403
    assert client.get("/api/admin/summary", headers=login("admin@example.com")).status_code == 200


def test_everything_still_works_with_the_limited_logins(monkeypatch, credits):
    owner = config.DATABASE_URL
    monkeypatch.setenv("API_DB_PASSWORD", "test-api")
    monkeypatch.setenv("WORKER_DB_PASSWORD", "test-worker")
    migrate.set_login_passwords()
    address = owner.split("@", 1)[1]
    api, limited_worker = f"postgresql://studio_api:test-api@{address}", f"postgresql://studio_worker:test-worker@{address}"

    monkeypatch.setattr(config, "DATABASE_URL", api)
    alice, bob = login("alice@example.com"), login("bob@example.com")
    ids = [client.post("/api/generate", json={"prompt": p}, headers=alice).json()["job_id"] for p in ("ad", "force-fail")]
    assert len(client.get("/api/jobs", headers=alice).json()) == 2
    assert client.get("/api/jobs", headers=bob).json() == []
    assert "studio_jobs_finished_total" in client.get("/metrics").text
    assert db_check.run() == 0

    monkeypatch.setattr(config, "DATABASE_URL", limited_worker)
    for job_id in ids * config.MAX_ATTEMPTS:
        worker.process(job_id)
    assert reconciler.run_once() == 0
    monkeypatch.setattr(config, "DATABASE_URL", owner)
    assert credits() == (90, 0)
