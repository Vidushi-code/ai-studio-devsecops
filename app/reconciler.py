"""The safety net. Every 15 seconds it repairs jobs that something else dropped.

1. Running, but the worker stopped sending heartbeats (it crashed): retry, or fail and release credits.
2. Queued in Postgres, but missing from Redis (Redis was down or lost data): put it back.
"""
import logging
import time

from app import store
from app.logs import log, setup
from app.queueing import enqueue, is_in_queue


def run_once():
    repaired = 0
    for job in store.stale_running_jobs():
        updated = store.fail_attempt(job["id"], job["attempts"], "worker stopped responding")
        if updated:
            repaired += 1
            log("abandoned_job_repaired", logging.WARNING, job_id=job["id"],
                request_id=job["request_id"], new_status=updated["status"])
            if updated["status"] == "queued":
                enqueue(updated)
    for job in store.old_queued_jobs():
        # Sending twice is harmless: only one worker can claim a job.
        if not is_in_queue(job) and enqueue(job):
            repaired += 1
            log("lost_job_requeued", logging.WARNING, job_id=job["id"], request_id=job["request_id"])
    return repaired


if __name__ == "__main__":
    setup("reconciler")
    log("reconciler_ready")
    while True:
        try:
            run_once()
        except Exception:
            log("reconciler_error", logging.ERROR, exc_info=True)
        time.sleep(15)
