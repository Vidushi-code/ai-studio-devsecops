CREATE TABLE users (
    id            bigserial PRIMARY KEY,
    email         text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    role          text NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    balance       integer NOT NULL CHECK (balance >= 0),
    -- Credits held for unfinished jobs. Spendable credits = balance - reserved.
    reserved      integer NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    CHECK (reserved <= balance)
);

CREATE TABLE jobs (
    id              uuid PRIMARY KEY,
    user_id         bigint NOT NULL REFERENCES users (id),
    prompt          text NOT NULL,
    status          text NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    cost            integer NOT NULL CHECK (cost > 0),
    attempts        integer NOT NULL DEFAULT 0,
    error           text,
    result_url      text,
    request_id      text NOT NULL,
    idempotency_key text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    heartbeat_at    timestamptz,
    UNIQUE (user_id, idempotency_key)
);
CREATE INDEX jobs_unfinished ON jobs (status, updated_at) WHERE status IN ('queued', 'running');
CREATE INDEX jobs_by_user ON jobs (user_id, created_at DESC);

-- One row per credit movement: the audit trail.
CREATE TABLE credit_ledger (
    id         bigserial PRIMARY KEY,
    user_id    bigint NOT NULL REFERENCES users (id),
    job_id     uuid NOT NULL REFERENCES jobs (id),
    kind       text NOT NULL CHECK (kind IN ('reserve', 'charge', 'release')),
    amount     integer NOT NULL CHECK (amount > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);
-- The database itself refuses a second reservation, or a second charge/release, for one job.
CREATE UNIQUE INDEX one_reserve_per_job ON credit_ledger (job_id) WHERE kind = 'reserve';
CREATE UNIQUE INDEX one_settlement_per_job ON credit_ledger (job_id) WHERE kind IN ('charge', 'release');
