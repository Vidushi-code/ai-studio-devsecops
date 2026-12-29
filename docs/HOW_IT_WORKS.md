# How jobs and credits work

## The journey of one job

1. `POST /api/generate` opens one database transaction. It checks that the user has 10 spare credits,
   puts them **on hold**, and saves the job as `queued`. Either all of this happens or none of it.
2. The API puts the job ID in Redis and replies with the ID straight away.
3. The worker takes the ID and **claims** the job (`queued` → `running`). Only one worker can win a claim.
4. On success, the held credits are **charged**. On failure, the job goes back in the queue,
   up to 3 attempts. After the third failure the held credits are **released**.

| Moment | Balance | On hold | Can spend |
|---|---|---|---|
| Start | 100 | 0 | 100 |
| Job created | 100 | 10 | 90 |
| Succeeded | 90 | 0 | 90 |
| Or: failed 3 times | 100 | 0 | 100 |

## Why nobody is charged twice

- **Double click:** the page sends a unique `Idempotency-Key`. The same key returns the same job.
- **Same job delivered twice:** the second claim fails, so nothing happens.
- **Slow worker finishes after being replaced:** its attempt number is old, so its result is ignored.
- **A bug in our code:** a unique index lets the database accept only one charge or release per job.

## Failed and abandoned jobs

The reconciler checks every 15 seconds.

| Problem | How it is noticed | Repair |
|---|---|---|
| Worker crashed | No heartbeat for 60 seconds (normally every 5) | Retry, or release credits after attempt 3 |
| Redis was down or lost data | `queued` in Postgres for 30 seconds but missing from Redis | Put it back in the queue |

Postgres holds the truth. Redis only carries job IDs, so losing Redis does not lose jobs or credits.

## Tracing one job

Each log line is JSON. The API creates a `request_id`, saves it on the job, and the worker logs it too:

    docker compose logs api worker reconciler | grep <job id>

On Windows PowerShell, use `| Select-String <job id>` instead of `| grep <job id>`.
