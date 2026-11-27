# Backend Handover — AI Marketing Campaign Planner

Single-user subscription SaaS. One account = one customer. No workspaces, teams or roles. Every row is owned by a `user_id`.

## 1. Stack

| Concern | Choice |
| --- | --- |
| Language | Python 3.12 |
| API | FastAPI, Pydantic v2 |
| ORM / migrations | SQLAlchemy 2 (async) + Alembic |
| DB | PostgreSQL 16 + pgvector |
| Queue / cache | Redis |
| Workers | Celery (or ARQ) |
| Storage | Cloudflare R2 / AWS S3 (boto3) |
| LLM | Claude / OpenAI / Gemini behind `LLMClient` |
| Payments | Razorpay |
| Monitoring | Sentry, Langfuse, structured JSON logs |
| Tests | pytest, pytest-asyncio, httpx, factory-boy |

## 2. Folder structure

```
backend/
├── app/
│   ├── main.py                 # FastAPI app, middleware, routers
│   ├── core/
│   │   ├── config.py           # pydantic-settings, env vars
│   │   ├── security.py         # JWT, Argon2, OAuth
│   │   ├── deps.py             # get_db, get_current_user, require_credits
│   │   ├── logging.py
│   │   └── errors.py           # AppError + handlers
│   ├── models/                 # SQLAlchemy models (one file per aggregate)
│   ├── schemas/
│   │   ├── api/                # request/response DTOs
│   │   └── llm/                # LLM output schemas (strategy, calendar, post...)
│   ├── api/v1/                 # auth, me, brands, campaigns, posts, jobs, exports, billing
│   ├── services/               # business logic, no FastAPI imports
│   ├── repositories/           # DB queries, always filtered by user_id
│   ├── ai/
│   │   ├── client.py           # LLMClient + provider adapters + fallback
│   │   ├── chains/             # strategy, calendar, post, adapt, repair, score
│   │   ├── prompts/            # *.j2 templates, versioned (strategy_v1.j2)
│   │   ├── rag.py              # embeddings + pgvector retrieval
│   │   ├── scraper.py          # website autofill, SSRF-safe
│   │   └── validators.py       # char limits, banned claims, duplicates
│   ├── workers/
│   │   ├── celery_app.py
│   │   └── tasks.py            # generate_campaign, regenerate_post, gen_image
│   └── integrations/           # razorpay.py, storage.py, image_gen.py
├── alembic/
├── evals/                      # sample brands + eval runner
├── tests/{unit,api,ai}
├── pyproject.toml
└── Dockerfile
```

Layering rule: `api` → `services` → `repositories` / `ai`. Routers never touch the DB directly.

## 3. Environment variables

```
DATABASE_URL=postgresql+asyncpg://...
REDIS_URL=redis://...
JWT_SECRET=  JWT_ACCESS_TTL_MIN=15  JWT_REFRESH_TTL_DAYS=30
GOOGLE_CLIENT_ID=  GOOGLE_CLIENT_SECRET=
ANTHROPIC_API_KEY=  OPENAI_API_KEY=  GEMINI_API_KEY=
LLM_PRIMARY=claude  LLM_FALLBACK=openai
S3_ENDPOINT=  S3_BUCKET=  S3_ACCESS_KEY=  S3_SECRET_KEY=
RAZORPAY_KEY_ID=  RAZORPAY_KEY_SECRET=  RAZORPAY_WEBHOOK_SECRET=
SENTRY_DSN=  LANGFUSE_PUBLIC_KEY=  LANGFUSE_SECRET_KEY=
FRONTEND_URL=  CORS_ORIGINS=
```

## 4. Data model

All tables: `id UUID PK`, `created_at`, `updated_at`.

| Table | Key columns |
| --- | --- |
| users | email (unique), password_hash, name, auth_provider, is_verified, plan, credits_balance |
| plans | name, price_inr, monthly_credits, max_brands, features JSONB |
| subscriptions | user_id, plan_id, razorpay_sub_id, status, renews_at |
| brands | user_id, name, industry, website, description, usp, tone JSONB, colors JSONB, logo_url, do_words[], dont_words[] |
| personas | brand_id, name, age_range, location, interests[], pain_points JSONB |
| products | brand_id, name, category, price, features JSONB, offer, image_urls[], landing_url |
| brand_documents | brand_id, source, content, embedding vector(1536) |
| campaigns | user_id, brand_id, product_id, objective, start_date, duration_days (15), budget, platforms[], languages[], status |
| campaign_strategies | campaign_id, version, data JSONB, is_current |
| calendar_posts | campaign_id, day_number, post_date, platform, format, pillar, funnel_stage, topic, hook, post_time, status |
| post_contents | post_id, captions JSONB, ctas JSONB, hashtags[], creative_brief JSONB, script JSONB, quality_score, version |
| platform_variants | post_id, platform, content JSONB, char_count, is_valid |
| assets | user_id, post_id, type, storage_key, prompt, source |
| generation_jobs | user_id, campaign_id, type, status, progress, model, prompt_version, input_tokens, output_tokens, cost_usd, error |
| templates | user_id NULL=global, name, objective, config JSONB |
| audit_logs | user_id, action, entity, entity_id, meta JSONB |

Indexes: `(user_id, created_at)` on top-level tables, `(campaign_id, day_number)` on calendar_posts, HNSW on `brand_documents.embedding`.

Enums: `objective` (awareness, leads, sales, launch, engagement, app_installs, event, festive), `campaign_status` (draft, generating, ready, active, completed, failed), `post_status` (draft, review, approved, scheduled, posted), `job_status` (queued, running, succeeded, failed, cancelled).

