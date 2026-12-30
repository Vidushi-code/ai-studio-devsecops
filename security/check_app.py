"""Security checks for YOUR OWN copy of the app. Needs only Python; run it from the main folder:

    python security/check_app.py

It refuses to test anything except localhost.
"""
import base64
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SITE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
if urllib.parse.urlparse(SITE).hostname not in ("localhost", "127.0.0.1"):
    raise SystemExit("Refusing to run: only test your own app on localhost.")
SITE = SITE.replace("//localhost", "//127.0.0.1")  # avoids a slow IPv6 lookup on Windows
env = dict(line.split("=", 1) for line in pathlib.Path(".env").read_text().splitlines()
           if "=" in line and not line.startswith("#"))
PASSWORD = env["DEMO_PASSWORD"].strip()
results = []


def call(path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(SITE + path, json.dumps(body).encode() if body else None, headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as r:
            return r.status, r.read().decode(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), e.headers


def login(email):
    status, text, _ = call("/api/login", {"email": email, "password": PASSWORD})
    if status == 429:
        raise SystemExit("The login limit is still active from an earlier run. Wait 2 minutes and try again.")
    if status != 200:
        raise SystemExit(f"Could not log in as {email} (status {status}). Is the app running?")
    return json.loads(text)["token"]


def check(name, ok, detail):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")


print(f"Testing {SITE} at {time.strftime('%Y-%m-%d %H:%M')}\n")
alice, bob, admin = (login(f"{name}@example.com") for name in ("alice", "bob", "admin"))

print("-- Who can see what")
jobs = json.loads(call("/api/jobs", token=alice)[1])
if not jobs:
    raise SystemExit("Alice has no jobs yet. Generate one video in the app first.")
status = call(f"/api/jobs/{jobs[0]['id']}", token=bob)[0]
check("Bob can't open Alice's job", status == 404, f"status {status}, should be 404")
status = call("/api/jobs")[0]
check("Login is required", status == 401, f"status {status}, should be 401")
status = call("/api/admin/summary", token=alice)[0]
check("Normal user can't open the admin page", status == 403, f"status {status}, should be 403")
status = call("/api/admin/summary", token=admin)[0]
check("Admin can open the admin page", status == 200, f"status {status}, should be 200")
part = lambda data: base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
fake = f"{part({'alg': 'none', 'typ': 'JWT'})}.{part({'sub': '1', 'exp': int(time.time()) + 3600})}."
status = call("/api/me", token=fake)[0]
check("Fake unsigned token is refused", status == 401, f"status {status}, should be 401")

print("\n-- What the public site gives away")
status = call("/metrics")[0]
check("Internal metrics are hidden", status == 404, f"status {status}, should be 404")
patterns = r"localhost|127\.0\.0\.1|postgres(?:ql)?://|redis://|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20}|PRIVATE KEY"
found = sorted({f"{page} contains {m}" for page in ("/", "/app.js", "/style.css")
                for m in re.findall(patterns, call(page)[1])})
check("No secrets or internal addresses in the frontend", not found, "; ".join(found) or "none found")
headers = call("/")[2]
wanted = ("Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy")
missing = [h for h in wanted if h not in headers]
check("Security headers are set", not missing, "missing " + ", ".join(missing) if missing else "all set")
server = headers.get("Server", "")
check("Server version is hidden", "/" not in server, f"Server header says '{server}'")

print("\n-- Bots and scraping")
started = time.time()
codes = [call("/api/jobs", token=alice)[0] for _ in range(150)]
check("Fast scraping is slowed down", 429 in codes,
      f"150 requests in {time.time() - started:.1f}s: {codes.count(200)} answered, {codes.count(429)} blocked")
codes = [call("/api/login", {"email": "alice@example.com", "password": f"wrong-{i}"})[0] for i in range(30)]
check("Password guessing is slowed down", 429 in codes,
      f"30 wrong passwords: {codes.count(401)} tried, {codes.count(429)} blocked")

print(f"\n{results.count(True)} passed, {results.count(False)} failed")
