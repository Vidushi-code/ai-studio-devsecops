# AI Studio (fictional demo)

A small web app that shows how to run slow, paid AI jobs safely.

Generating an AI video can take minutes. If the user has to wait on one long request, it can time out and
they may lose credits. Here, the app replies straight away with a job ID and does the work in the background.
**Credits are charged only when a job succeeds.**

## Results

| | Before | After |
|---|---|---|
| Jobs finished in 5 minutes, 50 users at once | 4 | **45** |
| App security checks passed | 6 of 11 | **11 of 11** |
| Database security checks passed | 0 of 7 | **7 of 7** |
| Rapid requests blocked | 0 of 150 | **123 of 150** |

| Document | What it covers |
|---|---|
| [Architecture](docs/architecture.md) | System diagram and trust boundaries |
| [How jobs and credits work](docs/HOW_IT_WORKS.md) | Retries, crashes, and why nobody is charged twice |
| [Load test](docs/load-test.md) | 50 users, before and after |
| [Security assessment](docs/security-assessment.md) | Risk map, findings, retests, open risks |
| [Incident postmortem](docs/postmortem.md) | The fictional outage and the refund plan |
| [Incident runbook](docs/runbook.md) | What to do when something breaks |
| [Evidence](docs/evidence) | All screenshots |

![Live dashboard: the queue fills with jobs and empties again](docs/evidence/06-grafana-dashboard.png)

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
| `web` | Nginx. Serves the page, passes `/api/` requests to the API, and limits how fast anyone can send them |
| `api` | Handles login, creates jobs and reports their status |
| `worker` | Takes one job at a time from the queue and runs it |
| `reconciler` | Repairs jobs that were lost or left unfinished by a crash |
| `migrate` | Creates the database tables and demo users, then exits |
| `db` | Postgres. Stores users, credits and jobs |
| `redis` | Holds the queue of waiting jobs |
| `prometheus` | Collects numbers from the API and checks 5 alerts |
| `grafana` | Shows the numbers on a dashboard |

A failed job is tried up to 3 times. If it still fails, the user is not charged:

![One job succeeded and was charged; one failed after 3 attempts and was not](docs/evidence/03b-jobs-finished.png)

## Setup

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (running), Git and Python 3.

1. Download the project:

   ```
   git clone https://github.com/Vidushi-code/ai-studio-devsecops.git
   cd ai-studio-devsecops
   ```

2. Create a file named `.env` with the same six names as `.env.example`.
   Run this once for each value, so that all six are different:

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

   `db`, `redis` and `api` should be **healthy**. The others should be **Up**.
   `migrate` should say **Exited (0)**, which means it finished successfully.

5. Open http://localhost:8080 and log in as `alice@example.com`.
   The password is the `DEMO_PASSWORD` value in your `.env` file.

To see a failed job, put `force-fail` in the prompt.

### Monitoring

- **Alerts:** http://localhost:9090/alerts
- **Dashboard:** http://localhost:3000. Log in as `admin` with your `GRAFANA_PASSWORD`. The first time, choose
  **Dashboards → New → Import** and upload `monitoring/dashboard.json`.

## Configuration

| Name | What it is for |
|---|---|
| `POSTGRES_PASSWORD` | Password for the database |
| `JWT_SECRET` | Signs login tokens, so that nobody can fake one |
| `DEMO_PASSWORD` | Login password for the fictional demo users |
| `GRAFANA_PASSWORD` | Login password for the dashboard |
| `API_DB_PASSWORD` | The API's limited database login: only the current user's rows |
| `WORKER_DB_PASSWORD` | The worker's limited database login: no emails or passwords |

`.env` holds the real values and is never committed. `.env.example` holds placeholders only.

Set `POSTGRES_PASSWORD`, `DEMO_PASSWORD` and `GRAFANA_PASSWORD` before the first start.
The original values are saved then, so changing these three in `.env` later has no effect.

## Deployment

GitHub checks every push for failing tests, leaked secrets and unsafe packages, and scans the image.

1. Commit the change and push it:

   ```
   git add .
   git status
   git commit -m "Describe the change"
   git push
   ```

   Check that `.env` is not in the `git status` list before you commit.

2. When the checks on the **Actions** page are green, put it live:

   ```
   docker compose up -d --build
   ```

3. Check that it works: run `docker compose ps -a`, log in, and generate one video.

4. Give the working version a name, so that you can return to it:

   ```
   git tag v1.2
   git push origin v1.2
   ```

## Rollback

Use this when a new version is broken and users need a working one quickly.

1. Go back to the last working version, for example:

   ```
   git checkout v1.1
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
| Security checks (wait 2 minutes between runs) | `python security/check_app.py` |
| Database checks | `docker compose exec api python -m app.db_check` |
| Stop, keep the data | `docker compose down` |
| Stop and **delete all data** | `docker compose down -v` |

## Known limitations

- Video generation is simulated, and there are no real payments.
- Everything runs on one computer. If it stops, the whole app stops. It is not deployed to a cloud.
- Deployment and rollback are run by hand. The automatic checks don't deploy anything.
- The repository owner can push to `main` before the checks finish.
- The site uses plain HTTP and is only reachable from the computer it runs on.
- Alerts are shown on the Prometheus page. They don't send an email or a message yet.
- Nginx limits are per address, and there is no bot challenge or web application firewall.
- Open security risks are listed in the [findings register](docs/security-assessment.md#findings-register).

## Use of AI

I used **Claude (Anthropic)** throughout this project.

| Part | How it was made |
|---|---|
| App code, web page, tests, security and load test scripts | Written by Claude |
| Dockerfiles, Docker Compose, Nginx, Prometheus, alerts, dashboard, GitHub checks | I built these with Claude's step-by-step guidance and review. It supplied some of the configuration, including the alert rules, Nginx limits and GitHub workflow. At the start, it also produced a complete version of the Docker files, which I then replaced with my own |
| README, postmortem, runbook, reports, diagrams and risk map | Drafted by Claude from my test results, then checked by me |

**What I did and checked myself:** I ran the whole stack on my laptop, fixed the errors that came up, practised a rollback,
made the alerts fire, ran the security checks before and after the fixes, and ran the load tests. Every result and screenshot
in this repository comes from my own runs, except the simulated replay of the incident mentioned in the postmortem, which
Claude ran to test the alert rule.
