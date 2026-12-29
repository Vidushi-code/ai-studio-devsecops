"""Numbers about the app, in the format Prometheus reads. Served at GET /metrics.

Nginx only forwards /api/, so this page can't be opened from outside.
"""
from prometheus_client import REGISTRY, Counter, Histogram
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily
from rq import Worker

from app import store
from app.queueing import connection, queue

REQUESTS = Counter("http_requests_total", "Requests handled by the API", ["method", "path", "status"])
DURATION = Histogram("http_request_duration_seconds", "Time taken to answer a request", ["path"])

# Start these at 0, so alerts can tell "none so far" from "no data".
REQUESTS.labels("POST", "/api/generate", "202")
REQUESTS.labels("POST", "/api/login", "200")


def record_request(request, status, seconds):
    # Use the route pattern (/api/jobs/{job_id}), not the real address, or every job would get its own line.
    route = request.scope.get("route")
    path = getattr(route, "path", "unmatched")
    if path == "/metrics":
        return
    REQUESTS.labels(request.method, path, str(status)).inc()
    DURATION.labels(path).observe(seconds)


class StudioCollector:
    """Reads the queue and the database each time Prometheus asks."""

    def describe(self):
        return []

    def collect(self):
        yield GaugeMetricFamily("studio_queue_length", "Jobs waiting for a worker", value=queue.count)
        yield GaugeMetricFamily("studio_workers", "Workers that are alive", value=len(Worker.all(queue=queue)))
        with store.connect() as conn:
            rows = conn.execute("SELECT status, count(*) AS n FROM jobs GROUP BY status").fetchall()
        counts = {row["status"]: row["n"] for row in rows}
        finished = CounterMetricFamily("studio_jobs_finished", "Finished jobs", labels=["result"])
        for result in ("succeeded", "failed"):
            finished.add_metric([result], counts.get(result, 0))
        yield finished
        yield GaugeMetricFamily("studio_jobs_running", "Jobs being worked on", value=counts.get("running", 0))


REGISTRY.register(StudioCollector())
