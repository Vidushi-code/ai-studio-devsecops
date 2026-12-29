"""The Redis queue. Redis only carries job IDs; Postgres holds the truth."""
import logging

import redis
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job

from app import config
from app.logs import log

connection = redis.Redis.from_url(config.REDIS_URL, socket_connect_timeout=3)
queue = Queue("videos", connection=connection)


def message_id(job):
    return f"{job['id']}-{job['attempts'] + 1}"  # one message per attempt


def enqueue(job):
    """Returns False if Redis is down. The job stays 'queued' and the reconciler sends it later."""
    try:
        queue.enqueue(
            "app.worker.process", str(job["id"]),
            job_id=message_id(job), job_timeout=config.JOB_TIMEOUT_SECONDS, result_ttl=60, failure_ttl=3600,
        )
        return True
    except redis.RedisError as exc:
        log("enqueue_failed", logging.ERROR, job_id=job["id"], request_id=job["request_id"], error=str(exc))
        return False


def is_in_queue(job):
    try:
        state = Job.fetch(message_id(job), connection=connection).get_status()
    except NoSuchJobError:
        return False
    return state in ("queued", "started")
