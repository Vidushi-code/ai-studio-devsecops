"""All settings come from environment variables. Missing secrets stop the app at startup."""
import os

DATABASE_URL = os.environ["DATABASE_URL"]
REDIS_URL = os.environ["REDIS_URL"]
JOB_COST = 10
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))
SIM_MIN_SECONDS = float(os.getenv("SIM_MIN_SECONDS", "30"))
SIM_MAX_SECONDS = float(os.getenv("SIM_MAX_SECONDS", "90"))
SIM_FAIL_RATE = float(os.getenv("SIM_FAIL_RATE", "0.1"))
JOB_TIMEOUT_SECONDS = 180
HEARTBEAT_SECONDS = 5
STALE_AFTER_SECONDS = 60        # running job with no heartbeat for this long = worker died
REQUEUE_AFTER_SECONDS = 30      # queued job missing from Redis for this long = lost message
