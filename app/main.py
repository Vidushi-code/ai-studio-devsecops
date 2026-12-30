"""The API. It only records the job and answers at once; the slow work happens in the worker."""
import logging
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app import metrics, store
from app.logs import log, setup
from app.queueing import connection, enqueue

JWT_SECRET = os.environ["JWT_SECRET"]
hasher = PasswordHasher()
# Checked when the email is unknown, so both cases take equally long and don't reveal who has an account.
DUMMY_HASH = hasher.hash("not-a-real-password")

setup("api")
for name in ("uvicorn", "uvicorn.error"):  # send the web server's own messages through the JSON logger too
    logging.getLogger(name).handlers.clear()
    logging.getLogger(name).propagate = True
app = FastAPI(title="AI Studio (demo)", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def request_log(request: Request, call_next):
    given = request.headers.get("x-request-id", "")
    request.state.request_id = given if re.fullmatch(r"[A-Za-z0-9-]{8,64}", given) else uuid.uuid4().hex
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        # Full details go to the log; the user only gets an ID to quote to support.
        log("unhandled_error", logging.ERROR, exc_info=True, request_id=request.state.request_id)
        response = JSONResponse({"detail": "Something went wrong"}, 500)
    response.headers["X-Request-ID"] = request.state.request_id
    seconds = time.monotonic() - started
    metrics.record_request(request, response.status_code, seconds)
    if request.url.path != "/metrics":
        log("http_request", request_id=request.state.request_id, method=request.method,
            path=request.url.path, status=response.status_code, ms=round(seconds * 1000, 1))
    return response


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class Generate(BaseModel):
    prompt: str = Field(min_length=1, max_length=500)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    try:
        user_id = int(jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"],
                                 options={"require": ["exp", "sub"]})["sub"])
    except (AttributeError, ValueError, jwt.InvalidTokenError):
        raise HTTPException(401, "Please log in")
    with store.connect(user_id) as conn:
        user = conn.execute(
            "SELECT id, email, role, balance, reserved FROM users WHERE id = %s", (user_id,)).fetchone()
    if not user:
        raise HTTPException(401, "Please log in")
    return user


def admin_user(request: Request, user=Depends(current_user)):
    allowed = user["role"] == "admin"
    log("admin_access", logging.INFO if allowed else logging.WARNING, user_id=user["id"], allowed=allowed,
        path=request.url.path, request_id=request.state.request_id)
    if not allowed:
        raise HTTPException(403, "Admins only")
    return user


def public(job):
    """Only the fields a user needs. Internal details stay on the server."""
    return {k: job[k] for k in ("id", "status", "prompt", "attempts", "cost", "result_url", "created_at")}


@app.get("/api/health")
def health():
    with store.connect() as conn:
        conn.execute("SELECT 1")
    connection.ping()
    return {"status": "ok"}


@app.get("/metrics")
def metrics_page():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/login")
def login(body: Login):
    with store.connect() as conn:
        user = conn.execute("SELECT * FROM login_lookup(%s)", (body.email.lower(),)).fetchone()
    try:
        hasher.verify(user["password_hash"] if user else DUMMY_HASH, body.password)
    except VerifyMismatchError:
        user = None
    if not user:
        raise HTTPException(401, "Wrong email or password")
    expires = datetime.now(timezone.utc) + timedelta(hours=1)
    return {"token": jwt.encode({"sub": str(user["id"]), "exp": expires}, JWT_SECRET, algorithm="HS256")}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"email": user["email"], "balance": user["balance"], "reserved": user["reserved"],
            "available": user["balance"] - user["reserved"]}


@app.post("/api/generate", status_code=202)
def generate(body: Generate, request: Request, user=Depends(current_user),
             idempotency_key: str | None = Header(default=None, max_length=100)):
    try:
        job, is_new = store.create_job(user["id"], body.prompt, request.state.request_id, idempotency_key)
    except store.NotEnoughCredits:
        raise HTTPException(402, "Not enough credits")
    if is_new:
        log("job_created", job_id=job["id"], request_id=job["request_id"], user_id=user["id"])
        enqueue(job)
    return {"job_id": job["id"], "status": job["status"]}


@app.get("/api/jobs")
def list_jobs(user=Depends(current_user)):
    with store.connect(user["id"]) as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE user_id = %s ORDER BY created_at DESC LIMIT 20", (user["id"],)
        ).fetchall()
    return [public(row) for row in rows]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: uuid.UUID, user=Depends(current_user)):
    with store.connect(user["id"]) as conn:
        job = conn.execute(
            "SELECT * FROM jobs WHERE id = %s AND user_id = %s", (job_id, user["id"])
        ).fetchone()
    if not job:  # same answer for "missing" and "not yours", so IDs can't be probed
        raise HTTPException(404, "Job not found")
    return public(job)


@app.get("/api/admin/summary")
def admin_summary(admin=Depends(admin_user)):
    with store.connect(admin["id"]) as conn:
        return {row["status"]: row["n"] for row in conn.execute("SELECT * FROM job_counts()")}
