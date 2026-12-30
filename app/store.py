"""Every change to jobs and credits lives here, each inside one database transaction.

Life of a job:   queued -> running -> succeeded  (credits charged)
                    ^         |
                    +- retry -+-> failed         (credits released)
"""
import uuid

import psycopg
from psycopg.rows import dict_row

from app import config


class NotEnoughCredits(Exception):
    pass


def connect(user_id=None):
    """Use as: with connect() as conn. Commits on success and rolls back on any error.

    user_id tells Postgres who is logged in, so that row-level security shows only that user's rows.
    """
    conn = psycopg.connect(config.DATABASE_URL, row_factory=dict_row, connect_timeout=5)
    if user_id is not None:
        conn.execute("SELECT set_config('app.user_id', %s, true)", (str(user_id),))
    return conn


def create_job(user_id, prompt, request_id, idempotency_key=None):
    """Reserve credits and create the job together. Returns (job, is_new)."""
    with connect(user_id) as conn:
        # Locking the user row makes simultaneous clicks by one user wait their turn.
        user = conn.execute(
            "SELECT balance - reserved AS available FROM users WHERE id = %s FOR UPDATE", (user_id,)
        ).fetchone()
        if idempotency_key:
            existing = conn.execute(
                "SELECT * FROM jobs WHERE user_id = %s AND idempotency_key = %s",
                (user_id, idempotency_key),
            ).fetchone()
            if existing:
                return existing, False
        if user["available"] < config.JOB_COST:
            raise NotEnoughCredits
        job = conn.execute(
            """INSERT INTO jobs (id, user_id, prompt, cost, request_id, idempotency_key)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING *""",
            (uuid.uuid4(), user_id, prompt, config.JOB_COST, request_id, idempotency_key),
        ).fetchone()
        conn.execute("UPDATE users SET reserved = reserved + %s WHERE id = %s", (job["cost"], user_id))
        _ledger(conn, job, "reserve")
        return job, True


def claim_job(job_id):
    """Start an attempt. Returns None if another worker has it or it is already finished."""
    with connect() as conn:
        return conn.execute(
            """UPDATE jobs SET status = 'running', attempts = attempts + 1,
                      heartbeat_at = now(), updated_at = now()
               WHERE id = %s AND status = 'queued' RETURNING *""",
            (job_id,),
        ).fetchone()


def heartbeat(job_id, attempt):
    with connect() as conn:
        conn.execute(
            """UPDATE jobs SET heartbeat_at = now()
               WHERE id = %s AND status = 'running' AND attempts = %s""",
            (job_id, attempt),
        )


def finish_job(job_id, attempt, result_url):
    """Success: this is the only place where credits are really deducted."""
    with connect() as conn:
        job = conn.execute(
            """UPDATE jobs SET status = 'succeeded', result_url = %s, error = NULL, updated_at = now()
               WHERE id = %s AND status = 'running' AND attempts = %s RETURNING *""",
            (result_url, job_id, attempt),
        ).fetchone()
        if job:  # None means this attempt was replaced, so it must not charge
            conn.execute(
                "UPDATE users SET balance = balance - %(c)s, reserved = reserved - %(c)s WHERE id = %(u)s",
                {"c": job["cost"], "u": job["user_id"]},
            )
            _ledger(conn, job, "charge")
        return job


def fail_attempt(job_id, attempt, error):
    """Queue a retry, or if attempts are used up, fail the job and release its credits."""
    with connect() as conn:
        job = conn.execute(
            """UPDATE jobs
               SET status = CASE WHEN attempts < %s THEN 'queued' ELSE 'failed' END,
                   error = %s, updated_at = now()
               WHERE id = %s AND status = 'running' AND attempts = %s RETURNING *""",
            (config.MAX_ATTEMPTS, error, job_id, attempt),
        ).fetchone()
        if job and job["status"] == "failed":
            conn.execute(
                "UPDATE users SET reserved = reserved - %s WHERE id = %s", (job["cost"], job["user_id"])
            )
            _ledger(conn, job, "release")
        return job


def stale_running_jobs():
    with connect() as conn:
        return conn.execute(
            """SELECT * FROM jobs WHERE status = 'running'
               AND heartbeat_at < now() - make_interval(secs => %s)""",
            (config.STALE_AFTER_SECONDS,),
        ).fetchall()


def old_queued_jobs():
    with connect() as conn:
        return conn.execute(
            """SELECT * FROM jobs WHERE status = 'queued'
               AND updated_at < now() - make_interval(secs => %s) ORDER BY created_at""",
            (config.REQUEUE_AFTER_SECONDS,),
        ).fetchall()


def _ledger(conn, job, kind):
    conn.execute(
        "INSERT INTO credit_ledger (user_id, job_id, kind, amount) VALUES (%s, %s, %s, %s)",
        (job["user_id"], job["id"], kind, job["cost"]),
    )
