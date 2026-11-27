# Superpower — Engineering Workflow for the AI Campaign Planner

How we (humans and AI coding agents) build this project. These are working habits, not suggestions. Pair this with `skill.md` (project rules) and the handover docs.

## The loop

```
Understand → Plan → Test first → Build small → Verify → Review → Ship → Learn
```

### 1. Understand before touching code
- Restate the task in one sentence and list what "done" looks like.
- Read the relevant handover section and existing code in that area first.
- If the request is ambiguous and expensive to redo, ask one clear question. If it's cheap, make a reasonable call and note it.

### 2. Plan in writing
- For anything bigger than ~30 lines, write a short plan in the PR/issue: files to change, schema changes, API changes, tests, risks.
- Break work into steps that each leave the app working (≤ 1 day each).
- Prefer the smallest change that solves the problem. No speculative features.

### 3. Test first (TDD where it matters)
- Write the failing test before the fix for: services, validators, ownership checks, credit logic, bug fixes.
- Every bug fix gets a regression test that fails without the fix.
- AI chains: write the schema + fixture test first, then the prompt.

### 4. Build small
- One concern per commit; commit message says *why*.
- Keep functions short and named for what they do.
- Follow the layers: api → services → repositories / ai.

### 5. Verify — evidence, not claims
Before saying "done", actually run and show:
- `make test` and `make lint` output
- `make evals` if prompts/chains changed
- For UI: open the page, click through the main path, check mobile width and console
- For APIs: hit the endpoint (curl/httpie) incl. an unauthorised and a cross-user request

If you can't verify something, say so plainly.

### 6. Debug systematically
1. Reproduce reliably (write the failing test if possible).
2. Read the full error and logs (`request_id`, `job_id`, Langfuse trace).
3. Form one hypothesis, test it, change one thing at a time.
4. Fix the root cause, not the symptom. Add the regression test.
5. After 3 failed attempts, stop and re-read the code from scratch or ask.

### 7. Review
- Self-review the diff before asking others: names, dead code, missing tests, logs, secrets.
- Review checklist: ownership filter · error handling · N+1 queries · input validation · prompt-injection fencing · credit handling · UI states · accessibility.
- Large or risky changes get a second reviewer (human or a fresh agent that didn't write the code).

### 8. Ship safely
- Merge to `main` only with green CI.
- Deploy to staging, smoke test (signup → generate → export), then production.
- DB migrations: additive first, backfill, then remove old columns in a later release.
- Feature flags for anything user-visible and risky.
- Know the rollback command before you deploy.

### 9. Learn
- After an incident: short blameless note — what happened, impact, root cause, fix, prevention.
- Recurring mistake? Add it to `skill.md` → "Common mistakes".
- Track weekly: generation success rate, p95 time, cost per campaign, edit-rate of AI posts.

## Working with AI coding agents

- Give the agent `skill.md` + the relevant handover file as context.
- Ask for a plan first; approve it; then let it implement step by step.
- Require it to run tests and paste results; don't accept "should work".
- Use a separate agent/session to review high-stakes changes (auth, billing, credits, migrations).
- Keep prompts to agents specific: file paths, expected behaviour, acceptance tests.

## Quality bars

| Area | Bar |
| --- | --- |
| Backend coverage | ≥ 80% on services + validators |
| Evals | 100% schema-valid, 0 char-limit violations, judge ≥ 7/10 |
| Frontend | Main E2E path green; no console errors |
| Performance | Campaign p95 < 90 s, API p95 < 300 ms |
| Security | Cross-user tests on every resource endpoint |

## Golden rules

1. Users' data stays theirs — always filter by `user_id`.
2. Never block a request on an LLM.
3. Validate AI output in code.
4. Show evidence before saying done.
5. Small, reversible steps.
