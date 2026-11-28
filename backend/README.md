# AI Marketing Campaign Planner — backend

Single-user subscription SaaS. A user builds a Brand Kit, creates a 15-day campaign, and the
system generates a strategy, a content calendar and platform-specific posts that can be
edited, regenerated and exported. One account is one customer: there are no workspaces,
teams or roles.

## Quick start

You need Docker. Run from the repository root. `make` is optional (see below).

```bash
docker compose up -d --build                                   # API, worker, beat, Postgres, Redis, MinIO
docker compose run --rm api alembic upgrade head               # make -C backend migrate
docker compose run --rm api python -m app.scripts.seed         # make -C backend seed
curl http://localhost:8000/api/v1/health/ready
```

The API is on <http://localhost:8000>, interactive docs on <http://localhost:8000/docs>.

With no `backend/.env`, the stack runs with `LLM_MODE=fake`: generation returns fixture text,
so everything works without API keys. In development, emails are printed to the API log
(`docker compose logs api`), including verification links.

To configure it, `cp backend/.env.example backend/.env`, edit, then
`docker compose up -d` again. Host ports can be changed with `API_PORT`, `POSTGRES_PORT`
(default 5433), `REDIS_PORT` (6380), `MINIO_PORT` and `MINIO_CONSOLE_PORT`.

## Using Groq and Supabase

Put credentials in `backend/.env` only. It is git-ignored.

```ini
# Supabase > Connect > "Session pooler" (port 5432). postgresql:// is fine; TLS is added.
EXTERNAL_DATABASE_URL='postgresql://postgres.<ref>:<url-encoded-password>@<host>.pooler.supabase.com:5432/postgres'
DB_POOL_SIZE=3
DB_MAX_OVERFLOW=2

LLM_MODE=live
LLM_PRIMARY=groq
LLM_FALLBACK=
GROQ_API_KEY=<key>
# Check the current ids and json_schema support at https://console.groq.com/docs/models
GROQ_MODEL_STRONG=<model id>
GROQ_MODEL_FAST=<model id>
```

Then:

```bash
docker compose up -d
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m app.scripts.seed
```

- **Use a Supabase project dedicated to this app.** The migrations create tables named
  `users`, `campaigns` and so on in `public`; an existing table with the same name makes the
  migration fail (it runs in one transaction, so nothing is half-applied).
- Migration `0002` enables row level security on every table, so Supabase's Data API cannot
  read them with the anon key. The app connects as the table owner and is unaffected. If you
  add a table, enable row level security in its migration.
- The direct connection (`db.<ref>.supabase.co`) is IPv6 by default and often unreachable
  from Docker; use the session pooler. The transaction pooler (port 6543) also works:
  prepared statements are switched off automatically.
- **Never point the tests at Supabase.** The suite erases its database and refuses to run
  against anything but a local database whose name ends in `_test`.
- Local Postgres still starts with compose but is unused.

**Groq limits.** A full campaign is roughly 50 model calls. Low per-minute token limits (the
free tier) can make it take many minutes or exhaust the daily quota. Check your limits in
the Groq console. For slow tiers, use one platform per campaign and set:

```ini
POST_CONCURRENCY=1
GROQ_MAX_CONCURRENCY=1
LLM_MAX_RETRIES=6
GROQ_MAX_OUTPUT_TOKENS=4000
CAMPAIGN_SOFT_TIME_LIMIT_SEC=1800
CAMPAIGN_HARD_TIME_LIMIT_SEC=1860
STUCK_JOB_MINUTES=35
SSE_MAX_DURATION_SEC=1900
```

A campaign that fails part-way keeps its finished posts and refunds the credits; calling
generate again only does the missing work. If the model rejects `json_schema`, set
`GROQ_STRUCTURED_MODE=json_object`.

**Embeddings.** Groq and Claude have no embeddings API. Brand-voice samples need
`EMBEDDING_PROVIDER=openai` or `gemini` with that provider's key and embedding model.
Without it, campaign generation still works; only the voice-sample job fails (it is free).

## Development

| Task | Command (from `backend/`) |
| --- | --- |
| Tests and coverage gate | `make test` or `docker compose --profile test run --rm test make test-local` |
| Lint / format | `make lint` / `make fmt` |
| Strict type check | `make typecheck` |
| Run one process on the host | `make api` / `make worker` / `make beat` |
| Evals with real models | `make evals` |
| Eval harness check, no keys | `uv run python -m evals.run --fake` |
| New migration | `uv run alembic revision --autogenerate -m "..."`, then read and fix it |

