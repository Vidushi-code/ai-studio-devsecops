import os

import pytest

if not os.environ.get("DATABASE_URL", "").endswith("_test"):
    raise SystemExit("Refusing to run: DATABASE_URL must point to a database ending in _test")
os.environ.setdefault("JWT_SECRET", "test-only-secret-that-is-long-enough-000")

from app import config, migrate, queueing, store  # noqa: E402

config.SIM_MIN_SECONDS = config.SIM_MAX_SECONDS = config.SIM_FAIL_RATE = 0


@pytest.fixture(autouse=True)
def clean():
    migrate.migrate()
    with store.connect() as conn:
        conn.execute("TRUNCATE users, jobs, credit_ledger RESTART IDENTITY CASCADE")
    queueing.connection.flushdb()
    migrate.seed("test-password")


@pytest.fixture
def credits():
    def read(user_id=1):
        with store.connect() as conn:
            row = conn.execute("SELECT balance, reserved FROM users WHERE id = %s", (user_id,)).fetchone()
        return row["balance"], row["reserved"]
    return read
