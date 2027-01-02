# Architecture

## System diagram

```mermaid
flowchart TB
    USER["Browser<br/>web page"]
    subgraph EDGE["Edge"]
        WEB["Nginx<br/>rate limits, security headers"]
    end
    subgraph APP["Application and data: no ports open to the outside"]
        API["API<br/>login, checks, creates jobs"]
        REDIS[("Redis<br/>job queue")]
        WORKER["Worker (1 or more)<br/>makes the video (simulated)"]
        REC["Reconciler<br/>repairs lost jobs"]
        DB[("Postgres<br/>users, credits, jobs")]
    end
    subgraph OBS["Monitoring"]
        PROM["Prometheus<br/>numbers and alerts"]
        GRAF["Grafana<br/>dashboard"]
    end
    USER -->|"page, /api"| WEB
    WEB -->|"/api only"| API
    API -->|"hold credits, save job"| DB
    API -->|"job ID"| REDIS
    REDIS --> WORKER
    WORKER -->|"result, charge or release"| DB
    REC --> DB
    REC -->|"put back lost jobs"| REDIS
    PROM -->|"reads /metrics"| API
    GRAF --> PROM
```

One setup step is not shown: `migrate` runs once at startup, creates the tables and logins, and exits.

## Security diagram: trust boundaries

A trust boundary is a line where data passes from a less trusted place to a more trusted one, so it must be checked there.

```mermaid
flowchart TB
    subgraph Z0["Not trusted: the internet"]
        U["User, bot or AI agent"]
    end
    subgraph Z1["Zone 1: edge"]
        N["Nginx<br/>10 logins a minute<br/>5 API requests a second<br/>per address"]
    end
    subgraph Z2["Zone 2: application"]
        A["API<br/>token, role, owner and<br/>input checks"]
        W["Worker and reconciler"]
        Q[("Redis")]
    end
    subgraph Z3["Zone 3: data"]
        P[("Postgres<br/>row-level security")]
    end
    subgraph Z4["Release path"]
        C["GitHub checks<br/>tests, secrets, packages, image"]
    end
    U ==>|"Boundary 1: limits and headers"| N
    N ==>|"Boundary 2: who are you, may you?"| A
    A ==>|"Boundary 3: login studio_api<br/>sees only this user's rows"| P
    W ==>|"Boundary 3: login studio_worker<br/>no emails or passwords"| P
    A --- Q
    Q --- W
    C -.->|"Boundary 4: only checked code"| Z2
```

| Boundary | What is checked | If it fails |
|---|---|---|
| 1. Internet to edge | Request speed per address | The API still requires a login |
| 2. Edge to API | Signed token, role, job owner, input length | The database still hides other users' rows |
| 3. API to database | Which rows and columns this login may use | The attacker is limited to what that login can do |
| 4. Code to release | Tests, leaked secrets, unsafe packages, image. The repository owner can bypass this | Roll back to the last good version |

No single control is trusted on its own. If one fails, the next one limits the damage.

**What is open to the outside:** only `web`, `prometheus` and `grafana` have ports, and only on `127.0.0.1`, which is the
computer that runs them. Postgres, Redis and the API can't be reached directly from outside Docker.