Tests run in a Linux container because they need Postgres with pgvector, Redis and
WeasyPrint's system libraries. On Windows without `make`, use the `docker compose` form.
For `lint` and `typecheck` without `make`:
`docker compose --profile test run --rm test sh -c "make lint typecheck"`.

No test calls a real model. External services (storage, email, queue, Razorpay, Google, LLM)
are injected through `app/core/container.py`, and tests pass fakes.

## Architecture

```
api/v1  ->  services  ->  repositories (all SQL)   ->  PostgreSQL + pgvector
                      \->  ai (chains, LLMClient)  ->  model providers
API --enqueue--> Redis --> Celery worker --publish--> Redis --> SSE --> browser
```

- **No LLM call happens in an HTTP request.** The API checks ownership, plan limits and
  credits, writes a `generation_jobs` row, enqueues and returns `202 {job_id}`.
- **Ownership.** Every repository function for user data takes `user_id`; child rows are
  joined to their campaign or brand and filtered in the same query. Someone else's resource
  is a 404. `tests/api/test_ownership.py` fails when a new `{id}` route is not covered.
- **Credits** are reserved at enqueue under `SELECT ... FOR UPDATE`, charged on success and
  refunded on failure or cancellation. `services/jobs.settle` is the only terminal
  transition and runs at most once per job. Every change is in `credit_ledger`.
- **Pipeline:** context → strategy → calendar → 15 posts (5 at a time) → platform variants →
  validate/repair → score. Each step is saved before the next, so re-running resumes.
- **Validation is code, not model output:** platform limits, unsupported claims, forbidden
  words and duplicate hooks live in `ai/validators.py`.
- **Queues:** `generation` (campaigns), `interactive` (single-post work), `media` (images),
  `default` (autofill, embeddings, exports, maintenance). Run exactly one `beat`.

## Environment variables

[.env.example](.env.example) lists and documents every setting; a test keeps it complete.

| Group | Main settings |
| --- | --- |
| Runtime | `APP_ENV`, `DEBUG`, `LOG_LEVEL`, `FRONTEND_URL`, `CORS_ORIGINS` |
| Data | `DATABASE_URL`, `EXTERNAL_DATABASE_URL`, `REDIS_URL`, pool sizes |
| Auth | `JWT_SECRET`, token lifetimes, `COOKIE_SECURE`, `GOOGLE_*` |
| Email | `EMAIL_BACKEND` (console, smtp, resend), `SMTP_*`, `RESEND_API_KEY` |
| LLM | `LLM_MODE`, `LLM_PRIMARY`, `LLM_FALLBACK`, keys, `*_MODEL_STRONG/FAST`, `LLM_PRICING` |
| Storage | `S3_*` (`S3_PUBLIC_ENDPOINT` is the host browsers use) |
| Billing | `RAZORPAY_*` |
| Limits | `CREDIT_COST_*`, `RATE_LIMIT_*`, time limits |
| Observability | `SENTRY_DSN`, `LANGFUSE_*` |

In compose, `compose.defaults.env` supplies local defaults and `backend/.env` overrides
them. The addresses of the compose services are fixed under `environment:`.

## Adding an endpoint

1. DTOs in `app/schemas/api/<area>.py` (request models reject unknown fields).
2. Query in `app/repositories/`, taking `user_id` and filtering in the same statement.
3. Logic in `app/services/`, raising `AppError` subclasses. No FastAPI imports.
4. Route in `app/api/v1/<area>.py` with `summary`, `description`, `response_model` and
   `responses=errors(...)`.
5. Tests: happy path, validation error, and an entry in the ownership route table.

## Adding an AI chain

1. Output schema in `app/schemas/llm/`. Do not encode character limits there.
2. `app/ai/prompts/<name>_v1.j2` with `system` and `user` blocks. Pass anything typed by a
   user or scraped through the `fence` filter. A changed prompt gets a new version number.
3. One function in `app/ai/chains/` calling `llm.structured(...)`; never use an SDK directly.
4. Rules in `app/ai/validators.py`, fixture output in `app/ai/fake.py` / `fixtures/`, tests
   in `tests/ai/`, and a step in `evals/run.py`.
5. Run `make evals`.

## Evals

`evals/run.py` runs the chains over 20 sample brands and reports schema validity, limit
violations, banned claims, judge score and cost. It exits 1 if validity is below 100% or
the average judge score is below 7, and 2 if keys or model names are missing.
`--brands 2` gives a cheap smoke run. `--fake` only proves the harness works; it says
nothing about model quality.

## Production

To deploy on Render and Vercel, follow [DEPLOYMENT.md](../DEPLOYMENT.md).

