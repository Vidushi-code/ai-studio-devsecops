# AI Studio (fictional demo)

A small web app that shows how to run slow, paid AI jobs safely.

Generating an AI video can take minutes. If the user has to wait on one long request, it can time out and
they may lose credits. Here, the app replies straight away with a job ID and does the work in the background.
**Credits are charged only when a job succeeds.**

> Video generation is simulated with a 30–90 second wait. All users and data are fictional.

## How it works

```mermaid
flowchart LR
    U[Browser] --> W[Nginx]
    W -->|/api| A[API]
    A --> D[(Postgres)]
    A --> Q[(Redis queue)]
    Q --> K[Worker]
    K --> D
    R[Reconciler] --> D
    R --> Q
```

| Service | Job |
|---|---|
| `web` | Nginx. Serves the page and passes `/api/` requests to the API. The only service open to your computer |
| `api` | Handles login, creates jobs and reports their status |
| `worker` | Takes one job at a time from the queue and runs it |
| `reconciler` | Repairs jobs that were lost or left unfinished by a crash |
| `migrate` | Creates the database tables and demo users, then exits |
| `db` | Postgres. Stores users, credits and jobs |
| `redis` | Holds the queue of waiting jobs |

A failed job is tried up to 3 times. If it still fails, the user is not charged:

![One job succeeded and was charged; one failed after 3 attempts and was not](docs/evidence/03b-jobs-finished.png)

More detail: [how jobs and credits work](docs/HOW_IT_WORKS.md)

## Setup

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (running), Git and Python 3.

1. Download the project:

   ```
   git clone <repository-url>
   cd <repository-folder>
   ```

2. Create a file named `.env` with the same three names as `.env.example`.
   Run this once for each value, so that all three are different:

   ```
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

3. Start everything:

   ```
   docker compose up -d --build
   ```

4. Check it:

   ```
   docker compose ps -a
   ```

   `db`, `redis` and `api` should be **healthy**. `worker`, `reconciler` and `web` should be **Up**.
   `migrate` should say **Exited (0)**, which means it finished successfully.

5. Open http://localhost:8080 and log in as `alice@example.com`.
   The password is the `DEMO_PASSWORD` value in your `.env` file.

To see a failed job, put `force-fail` in the prompt.

## Configuration

| Name | What it is for |
|---|---|
| `POSTGRES_PASSWORD` | Password for the database |
| `JWT_SECRET` | Signs login tokens, so that nobody can fake one |
| `DEMO_PASSWORD` | Login password for the fictional demo users |

`.env` holds the real values and is never committed. `.env.example` holds placeholders only.

Set `POSTGRES_PASSWORD` and `DEMO_PASSWORD` before the first start.
The database keeps the original values, so changing them in `.env` later has no effect on it.

## Deployment

1. Commit the change and push it:

   ```
   git add .
   git status
   git commit -m "Describe the change"
   git push
   ```

   Check that `.env` is not in the `git status` list before you commit.

2. Put it live:

   ```
   docker compose up -d --build
   ```

3. Check that it works: run `docker compose ps -a`, log in, and generate one video.

4. Give the working version a name, so that you can return to it:

   ```
   git tag v1.1
   git push origin v1.1
   ```

## Rollback

Use this when a new version is broken and users need a working one quickly.

1. Go back to the last working version:

   ```
   git checkout v1.0
   docker compose up -d --build
   ```

2. Once users are safe, undo the bad change properly and deploy again:

   ```
   git switch main
   git revert <bad-commit-id>
   docker compose up -d --build
   git push
   ```

A rollback brings back old **code**, not old **data**. Database changes should therefore only add things,
so that the previous version still works.

This was practised with a deliberately bad release. The screenshots are in [docs/evidence](docs/evidence).

## Useful commands

| Goal | Command |
|---|---|
| Follow the logs | `docker compose logs -f api worker reconciler` |
| Run 4 workers | `docker compose up -d --scale worker=4` |
| Stop, keep the data | `docker compose down` |
| Stop and **delete all data** | `docker compose down -v` |

## Known limitations

- Video generation is simulated, and there are no real payments.
- Everything runs on one computer. If it stops, the whole app stops.
- Deployment and rollback are run by hand.
- The site uses plain HTTP and is only reachable from the computer it runs on.

## Use of AI

Claude (Anthropic) wrote the application code and tests.I wrote my own Dockerfiles, Docker Compose file and Nginx configuration.
