# Incident response runbook

What to do when something breaks or looks like an attack. Run all commands from the main project folder.

**First rule:** stop the harm, save the evidence, then look for the cause.

| Level | Meaning | Example | Start within |
|---|---|---|---|
| SEV-1 | Customers can't use the main feature, or data or credits are at risk | No videos can be generated; someone reads another user's data | 5 minutes |
| SEV-2 | The service is degraded | Jobs are very slow; many jobs fail | 30 minutes |
| SEV-3 | No customer impact yet | Blocked password guessing | Same day |

One person leads the incident. They write down each step with the time.

## 1. Triage: what is happening?

```
docker compose ps -a
```

Then open the dashboard (http://localhost:3000) and the alerts (http://localhost:9090/alerts).

| Alert | Check first | Likely fix |
|---|---|---|
| `GenerationsStopped` | Log in and click Generate yourself. Was there a release? | Roll back |
| `WorkerDown` | `docker compose logs worker --tail 50` | `docker compose up -d worker` |
| `HighJobFailureRate` | `docker compose logs worker --since 15m` and look for `job_failed` | Depends on the error. Users are not charged for failed jobs |
| `RepeatedAuthFailures` | `docker compose logs api --since 10m` and look for status 401 and 403 | See Contain |
| `AdminActivity` | Look for `admin_access` in the API logs. Was it expected? | If not, treat it as SEV-1 |

**Follow one user's problem.** Use the job ID to find every step in the logs (PowerShell):

```
docker compose logs api worker reconciler | Select-String "<job id>"
```

## 2. Save the evidence

Do this **before** rebuilding or recreating anything, because recreating a container deletes its logs.

```
mkdir ..\incident-evidence
docker compose logs --timestamps --no-color > ..\incident-evidence\logs.txt
docker compose exec db pg_dump -U studio -f /tmp/evidence.sql studio
docker compose cp db:/tmp/evidence.sql ..\incident-evidence\database.sql
git log --oneline -5 > ..\incident-evidence\version.txt
```

These files contain user data. Keep them **outside** the repository, share them only with the people who need them, and
delete them when the incident is closed. If harm is still going on and saving would take too long, contain it first.

## 3. Contain: stop the harm

| Situation | Action |
|---|---|
| Bad release | `git checkout <last-good-tag>`, then `docker compose up -d --build` |
| Attack through the website | `docker compose stop web`. The site goes offline, but jobs already queued still finish |
| Stolen login tokens | Change `JWT_SECRET` in `.env`, then `docker compose up -d api`. Everyone must log in again |
| Leaked database password | Change `API_DB_PASSWORD` or `WORKER_DB_PASSWORD` in `.env`, then `docker compose up -d` |
| Secret pushed to GitHub | Change the secret **first**. Deleting the file is not enough, because it stays in the history |
| Jobs failing repeatedly | `docker compose stop worker`. Jobs wait safely in the queue |

## 4. Fix the cause

Make the change on a branch, open a pull request and wait for all checks to pass. Add a test or an alert that would have
caught the problem.

## 5. Recover: check that it really works

1. All services are healthy: `docker compose ps -a`
2. Log in and generate one video until it says `succeeded`
3. The alerts are green for 15 minutes
4. Held credits match unfinished jobs. This should return **no rows**:

```
docker compose exec db psql -U studio studio -c "SELECT u.id, u.reserved, coalesce(sum(j.cost), 0) AS should_be FROM users u LEFT JOIN jobs j ON j.user_id = u.id AND j.status IN ('queued', 'running') GROUP BY u.id HAVING u.reserved <> coalesce(sum(j.cost), 0)"
```

## 6. Communicate

| When | Who | What |
|---|---|---|
| Within 15 minutes of a SEV-1 | The team | What is broken, who leads, when the next update comes |
| Every 30 minutes | The team and customer support | Current state, even if nothing changed |
| Once impact is confirmed | Affected customers | What happened, what it means for them, what we are doing |
| If user data was exposed | Management and legal, immediately | They decide on legal notifications. Don't wait for the full investigation |
| Within 5 working days | Everyone | Blameless postmortem ([example](postmortem.md)) |

> We know that video generation is not working at the moment. We are fixing it now, and you will not be charged for
> failed videos. Next update at [time].

Say only what is confirmed. Don't guess the cause or promise a time you can't keep.
