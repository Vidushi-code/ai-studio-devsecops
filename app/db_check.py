"""What could an attacker do with the API's database login? Changes nothing: every test is rolled back."""
import psycopg

from app import store


def attempt(sql, user_id=None):
    try:
        with store.connect(user_id) as conn, conn.transaction(force_rollback=True):
            cursor = conn.execute(sql)
            return cursor.fetchone()["n"] if cursor.description else cursor.rowcount
    except psycopg.errors.InsufficientPrivilege:
        return "denied"


def run():
    with store.connect() as conn:
        who = conn.execute(
            "SELECT current_user AS name, rolsuper FROM pg_roles WHERE rolname = current_user").fetchone()
    checks = [
        ("Is not a superuser", "yes" if who["rolsuper"] else "no", "no"),
        ("Users visible with nobody logged in", attempt("SELECT count(id) AS n FROM users"), 0),
        ("Users visible when user 1 is logged in", attempt("SELECT count(id) AS n FROM users", 1), 1),
        ("Alice's jobs visible when Bob is logged in",
         attempt("SELECT count(id) AS n FROM jobs WHERE user_id = 1", 2), 0),
        ("Read password hashes", attempt("SELECT count(password_hash) AS n FROM users", 1), "denied"),
        ("Give user 1 free credits", attempt("UPDATE users SET balance = 9999 WHERE id = 1", 1), "denied"),
        ("Delete the credit history", attempt("DELETE FROM credit_ledger", 1), "denied"),
    ]
    print(f"Database login used by the API: {who['name']}\n")
    failed = 0
    for name, got, wanted in checks:
        ok = got == wanted
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {got} (should be {wanted})")
    print(f"\n{len(checks) - failed} passed, {failed} failed")
    return failed


if __name__ == "__main__":
    raise SystemExit(1 if run() else 0)