The app refuses to start with `APP_ENV=prod` if `DEBUG` is on, secrets are missing or
default, `LLM_MODE` is not `live`, cookies are not secure, or email would go to the console.

- Run uvicorn behind a TLS proxy and set `FORWARDED_ALLOW_IPS` to the proxy's address, or
  per-IP rate limits will see only the proxy.
- The bucket needs a CORS rule allowing `PUT` and `GET` from the frontend origin (AWS S3 and
  R2 do not allow this by default).
- Point the Razorpay webhook at `/api/v1/billing/webhook` and subscribe to the
  `subscription.*` events.
- Review `app/ai/festivals.py` before each year; lunar dates there are approximate.

## Decisions

Choices made where the specification did not settle a point.

**LLM**
- Claude uses native JSON-schema output and sends no `temperature` unless
  `CLAUDE_SEND_TEMPERATURE=true`: current Claude models reject forced tool choice and
  non-default sampling. The strong tier also asks for Anthropic's server-side refusal
  fallback (`CLAUDE_SERVER_FALLBACK`).
- Groq was added as a fourth provider through its OpenAI-compatible API.
- Model names and prices are configuration only.
- A model missing from `LLM_PRICING` is logged as costing 0.
- Embeddings have no cross-provider fallback because vector spaces are incompatible.
- Concurrency limits are per worker process, not across the whole cluster.
- RAG chunk sizes count words and punctuation as tokens, avoiding a tokenizer download.
- A calendar that is still wrong after two repairs has platforms, formats and pillars
  corrected in code. Missing days or duplicate hooks fail the job.
- If the quality judge is unavailable, the post is kept unscored.

**Product behaviour**
- Campaigns are exactly 15 days, one post per day.
- A post gets a variant for every other campaign platform, plus its own when that is X,
  email, Google Ads or YouTube, which need structured fields.
- Banned claims in a user's own manual edits are flagged, not blocked.
- Restoring a strategy or post version creates a new version; history is never rewritten.
- Editing one field by job merges only that field, so it cannot undo a manual edit made
  while the job ran.
- Manual edits keep the old score and mark it stale.
- The monthly campaign limit counts creations (from the audit log), so deleting a campaign
  does not free quota. Duplicates count.
- Sign-in works before email verification; AI jobs, uploads and subscribing require it.
- Resetting a password also verifies the email. This covers a lost verification mail.
- Linking Google to an unverified password account removes that password, because its
  creator never proved they own the address.

**Billing and credits**
- A plan changes only when the webhook confirms it. Credits are granted once per plan change
  or billing period. Activating a new plan cancels the previous subscription.
- The monthly beat reset covers accounts without an active paid subscription; paid accounts
  refill on `subscription.charged`. Credits do not roll over.
- The reaper also fails jobs left queued for 60 minutes.

**Security and platform**
- Files are stored in PostgreSQL by default (`STORAGE_BACKEND=database`), served through
  signed 15-minute links that mirror presigned URLs. `STORAGE_BACKEND=s3` uses object
  storage instead; local compose does this with MinIO.
- `APP_ENV=staging` is for a public test deployment: unique secrets, secure cookies and no
  debug are enforced, while billing, email delivery and live models stay optional.
- The frontend host proxies `/api` to the backend, so the refresh cookie stays
  `SameSite=Lax` and first-party.
- With `RUN_WORKER_IN_WEB=true` one container forks the web server and the worker from a
  single preloaded app, to fit in 512 MB. If either exits, the container exits.
- API responses are sent with `Cache-Control: no-store`.
- Uploads go to a staging key; confirm verifies the bytes and copies them to the final key,
  so a still-valid upload URL cannot replace a confirmed file.
- The scraper allows only ports 80 and 443 and connects to the address it vetted.
- The rate limiter fails open if Redis is down.
- SSE needs the `Authorization` header, so browsers must use fetch-based SSE; the native
  `EventSource` cannot send it. Access tokens are deliberately not accepted in URLs.
- Account deletion is a soft delete plus a background purge, retried daily. The anonymised
  user row, stripped audit entries and Razorpay event records are retained.
- CSV and XLSX cells starting like a formula are neutralised.
- `docker build` uses BuildKit cache mounts. The MinIO image defaults to Chainguard's build
  because `minio/minio` could not be pulled from Docker Hub; override with `MINIO_IMAGE`.
- `users.purged_at`, `subscriptions.last_event_at` and `assets.is_confirmed` are columns added
  to support erasure retries, out-of-order webhooks and upload confirmation.
