# Load test report

**Question:** what happens when 50 users ask for a video at the same moment?

**Answer:** the website coped, but the queue did not. One worker finished 4 of 50 jobs in 5 minutes. With 10 workers, it was 45.

## Results

|                                          | Before: 1 worker      | After: 10 workers     |
| ---------------------------------------- | --------------------- | --------------------- |
| Jobs accepted                            | 50 of 50              | 50 of 50              |
| **Jobs finished within 5 minutes**       | **4**                 | **45**                |
| Jobs failed                              | 0                     | 0                     |
| Still waiting or running after 5 minutes | 46                    | 5                     |
| **Throughput**                           | **0.8 jobs a minute** | **9.0 jobs a minute** |
| Time to accept a job (median / 95%)      | 503 / 508 ms          | 736 / 741 ms          |
| Time to finish a job (median / slowest)  | 146.7 / 228.0 s       | 160.7 / 301.5 s       |
| API requests                             | 7,108, 0% failed      | 4,455, 0% failed      |

"Time to finish" counts only the jobs that finished, and it includes waiting in the queue. The "before" median looks good only
because the 46 slowest jobs are missing from it.

| Before                                                    | After                                                      |
| --------------------------------------------------------- | ---------------------------------------------------------- |
| ![Result with 1 worker](evidence/12a-load-before.png)     | ![Result with 10 workers](evidence/12c-load-after.png)     |
| ![Dashboard with 1 worker](evidence/12b-queue-before.png) | ![Dashboard with 10 workers](evidence/12d-queue-after.png) |

## What broke first

The queue. One worker does one job at a time, and a job takes 30 to 90 seconds. With 1 worker, the queue went from 49 to
about 44 and stayed there. The API was not the problem: it accepted every job in about half a second and had no errors.

At 0.8 jobs a minute, all 50 jobs would have taken about an hour. That is an estimate, not a measurement.

## What I changed

Only the number of workers, from 1 to 10:

```
docker compose up -d --scale worker=10
```

No code changed. Only one worker can claim a job, so adding workers does not make a job run twice.

## Why 5 jobs did not finish

50 jobs × about 60 seconds ÷ 10 workers is about 300 seconds, which is the whole test. About 1 attempt in 10 also fails on
purpose and is retried. These 5 jobs were not lost; they needed more time. About 15 workers should finish all 50 in time,
but I have not tested that.

## The cost of the change

Accepting a job became slower: 736 ms instead of 503 ms. The likely reason is that all the workers share one laptop with the
API and the database. Each worker also opens database connections, so the number of workers can't grow without limit.

In production, I would add workers when the queue grows and remove them when it is empty.

## Test environment

|            |                                                                                         |
| ---------- | --------------------------------------------------------------------------------------- |
| Computer   | One laptop, running everything: app, database, monitoring and the test itself           |
| Processor  | 13th Gen Intel Core i7-13620H                                                                             |
| Memory     | 16 GB                                                                          |
| System     | Windows with Docker Desktop                                                             |
| Date       | 2 January 2027                                                                          |
| Tool       | k6 1.4.0, script: [`loadtest/load.js`](../loadtest/load.js)                             |
| Users      | 50 fictional users, one video each, status checked every 2 seconds, for up to 5 minutes |
| Job length | Simulated: random, 30 to 90 seconds, 10% of attempts fail                               |

## Limits of this test

- Each setup was run **once**. Job lengths are random, so another run would give slightly different numbers.
- The test calls the API directly and **skips Nginx**. All 50 users share one address, so the rate limit would have blocked
  most of them. The limit is tested separately in the [security assessment](security-assessment.md).
- The videos are simulated. Real generation would use far more computing power, or be limited by the AI provider.

## Run it yourself

```
docker compose stop worker
docker compose run --rm migrate python -m app.load_users
docker compose up -d --scale worker=10
docker compose run --rm -e RUN_NAME=after k6 run -q /loadtest/load.js
```
