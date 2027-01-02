# Security assessment

**Scope:** my own demo app, running on my own computer, with fictional users. Nothing else was tested.

![Risk map: each asset with its threat, control, evidence, and risk before and after the fixes](images/risk-map.png)

## Result

| Test | Before | After |
|---|---|---|
| App checks (`security/check_app.py`) | 6 passed, 5 failed ([proof](evidence/08a-app-check-before.png)) | 11 passed, 0 failed ([proof](evidence/08b-app-check-after.png)) |
| Database checks (`app/db_check.py`) | 0 passed, 7 failed ([proof](evidence/09a-db-check-before.png)) | 7 passed, 0 failed ([proof](evidence/09b-db-check-after.png)) |

Passing these checks does not mean that the app is secure. It means that these specific weaknesses are fixed. The open
risks are listed below.

## Attack surface

| Area | What exists | Who can reach it |
|---|---|---|
| Address | `localhost:8080`, no public domain | Only this computer |
| Public routes | `/`, `/app.js`, `/style.css`, `POST /api/login`, `GET /api/health` | Anyone |
| User routes | `GET /api/me`, `POST /api/generate`, `GET /api/jobs`, `GET /api/jobs/{id}` | Logged-in users, own data only |
| Admin route | `GET /api/admin/summary` | Admins only. Every attempt is logged |
| Internal route | `/metrics` on the API | Only inside Docker. Nginx does not forward it |
| Monitoring | Prometheus on port 9090, Grafana on port 3000 | Only this computer. Prometheus has no login |
| Roles | User, admin | |
| Data stores | Postgres (users, credits, jobs), Redis (job IDs only) | Only inside Docker |
| File storage | None. The demo makes no real video files | Not applicable |
| Outside services | None at run time. GitHub Actions for checks | |

## How it was tested

1. **Who can see what:** log in as Alice, Bob and an admin, then try to open each other's jobs and the admin page. Also
   try no token and a fake, unsigned token.
2. **What the site gives away:** download the frontend files as any visitor can, and search them for keys, passwords and
   internal addresses. Look at the response headers.
3. **Scraping:** send 150 requests as fast as possible with a valid login, and count how many are answered.
4. **Password guessing:** send 30 wrong passwords for one account.
5. **Database:** use the API's own database login and try to read other users' rows, read password hashes, add credits and
   delete history. Each attempt is undone.

Access control between users passed from the start: Bob received 404 for Alice's job, and the normal user received 403 for
the admin page.

### Public settings and real secrets

| Seen in the frontend | Secret? |
|---|---|
| The address `/api`, the price of 10 credits, the button names | No. Every visitor needs them |
| Database passwords, the token signing key, AI provider keys, prompts | **Yes.** They must stay on the server. None were found |

## Findings register

Owners are roles in this one-person project. "DevOps" is me.

