# Incident postmortem: video generation outage

> **Fictional incident**, based on the timeline in the assignment brief. Anything that the brief doesn't say
> is marked as an assumption.

| | |
|---|---|
| **Status** | Service restored. Refunds still to be completed |
| **Severity** | SEV-1: the main paid feature was fully down and customers lost credits |
| **Customer impact** | 10:20 to 14:10 IST, 3 hours 50 minutes |
| **Failed generations** | 312 |

This postmortem is blameless. It looks at why the system allowed the mistake, not at who made it.

## Summary

On a Friday morning, a new frontend version was deployed by hand. It contained a developer setting: it sent video
requests to `http://localhost:8000/api`, which means "this computer", instead of the real API. Every Generate Video
click failed, but credits were still deducted. Sign-ups kept working, so the site looked healthy.

No alert fired. The team learned about the problem from a customer's WhatsApp message, 2 hours 20 minutes after it
began. The old version was restored by hand at 14:10. In total, 312 generations failed, and the credits have not yet
been refunded.

## Impact

- **Customers:** nobody could generate a video for 3 hours 50 minutes.
- **Credits:** 312 failed generations were paid for. The number of affected users is not known yet; the plan below finds it.
- **Trust:** customers found the problem before we did, and they paid for something they did not get.
- **Not affected:** sign-ups. This also helped to hide the problem.

## Timeline (IST)

| Time | Event | Since the failure began |
|---|---|---|
| 10:05 | New frontend version is deployed manually | |
| 10:20 | Every Generate Video click fails. Credits are still deducted | 0 |
| 12:40 | First customer complaint arrives by WhatsApp | 2 h 20 min |
| 13:30 | A developer finds that the frontend calls `http://localhost:8000/api` | 3 h 10 min |
| 14:10 | The old version is restored manually | 3 h 50 min |

| Phase | Time taken |
|---|---|
| Finding out that something was wrong | **2 h 20 min** |
| Finding the cause | 50 min |
| Restoring service | 40 min |

Detection took 61% of the outage, so better detection would have helped the most.

## Root cause

The API address was fixed inside the frontend code, and a development value reached production. A customer's browser
then looked for the API on the customer's own computer, where nothing was running.

Asking "why" more than once shows the deeper causes:

1. **Why did every click fail?** The frontend called `localhost` instead of the real API.
2. **Why was that address in production?** The address was part of the code and differed between development and production.
3. **Why did nobody notice before the release?** No automatic check looked at the built frontend or tried to generate a video.
4. **Why did it stay broken so long?** No alert watched whether videos were being generated.
5. **Why did customers lose credits?** Deducting a credit was not tied to a successful video.

### An open question

If the browser never reached the API, how were credits deducted? The brief does not say. Our assumption is that a
separate step, which still worked, deducted the credits before the generation request was sent. This must be confirmed
in the real code, because it is the reason that customers lost money.

## Detection gap

- Server error alerts would **not** have caught this. The failed requests never reached the server, so it saw no errors.
- Sign-ups continued, so a simple "is the site up?" check would have stayed green.
- What did change was an **absence**: users were active, but no videos were being requested.

The demo project has an alert for exactly this, `GenerationsStopped`. It fires when there are more than 2 logins but no
accepted video requests in 3 minutes. In a replay of this incident with simulated numbers, it fired within 4 minutes of
the failure starting. It was also made to fire on the running app
([screenshot](evidence/07b-alert-incident.png)). The demo app has no sign-up page, so logins stand in for sign-ups.

## What went well, and where we were lucky

- The old version was still available, and restoring it fixed the problem.
- The failure was complete, so the cause was clear once a developer looked. A partial failure could have lasted longer.
- We were lucky that a customer told us. Without that message, it could have continued into the weekend.

## Refund plan

**1. Find the affected generations.** List every credit deduction between 10:05 and 14:10 that has no finished video.
We start at 10:05, the time of the release, so that early failures are not missed. In outline (names depend on the real database):

```sql
SELECT d.id, d.user_id, d.credits, d.created_at
FROM credit_deductions d
LEFT JOIN videos v ON v.deduction_id = d.id AND v.status = 'succeeded'
WHERE d.created_at >= '<incident date> 10:05+05:30'
  AND d.created_at <  '<incident date> 14:10+05:30'
  AND v.id IS NULL;
```

**2. Check the list.** The total should be 312. If it isn't, explain the difference before refunding anyone. A user may
have clicked several times, and each deduction counts.

**3. Refund safely.** Save one refund record per failed deduction, with a database rule that allows only one refund for
each deduction. Running the script twice then can't pay anyone twice. Do a dry run first, have a second person approve
the list, refund a small group, check their balances, and then do the rest.

**4. Confirm.** Total credits refunded must equal total credits wrongly deducted. Any generation from before 10:05 that
finished during the outage must not be refunded.

**5. Tell customers.** Contact every affected user, including those who did not complain:

> Between 10:20 AM and 2:10 PM on Friday, our video generator was not working, and you were charged credits for videos
> that were never made. This was our mistake. We have returned [number] credits to your account. You don't need to do anything.

**Target:** refunds finished within one working day. Owner: Backend lead, with approval from the Product owner.

## Corrective actions

P0 = before the next release, P1 = within 2 weeks, P2 = within a month. Owners are roles.

| # | Action | Owner | Priority | In the demo project? |
|---|---|---|---|---|
| 1 | Refund all 312 failed generations and contact the affected users | Backend lead | P0 | Plan only |
| 2 | Use a relative address (`/api`) in the frontend, so that there is no environment address to get wrong | Frontend lead | P0 | Yes |
| 3 | Alert when users are active but no videos are requested | DevOps | P0 | Yes |
| 4 | Charge credits only after a video succeeds, with a hold while it runs | Backend lead | P0 | Yes |
| 5 | After every release, automatically log in, generate one video and wait for the result. Roll back if it fails | DevOps | P1 | No |
| 6 | Replace manual releases with a pipeline that builds, checks and deploys, with one-command rollback | DevOps | P1 | Partly: checks run automatically, deployment is by hand |
| 7 | Stop a release if the built frontend contains `localhost` or other internal addresses | DevOps | P1 | Partly: `security/check_app.py` finds it, but is run by hand |
| 8 | Release to a small share of users first, then to everyone | DevOps | P2 | No |
| 9 | Write a runbook and practise a rollback every three months | Engineering manager | P2 | Yes: runbook written, rollback practised once |

## What would have prevented or shortened it

| Control | Effect on this incident |
|---|---|
| Relative API address | **Prevented:** the wrong address could not have existed |
| Scan for `localhost` in the built frontend | **Prevented:** the release would have stopped |
| One test video after the release | **Caught** soon after the release, before most customers were affected |
| `GenerationsStopped` alert | **Shortened:** detection in about 4 minutes instead of 2 h 20 min |
| One-command rollback | **Shortened:** recovery in minutes instead of 40 minutes |
| Charging only on success | **Reduced harm:** no credits lost, even with the same outage |

## Lesson

"The site is up" and "customers can do what they paid for" are different things. We measured the first. We need to
measure the second.