## 5. Ownership rule (most important)

Every repository method takes `user_id` and filters on it. Child resources (post, strategy) are loaded by joining up to the owning campaign/brand and checking `user_id`. A resource owned by someone else returns **404**, never 403. Never read `user_id` from the request body.

```python
async def get_campaign(db, user_id: UUID, campaign_id: UUID) -> Campaign:
    c = await db.scalar(select(Campaign).where(Campaign.id == campaign_id, Campaign.user_id == user_id))
    if not c:
        raise NotFound("campaign")
    return c
```

## 6. API (`/api/v1`)

| Method | Path | Notes |
| --- | --- | --- |
| POST | /auth/register, /auth/login, /auth/google, /auth/refresh, /auth/logout | Refresh token in httpOnly cookie |
| GET/PATCH | /me, /me/settings | Profile, plan, credits |
| GET/POST/PATCH/DELETE | /brands, /brands/{id} | Plan caps brand count |
| POST | /brands/autofill | `{url}` → pre-filled Brand Kit (not saved) |
| POST | /brands/{id}/voice-samples | Past posts → brand_documents + embeddings |
| CRUD | /brands/{id}/products, /brands/{id}/personas | |
| POST | /campaigns | Create draft |
| POST | /campaigns/{id}/generate | 202 `{job_id}`; deducts credits |
| GET | /jobs/{id} , /jobs/{id}/stream | SSE events |
| GET/PATCH | /campaigns/{id}/strategy | PATCH = new version |
| POST | /campaigns/{id}/strategy/regenerate | Optional `instructions` |
| GET | /campaigns/{id}/calendar | Posts + content + variants |
| PATCH | /posts/{id} | Edit, move day, status |
| POST | /posts/{id}/regenerate , /posts/{id}/ai-edit , /posts/{id}/variants , /posts/{id}/image | All async jobs |
| GET | /campaigns/{id}/export?format=csv\|xlsx\|pdf\|ics | |
| GET | /usage | Credits, tokens |
| POST | /billing/checkout , /billing/webhook | Webhook verifies signature |

Error shape: `{"error": {"code": "CREDITS_EXHAUSTED", "message": "..."}}`. Codes: `VALIDATION_ERROR`, `NOT_FOUND`, `UNAUTHORIZED`, `CREDITS_EXHAUSTED`, `PLAN_LIMIT`, `RATE_LIMITED`, `GENERATION_FAILED`.

SSE event format:
```
event: progress
data: {"step":"posts","done":7,"total":15,"pct":62}

event: partial
data: {"type":"post","post_id":"..."}

event: done | error
```

## 7. Generation pipeline

`generate_campaign(job_id)` Celery task:

1. Load context: brand, persona, product, objective, dates, platforms, language, festivals in range, top-5 voice examples (pgvector).
2. `strategy_chain` → `CampaignStrategy` (strong model, temp 0.2–0.4).
3. `calendar_chain` → 15 × `CalendarSlot` (cheap model).
4. `post_chain` per slot, 5 concurrent → `PostContent`.
5. `adapt_chain` per extra platform → `PlatformVariant`.
6. `validators` → on failure `repair_chain` (max 2).
7. `score_chain` → quality score.
8. Save after each step; publish progress to Redis channel `job:{id}`.

Rules:
- Each chain = Pydantic schema + `prompts/<name>_vN.j2` + one function. Store `prompt_version` on the job.
- Use provider structured output / tool calling, then `Model.model_validate_json()` again.
- Retries: 3 with exponential backoff; then fallback provider; then mark the step failed, keep partial results.
- Idempotent: re-running a job skips steps already saved.
- Log tokens + cost per call; deduct credits only on success.

Character limits (enforced in `validators.py`): Instagram 2,200 caption / 30 hashtags; X 280/tweet; LinkedIn 3,000; Google Ads headline 30, description 90; YouTube title 70; email subject 50.

## 8. Security checklist

- Argon2id hashing; email verification; refresh-token rotation + reuse detection
- Rate limits (Redis): auth 10/min/IP, generate 5/min/user, global 120/min/user
- Scraper: http/https only, resolve DNS and block private/loopback/link-local IPs, 5 s timeout, 2 MB cap, strip HTML, treat content as data (prompt-injection fence)
- Uploads: MIME + magic-byte check, 10 MB cap, presigned URLs with 15 min expiry
- Razorpay webhook HMAC check; idempotent on event id
- CORS allow-list, security headers, no secrets in logs
- DPDP: `DELETE /me` removes user data + files

## 9. Local setup

```bash
docker compose up -d postgres redis
cd backend && uv sync          # or pip install -e .
alembic upgrade head
python -m app.scripts.seed     # plans + global templates
uvicorn app.main:app --reload
celery -A app.workers.celery_app worker -l info
```

## 10. Testing

- `tests/unit`: services, validators, prompt rendering
- `tests/api`: every endpoint incl. ownership test (user B cannot see user A's data → 404)
- `tests/ai`: chains with recorded LLM fixtures (no live calls in CI)
- `evals/run.py`: 20 sample brands; checks schema validity, limits, banned claims, LLM-judge score ≥ 7/10
- Coverage target 80% on `services` and `ai/validators`

## 11. Definition of done (per endpoint)

Pydantic schemas · ownership filter · error codes · tests incl. ownership · OpenAPI docstring · logs with request_id · migration if schema changed.

## 12. Open items

- Final credit cost per action (proposal: full campaign 10, regenerate post 1, image 3)
- Pick primary LLM after running evals on 2 providers
- Image provider choice (P2)
