"""Apply new db/*.sql files in order, then create the fictional demo users. Safe to run repeatedly."""
import os
import pathlib

from argon2 import PasswordHasher
from psycopg import sql

from app.logs import log, setup
from app.store import connect

DEMO_USERS = [("alice@example.com", "user"), ("bob@example.com", "user"), ("admin@example.com", "admin")]


def migrate():
    with connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
        done = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
        for path in sorted((pathlib.Path(__file__).parent.parent / "db").glob("*.sql")):
            if path.name not in done:
                conn.execute(path.read_text())
                conn.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))
                log("migration_applied", name=path.name)


def set_login_passwords():
    """Give the limited database logins their passwords. Without a password, a login can't be used."""
    for role, variable in (("studio_api", "API_DB_PASSWORD"), ("studio_worker", "WORKER_DB_PASSWORD")):
        if os.getenv(variable):
            with connect() as conn:
                conn.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(os.environ[variable])))


def seed(password):
    hashed = PasswordHasher().hash(password)
    with connect() as conn:
        for email, role in DEMO_USERS:
            conn.execute(
                """INSERT INTO users (email, password_hash, role, balance) VALUES (%s, %s, %s, 100)
                   ON CONFLICT (email) DO NOTHING""",
                (email, hashed, role),
            )


if __name__ == "__main__":
    setup("migrate")
    migrate()
    set_login_passwords()
    seed(os.environ["DEMO_PASSWORD"])
