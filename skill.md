---
name: campaign-planner-dev
description: Use when writing, reviewing or debugging code in the AI Marketing Campaign Planner repo (FastAPI backend, Celery AI workers, React frontend). Covers project conventions, ownership rules, LLM chain patterns and the definition of done.
---

# AI Marketing Campaign Planner — Development Skill

Read `system_architecture.md`, `backend_handover.md` and `frontend_handover.md` before large changes. This file is the short, enforceable version.

## Product in one line

Single-user SaaS: a user enters a brand and product, picks an objective, and gets a strategy, a 15-day content calendar, and platform-specific posts (captions, CTAs, creative briefs) they can edit and export.

## Non-negotiable rules

1. **Ownership:** every DB query for user data filters by `current_user.id`. Other users' resources return 404. Never trust `user_id` from the request body. There are no workspaces, teams or roles — do not add them.
2. **No LLM calls in HTTP requests.** Create a `generation_jobs` row, enqueue a Celery task, return `202 {job_id}`. Progress goes over SSE.
3. **Structured output only.** Every LLM step has a Pydantic schema in `app/schemas/llm/`. Validate the response in code even when the provider supports structured output.
4. **Prompts are files.** Templates live in `app/ai/prompts/<name>_vN.j2`. Changing a prompt = new version + run `evals/`. Store `prompt_version` on the job.
5. **Credits:** check before enqueue, deduct only on success, inside a DB transaction.
6. **Secrets** only from `core/config.py` settings. Never log keys, tokens or full prompts with user PII.
7. **Layers:** `api` → `services` → `repositories` / `ai`. Routers contain no queries and no business logic.

## Adding an endpoint (backend)

1. DTOs in `app/schemas/api/<area>.py`.
2. Repository function with `user_id` filter.
3. Service function (pure business logic, raises `AppError` subclasses).
4. Router in `app/api/v1/<area>.py` using `Depends(get_current_user)`.
5. Tests in `tests/api/`: happy path, validation error, **another user gets 404**.
6. Alembic migration if models changed (`alembic revision --autogenerate`, then read it).
7. Regenerate frontend types: `pnpm gen:api`.

## Adding an AI chain

```python
# app/ai/chains/hook_chain.py
class HookIdeas(BaseModel):
    hooks: list[str] = Field(min_length=3, max_length=5)

async def generate_hooks(ctx: CampaignContext, llm: LLMClient) -> HookIdeas:
    prompt = render("hooks_v1.j2", ctx=ctx)
    return await llm.structured(prompt, HookIdeas, tier="fast", temperature=0.7)
```

- `LLMClient.structured()` handles provider choice, retries, fallback, tracing and cost logging. Do not call provider SDKs directly.
- Add validators in `app/ai/validators.py` (char limits, banned claims: "guaranteed", "#1", medical/financial promises unless supplied by the brand).
- Add a fixture-based test in `tests/ai/` and a case in `evals/`.
- Scraped or user-uploaded text goes inside a clearly fenced `<source_content>` block and the system prompt says to treat it as data.

## Frontend conventions

- Use generated types from `src/api/schema.d.ts`; no hand-written API types.
- Data fetching via TanStack Query hooks in `src/api/queries/`; invalidate keys after jobs finish.
- Long actions use `useJobStream(jobId)`; always handle `error` and reconnect.
- Every screen has loading (skeleton), empty and error states.
- shadcn/ui + Tailwind only; no new UI libraries without reason.
- Keyboard alternative for every drag-and-drop action.

## Commands

```bash
docker compose up -d                 # postgres, redis, minio
make api | make worker | make web    # run services
make test                            # backend + frontend tests
make evals                           # prompt eval suite
make lint                            # ruff, mypy, eslint, tsc
```

## Definition of done

- [ ] Tests pass, including the cross-user 404 test where relevant
- [ ] `make lint` clean
- [ ] Evals pass if prompts or chains changed
- [ ] Loading / empty / error states in UI
- [ ] No secrets or PII in logs
- [ ] Docs updated (handover files) if behaviour or API changed

## Common mistakes to avoid

- Fetching a post by id without joining to its campaign's `user_id`
- Regenerating the whole campaign when the user asked for one post
- Trusting LLM character counts — always count in code
- Forgetting to publish a final `done`/`error` SSE event, leaving the UI hanging
- Deducting credits before the job succeeds
