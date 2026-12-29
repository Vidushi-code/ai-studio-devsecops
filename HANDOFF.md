# Developer handoff

What the app needs in order to run. How to package, connect, deploy and secure it is the DevOps engineer's job.

## Programs (all Python 3.13, all from this one codebase)

| Program    | Start command                                                     | Notes                                                      |
| ---------- | ----------------------------------------------------------------- | ---------------------------------------------------------- |
| API        | `uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log` | Health check: `GET /api/health`                            |
| Worker     | `python -m app.worker`                                            | Handles one job at a time. More copies = more jobs at once |
| Reconciler | `python -m app.reconciler`                                        | Run exactly one                                            |
| Migration  | `python -m app.migrate`                                           | Runs once, then exits. Must finish before the others start |

The web page is the three static files in `web/`. It calls `/api/...` on its own address,
so whatever serves the page must also forward `/api/` to the API.

## Also needed

PostgreSQL 17 and Redis 7.

## Environment variables

| Name                                 | Needed by | Secret? | Meaning                                       |
| ------------------------------------ | --------- | ------- | --------------------------------------------- |
| `DATABASE_URL`                       | all       | yes     | `postgresql://USER:PASSWORD@HOST:5432/DBNAME` |
| `REDIS_URL`                          | all       | no      | `redis://HOST:6379/0`                         |
| `JWT_SECRET`                         | API       | yes     | Signs login tokens. Long and random           |
| `DEMO_PASSWORD`                      | migration | yes     | Password for the fictional demo users         |
| `MAX_ATTEMPTS`                       | all       | no      | Default 3                                     |
| `SIM_MIN_SECONDS`, `SIM_MAX_SECONDS` | worker    | no      | Default 30 and 90                             |
| `SIM_FAIL_RATE`                      | worker    | no      | Default 0.1 (10% of attempts fail)            |

## Demo users

`alice@example.com`, `bob@example.com`, `admin@example.com`

## Tests

Install `requirements-dev.txt`, then run `python -m pytest`. They need Postgres and Redis,
and erase data, so they refuse to run unless the database name ends in `_test`.
