# System Architecture — AI Marketing Campaign Planner

## 1. Summary

A single-user subscription SaaS: each account belongs to one person who owns their brands and campaigns. Architecture is a **modular monolith** (one FastAPI codebase) plus **background workers**. All AI generation runs in workers, never inside an HTTP request.

## 2. Component diagram

```mermaid
flowchart LR
  U[Browser<br/>React SPA] -- REST + SSE --> API[FastAPI API<br/>auth, plans, rate limits]
  U -- presigned upload --> S3[(R2 / S3<br/>logos, images)]
  API --> PG[(PostgreSQL + pgvector)]
  API -- enqueue job --> R[(Redis<br/>queue, pub/sub, cache)]
  R --> W[Celery workers<br/>generation chain]
  W -- progress --> R
  W --> PG
  W --> S3
  W --> LLM[LLM providers<br/>Claude / OpenAI / Gemini]
  W --> IMG[Image model]
  W --> WEB[Public websites<br/>scraper]
  API --> PAY[Razorpay]
  PAY -- webhook --> API
```

## 3. Components

| Component | Responsibility | Scales by |
| --- | --- | --- |
| React SPA | UI, wizard, calendar, editor, SSE client | CDN |
| FastAPI API | Auth, validation, ownership checks, CRUD, job creation, SSE relay, exports, billing webhooks | Stateless replicas |
| Redis | Celery broker, job progress pub/sub, rate-limit counters, cache | Managed instance |
| Celery workers | LLM chains, scraping, embeddings, image generation | More worker processes; separate queues |
| PostgreSQL + pgvector | All data, JSONB outputs, embeddings | Vertical, then read replica |
| Object storage | Logos, product images, AI creatives, exports | Managed |
| LLM providers | Text generation, embeddings | Fallback between providers |

Worker queues: `generation` (full campaigns), `interactive` (single-post regenerate, AI edit — low latency), `media` (images), `default` (scrape, embeddings, exports).

## 4. Request flow — generate a campaign

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant D as Postgres
  participant Q as Redis
  participant W as Worker
  participant L as LLM
  B->>A: POST /campaigns/{id}/generate
  A->>D: check owner + credits, create job
  A->>Q: enqueue generate_campaign(job_id)
  A-->>B: 202 {job_id}
  B->>A: GET /jobs/{id}/stream (SSE)
  A->>Q: subscribe job:{id}
  W->>Q: take job
  W->>L: strategy → calendar → 15 posts (parallel) → adapt → score
  W->>D: save each step
  W->>Q: publish progress
  Q-->>A: progress events
  A-->>B: SSE progress / partial / done
```

## 5. AI generation chain

| Step | Input | Output schema | Model tier |
| --- | --- | --- | --- |
| Context build | brand, persona, product, objective, dates, festivals, RAG examples | `CampaignContext` | — |
| Strategy | context | `CampaignStrategy` | strong |
| Calendar | context + strategy | `list[CalendarSlot]` (15) | fast |
| Post content | slot + context | `PostContent` | strong, 5 parallel |
| Platform adapt | post + platform rules | `PlatformVariant` | fast |
| Validate / repair | any output | same schema | fast |
| Score | post | `QualityScore` | rules + fast judge |

Principles: small typed steps, versioned prompts, validate in code, save after each step, retry → fallback → partial save.

## 6. Data ownership model

- `users` is the root. `brands`, `campaigns`, `assets`, `generation_jobs`, `templates`, `subscriptions`, `audit_logs` carry `user_id`.
- Child tables (`personas`, `products`, `calendar_posts`, `post_contents`…) are reached through their parent.
- One FastAPI dependency gives `current_user`; repositories always filter by it. Cross-user access returns 404.
- Plans limit brands, campaigns/month and credits.

## 7. Non-functional targets

| Area | Target |
| --- | --- |
| Full campaign generation | p95 < 90 s |
| Single post regenerate | p95 < 10 s |
| API (non-AI) latency | p95 < 300 ms |
| Availability | 99.5% |
| Failed generations | < 2% |
| LLM cost per campaign | < ₹15 |
| RPO / RTO | 24 h / 4 h (daily backups + PITR) |

## 8. Security

- JWT access (15 min) + rotating refresh cookie; Argon2id; Google OAuth
- Per-user and per-IP rate limits; credit checks before enqueue
- SSRF-safe scraper; prompt-injection fencing of scraped text
- Presigned, expiring storage URLs; upload type/size checks
- Secrets in a secret manager; LLM keys server-side only
- Webhook signature verification; audit logs for sensitive actions
- DPDP Act: consent, privacy policy, account deletion

## 9. Observability

- Logs: JSON, with `request_id`, `user_id`, `job_id`
- Errors: Sentry (API, workers, frontend)
- LLM: Langfuse traces (prompt version, tokens, cost, latency)
- Metrics/alerts: job success rate, p95 generation time, queue depth, cost/day, 5xx rate
- Product: PostHog funnels (signup → brand → campaign → export)

## 10. Deployment

```mermaid
flowchart LR
  GH[GitHub] -->|Actions: lint, test, evals, build| REG[Container registry]
  REG --> STG[Staging]
  STG -->|manual approve| PROD[Production]
```

| Option | Frontend | API + workers | DB | Redis | Storage |
| --- | --- | --- | --- | --- | --- |
| A — simple (launch) | Vercel | Railway / Render | Neon or Supabase | Upstash | Cloudflare R2 |
| B — scale | S3 + CloudFront | ECS Fargate | RDS Postgres | ElastiCache | S3 |

Local: `docker compose up` runs api, worker, postgres, redis, minio.

## 11. Scaling path

1. More API replicas and worker processes (no code change).
2. Split worker queues onto separate machines; raise LLM concurrency per provider limit.
3. Postgres read replica for dashboards/exports; partition `generation_jobs` by month.
4. Extract the AI worker into its own service only if deploy cadence or scaling needs diverge.

## 12. Key decisions (ADR summary)

| Decision | Chosen | Why | Rejected |
| --- | --- | --- | --- |
| Tenancy | Single-user accounts (`user_id`) | Simpler; matches target users | Workspaces / multi-tenant orgs |
| Architecture | Modular monolith + workers | Fast to build, easy to split later | Microservices |
| Vector store | pgvector | One database | Pinecone / Qdrant |
| Async jobs | Celery + Redis | Mature retries, queues | Running LLM calls in requests |
| Realtime | SSE | One-way progress, simple | WebSockets |
| LLM output | Structured JSON + Pydantic | Reliable, editable, storable | Free text parsing |
| Payments | Razorpay | India-first | Stripe (later for global) |
