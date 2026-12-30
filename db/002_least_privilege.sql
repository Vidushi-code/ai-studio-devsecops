-- Two limited database logins. The owner login is now only for migrations.
--   studio_api:    sees only the rows of the user who is logged in
--   studio_worker: finishes jobs and settles credits; can't read emails or passwords
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'studio_api') THEN CREATE ROLE studio_api LOGIN; END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'studio_worker') THEN CREATE ROLE studio_worker LOGIN; END IF;
END $$;

-- The API sets app.user_id at the start of each transaction. If it is missing, no rows match.
CREATE FUNCTION current_app_user() RETURNS bigint LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('app.user_id', true), '')::bigint $$;

GRANT SELECT (id, email, role, balance, reserved), UPDATE (reserved) ON users TO studio_api;
GRANT SELECT, INSERT ON jobs TO studio_api;
GRANT INSERT ON credit_ledger TO studio_api;
GRANT SELECT (id, balance, reserved), UPDATE (balance, reserved) ON users TO studio_worker;
GRANT SELECT, UPDATE ON jobs TO studio_worker;
GRANT INSERT ON credit_ledger TO studio_worker;
GRANT USAGE ON SEQUENCE credit_ledger_id_seq TO studio_api, studio_worker;

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE credit_ledger ENABLE ROW LEVEL SECURITY;

CREATE POLICY own_user ON users TO studio_api USING (id = current_app_user());
CREATE POLICY own_jobs ON jobs TO studio_api USING (user_id = current_app_user());
CREATE POLICY own_reservations ON credit_ledger FOR INSERT TO studio_api
    WITH CHECK (user_id = current_app_user() AND kind = 'reserve');
CREATE POLICY worker_users ON users TO studio_worker USING (true);
CREATE POLICY worker_jobs ON jobs TO studio_worker USING (true);
CREATE POLICY worker_ledger ON credit_ledger FOR INSERT TO studio_worker
    WITH CHECK (kind IN ('charge', 'release'));

-- The two things the API needs beyond one user's rows, each as narrow as possible.
CREATE FUNCTION login_lookup(wanted text) RETURNS TABLE (id bigint, password_hash text)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
    AS $$ SELECT u.id, u.password_hash FROM users u WHERE u.email = wanted $$;
CREATE FUNCTION job_counts() RETURNS TABLE (status text, n bigint)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
    AS $$ SELECT j.status, count(*) FROM jobs j GROUP BY j.status $$;
REVOKE ALL ON FUNCTION login_lookup(text), job_counts() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION login_lookup(text), job_counts() TO studio_api;
