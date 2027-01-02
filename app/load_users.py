"""Get ready for a load test: 50 fictional users with full credits, and nothing left from the last test.

Needs the owner database login, so run it with:  docker compose run --rm migrate python -m app.load_users
"""
import os

from argon2 import PasswordHasher

from app import store
from app.queueing import queue

HOW_MANY = 50


def prepare(password):
    hashed = PasswordHasher().hash(password)
    with store.connect() as conn:
        mine = "(SELECT id FROM users WHERE email LIKE 'load%%@example.com')"
        conn.execute(f"DELETE FROM credit_ledger WHERE user_id IN {mine}")
        removed = conn.execute(f"DELETE FROM jobs WHERE user_id IN {mine}").rowcount
        for number in range(1, HOW_MANY + 1):
            conn.execute(
                """INSERT INTO users (email, password_hash, balance) VALUES (%s, %s, 100)
                   ON CONFLICT (email) DO UPDATE SET password_hash = excluded.password_hash, balance = 100, reserved = 0""",
                (f"load{number:03}@example.com", hashed))
    queue.empty()
    print(f"Ready: {HOW_MANY} test users with 100 credits each. Removed {removed} old test jobs.")


if __name__ == "__main__":
    prepare(os.environ["DEMO_PASSWORD"])
