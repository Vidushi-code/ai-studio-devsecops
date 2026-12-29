"""The worker: takes one job at a time from the queue and pretends to make a video."""
import logging
import random
import threading
import time

from app import config, store
from app.logs import log, setup
from app.queueing import connection, enqueue, queue


class GenerationError(Exception):
    pass


def simulate_generation(job):
    time.sleep(random.uniform(config.SIM_MIN_SECONDS, config.SIM_MAX_SECONDS))
    # A prompt containing "force-fail" always fails, so failure handling can be demonstrated.
    if "force-fail" in job["prompt"] or random.random() < config.SIM_FAIL_RATE:
        raise GenerationError("simulated provider failure")
    return f"https://example.invalid/videos/{job['id']}.mp4"


def process(job_id):
    job = store.claim_job(job_id)
    if job is None:
        log("job_skipped", job_id=job_id, reason="already taken or finished")
        return
    ids = {"job_id": job_id, "request_id": job["request_id"], "attempt": job["attempts"]}
    log("job_started", **ids)

    stop = threading.Event()
    threading.Thread(target=_beat, args=(job_id, job["attempts"], stop), daemon=True).start()
    started = time.monotonic()
    try:
        url = simulate_generation(job)
    except Exception as exc:
        failed = store.fail_attempt(job_id, job["attempts"], str(exc))
        if failed and failed["status"] == "queued":
            log("job_retrying", logging.WARNING, error=str(exc), **ids)
            enqueue(failed)
        elif failed:
            log("job_failed", logging.ERROR, error=str(exc), credits="released", **ids)
        return
    finally:
        stop.set()
    if store.finish_job(job_id, job["attempts"], url):
        log("job_succeeded", seconds=round(time.monotonic() - started, 1), credits="charged", **ids)
    else:
        log("late_result_ignored", logging.WARNING, **ids)


def _beat(job_id, attempt, stop):
    while not stop.wait(config.HEARTBEAT_SECONDS):
        try:
            store.heartbeat(job_id, attempt)
        except Exception as exc:
            log("heartbeat_failed", logging.WARNING, job_id=job_id, error=str(exc))


if __name__ == "__main__":
    from rq import Worker

    setup("worker")
    logging.getLogger("rq.worker").setLevel(logging.WARNING)
    log("worker_ready")
    # worker_ttl: a crashed worker disappears from the metrics within about 2 minutes.
    Worker([queue], connection=connection, worker_ttl=60).work(logging_level="WARNING")