| ID | Severity | Asset | Finding and evidence | Business impact | Fix | Owner | Retest |
|---|---|---|---|---|---|---|---|
| F1 | **High** | Database | The API used the owner login. It could read all 3 password hashes, add credits and delete all 24 credit records ([proof](evidence/09a-db-check-before.png)) | One bug in the API could expose every user and destroy the credit history | Separate limited logins, row-level security | DevOps | ✅ Fixed: 7 of 7 pass |
| F2 | **High** | Accounts | 30 of 30 wrong passwords were tried, none blocked | Accounts taken over by guessing | 10 logins a minute per address | DevOps | ✅ Fixed: 27 of 30 blocked |
| F3 | Medium | API | 150 of 150 rapid requests were answered | Bulk copying of data, higher running costs | 5 API requests a second per address | DevOps | ✅ Fixed: 123 of 150 blocked |
| F4 | Low | Website | Four security headers missing | Easier to embed or trick the page | Headers added in Nginx | DevOps | ✅ Fixed |
| F5 | Low | Website | Nginx version visible | Helps attackers choose known bugs | `server_tokens off` | DevOps | ✅ Fixed |
| F6 | Low | Frontend code | A comment in `app.js` contained an internal address | Reveals how the system is built | Comment removed | Developer | ✅ Fixed |
| F7 | Medium | Release path | A pull request with a failed check could still be merged ([proof](evidence/11b-checks-blocked.png)) | Unsafe code could be released | Checks are now required on `main` ([proof: a push was refused](evidence/11d-push-blocked.png)) | DevOps | 🟡 Partly: the owner can now bypass it |
| F8 | Medium | Container image | The image scan reports high-severity problems ([proof](evidence/11a-checks-passing.png)) | Known bugs in system packages | Rebuild regularly on the newest base image | DevOps | 🔴 Open: shown as a warning |
| F9 | Medium | API | Limits are per address. A slow bot, or one with many addresses, is not stopped | Slow copying and guessing remain possible | Limits per account, and Cloudflare bot checks | DevOps | 🔴 Open |
| F10 | Low now, **High** if public | Website | Plain HTTP, no encryption | Passwords could be read on the network | HTTPS before any public release | DevOps | 🔴 Open: only reachable on this computer |
| F11 | Low | Sessions | A stolen login token works until it expires, up to 1 hour | Short misuse of one account | Ability to cancel tokens | Developer | 🔴 Open |
| F12 | Low | Internal network | All containers share one network, and Redis has no password | A break-in to one container reaches further | Separate networks, Redis password | DevOps | 🔴 Open |

**What comes first:** F9 and F10 must be fixed before the app is opened to the public.

## Bots and scraping

Nginx is the edge layer here, instead of Cloudflare, because the app has no public domain. It does not include a web
application firewall or a bot challenge.

| These limits stop | They do not stop |
|---|---|
| One address sending many requests quickly | A slow bot that stays under the limit |
| Fast password guessing from one address | Guessing spread over many addresses |
| Accidental overload by one client | A real user copying what they are allowed to see |

**Side effect:** people who share one internet address, such as a school, also share the limit. With real users, limits per
account would be fairer.

**With a public domain, I would add Cloudflare:** managed firewall rules, a bot challenge on the login page, and a rate
limit on `/api/`. The origin server should then accept traffic only from Cloudflare, or attackers could go around it.

## What blocks a release, and what only warns

| Check | Result |
|---|---|
| A test fails | ❌ Blocks |
| A password or key is found in Git | ❌ Blocks |
| A Python package has a known vulnerability | ❌ Blocks |
| The image has a **critical** problem that has a fix | ❌ Blocks |
| The image has a **high** problem | ⚠️ Warns |
| The image has a critical problem with no fix yet | ⚠️ Warns, because blocking would not help |

The checks run on every push to `main`, on every pull request, and every Monday, because new vulnerabilities are found in
old code too. Security alerts for repeated failed logins and admin activity were tested ([proof](evidence/10-security-alerts-firing.png)).

## The question in the brief

*If an AI browser agent or an unauthorized user interacts with a web application, how would you determine what they can see,
what they can access, what they can extract and what controls would reduce that risk?*

I would treat an AI agent like any other visitor: whatever reaches the browser, it can read. So I test four things.

| Question | How I find out | What reduces the risk |
|---|---|---|
| What can they **see**? | Open the site without logging in, and read the page, scripts, comments and network traffic | Send nothing to the browser that isn't meant to be public. Keep prompts and business rules on the server |
| What can they **access**? | Try every route as nobody, as user A, as user B and as admin, and change the IDs | Check the login, role and owner on the server for every request, and again in the database |
| What can they **extract**? | Measure how much can be downloaded, and how fast, with a normal account | Short lists, rate limits, bot checks, and alerts on unusual volume |
| What if a control **fails**? | Use the API's own database login and try to do harm | Least privilege, row-level security, logs and a tested response plan |

Hiding buttons or scrambling the code does not count as protection, because an agent can call the API directly. A limit
remains: nobody can fully stop an authorized user, or an agent acting for them, from copying what they are allowed to see.
We can only limit how much, slow it down and notice it.
