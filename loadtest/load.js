// 50 users each ask for one video at the same moment, then check its status every 2 seconds.
// It talks to the API directly inside Docker. Through Nginx, all 50 users would share one address
// and the rate limit would (correctly) block most of them.
import http from "k6/http";
import { check, sleep } from "k6";
import { Counter, Trend } from "k6/metrics";

const API = __ENV.API_URL || "http://api:8000";
const USERS = 50;
const WINDOW = Number(__ENV.WINDOW_SECONDS || 300);
const JSON_HEADERS = { "Content-Type": "application/json" };

const accepted = new Counter("jobs_accepted");
const succeeded = new Counter("jobs_succeeded");
const failed = new Counter("jobs_failed");
const unfinished = new Counter("jobs_unfinished");
const acceptTime = new Trend("accept_time", true);
const jobTime = new Trend("job_time", true);

export const options = {
  setupTimeout: "3m",
  summaryTrendStats: ["med", "p(95)", "max"],
  scenarios: {
    rush: { executor: "per-vu-iterations", vus: USERS, iterations: 1, maxDuration: `${WINDOW + 60}s` },
  },
};

export function setup() {
  const tokens = [];
  for (let i = 1; i <= USERS; i++) {
    const email = `load${String(i).padStart(3, "0")}@example.com`;
    const reply = http.post(`${API}/api/login`, JSON.stringify({ email, password: __ENV.DEMO_PASSWORD }), { headers: JSON_HEADERS });
    if (reply.status !== 200) throw new Error(`Login failed for ${email} (${reply.status}). Run app.load_users first.`);
    tokens.push(reply.json("token"));
  }
  return { tokens };
}

export default function (data) {
  const headers = { ...JSON_HEADERS, Authorization: `Bearer ${data.tokens[__VU - 1]}` };
  const started = Date.now();
  const reply = http.post(`${API}/api/generate`, JSON.stringify({ prompt: "load test" }), { headers });
  acceptTime.add(reply.timings.duration);
  if (!check(reply, { "job accepted": (r) => r.status === 202 })) return;
  accepted.add(1);

  const url = `${API}/api/jobs/${reply.json("job_id")}`;
  while (Date.now() - started < WINDOW * 1000) {
    sleep(2);
    const job = http.get(url, { headers, tags: { name: "job status" } });
    if (job.status !== 200) continue;
    const status = job.json("status");
    if (status === "succeeded" || status === "failed") {
      (status === "succeeded" ? succeeded : failed).add(1);
      jobTime.add(Date.now() - started);
      return;
    }
  }
  unfinished.add(1);
}

export function handleSummary(data) {
  const m = data.metrics;
  const count = (name) => (m[name] ? m[name].values.count : 0);
  const ms = (name, stat) => (m[name] ? m[name].values[stat] : 0);
  const secs = (value) => (value / 1000).toFixed(1);
  const finished = count("jobs_succeeded") + count("jobs_failed");
  const minutes = (count("jobs_unfinished") ? WINDOW : ms("job_time", "max") / 1000) / 60;
  const text = `
LOAD TEST: ${__ENV.RUN_NAME || "run"}   ${new Date().toISOString()}
${USERS} users at once, watched for up to ${WINDOW} seconds

Jobs accepted            ${count("jobs_accepted")} of ${USERS}
Jobs succeeded           ${count("jobs_succeeded")}
Jobs failed              ${count("jobs_failed")}
Jobs still not finished  ${count("jobs_unfinished")}
Throughput               ${(minutes ? finished / minutes : 0).toFixed(1)} jobs per minute

Time to accept a job     median ${ms("accept_time", "med").toFixed(0)} ms, 95% ${ms("accept_time", "p(95)").toFixed(0)} ms
Time to finish a job     median ${secs(ms("job_time", "med"))} s, slowest ${secs(ms("job_time", "max"))} s (finished jobs only)
API requests             ${count("http_reqs")}, failed ${(100 * m.http_req_failed.values.rate).toFixed(2)}%
`;
  return { stdout: text, [`${__ENV.OUT_DIR || "/loadtest"}/result-${__ENV.RUN_NAME || "run"}.txt`]: text };
}
