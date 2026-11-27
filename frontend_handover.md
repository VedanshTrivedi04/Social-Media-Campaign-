# Frontend Handover — AI Marketing Campaign Planner

React SPA for a single-user SaaS. A user signs up, builds a Brand Kit, creates a campaign, watches it generate, then edits and exports it.

## 1. Stack

| Concern | Choice |
| --- | --- |
| Framework | React 18 + TypeScript + Vite (Next.js only if the marketing site needs SEO) |
| Styling | Tailwind CSS + shadcn/ui, lucide-react icons |
| Routing | React Router v6 |
| Server state | TanStack Query |
| Client state | Zustand (wizard, UI) |
| Forms | React Hook Form + Zod |
| API client | Generated from backend OpenAPI (`openapi-typescript` + `openapi-fetch`) |
| Drag and drop | dnd-kit |
| Charts | Recharts |
| Realtime | `EventSource` (SSE) |
| Tests | Vitest, React Testing Library, MSW, Playwright |
| Monitoring | Sentry, PostHog |

## 2. Folder structure

```
frontend/src/
├── api/
│   ├── schema.d.ts            # generated — never edit
│   ├── client.ts              # fetch wrapper, auth refresh, error mapping
│   └── queries/               # useBrands, useCampaign, useCalendar...
├── features/
│   ├── auth/
│   ├── brand-kit/             # wizard steps, autofill, voice samples
│   ├── campaign-wizard/       # objective, settings
│   ├── generation/            # progress screen, useJobStream
│   ├── strategy/
│   ├── calendar/              # grid, list, kanban
│   ├── post-editor/           # drawer, variants, AI edit, previews
│   ├── export/
│   └── billing/
├── components/
│   ├── ui/                    # shadcn
│   ├── previews/              # InstagramPreview, LinkedInPreview, XPreview...
│   └── layout/                # AppShell, Sidebar, Topbar, CreditsMeter
├── hooks/  stores/  lib/
├── routes.tsx
└── main.tsx
```

Rule: a feature owns its components, hooks and queries. `components/` is only for shared pieces.

## 3. Routes

| Path | Screen | Auth |
| --- | --- | --- |
| / , /pricing | Marketing, plans | public |
| /login, /signup, /forgot-password, /verify | Auth | public |
| /app | Dashboard: campaigns, credits, "New campaign" | ✓ |
| /app/brands , /app/brands/new , /app/brands/:id | Brand list, Brand Kit wizard/editor | ✓ |
| /app/campaigns/new | Objective + settings wizard | ✓ |
| /app/campaigns/:id/generating | Live progress | ✓ |
| /app/campaigns/:id | Tabs: Strategy · Calendar · Posts · Export | ✓ |
| /app/assets | Images library | ✓ |
| /app/settings , /app/billing | Profile, plan, usage | ✓ |

## 4. Key flows

**Brand Kit wizard (4 steps):** Website URL → `POST /brands/autofill` → prefilled form → Audience/personas → Products → Tone sliders, colours, logo, voice samples → save. Persist draft in Zustand + localStorage (wrapped in try/catch).

**Campaign wizard:** objective cards (8) → start date, duration (15 fixed for MVP), budget ₹, platforms toggle, language (English / Hindi / Hinglish) → `POST /campaigns` → `POST /campaigns/{id}/generate` → navigate to generating screen. On `402 CREDITS_EXHAUSTED` show upgrade modal.

**Generating screen:** `useJobStream(jobId)` opens SSE; shows steps (Strategy → Calendar → Posts n/15 → Adapting → Scoring) and renders partial cards as they arrive. On `done` → redirect to campaign. On `error` → show retry + keep partial results. Reconnect with backoff; fall back to polling `/jobs/{id}` every 3 s if SSE fails.

**Calendar:** 15-day grid (3 rows × 5), each card shows platform icon, format, hook, status chip, score. Drag a card to another day → optimistic `PATCH /posts/{id}`; rollback on error. Toggle list/kanban. Filters: platform, status, pillar.

**Post editor drawer:** tabs per caption variant; CTA picker; hashtag chips; creative brief; script (reels); platform preview frames with live char counter (red when over limit); quality score breakdown; AI edit menu (Shorter, Longer, Funnier, More urgent, Translate → Hindi/Hinglish, Custom instruction) → job → replace content with undo; "Regenerate post"; status change.

**Export:** CSV, Excel, PDF, .ics buttons → download blob.

## 5. API and state conventions

- Access token in memory; refresh cookie is httpOnly. `client.ts` retries once after `401` via `/auth/refresh`, else logs out.
- Query keys: `['brands']`, `['brand', id]`, `['campaign', id]`, `['calendar', campaignId]`, `['me']`.
- After any job finishes, invalidate the affected keys.
- Map backend `error.code` to friendly toasts in `lib/errors.ts`.
- Never compute credits client-side; always read `/me`.

## 6. UI / UX rules

- Mobile-friendly down to 375 px; calendar becomes list on mobile.
- Every async action: loading state, success toast, error toast with retry.
- Empty states with one clear CTA (e.g. "Create your first brand").
- Skeletons, not spinners, for page loads.
- Accessibility: keyboard-reachable drag alternative ("Move to day…" menu), visible focus, labels on all inputs, contrast AA.
- Platform previews are a key demo feature — make them look close to the real apps (generic look, no brand logos copied).

## 7. Local setup

```bash
cd frontend
pnpm install
cp .env.example .env    # VITE_API_URL=http://localhost:8000
pnpm gen:api            # regenerate types from backend /openapi.json
pnpm dev
```

## 8. Testing

- Unit/component: Vitest + RTL, API mocked with MSW
- E2E (Playwright): signup → Brand Kit (autofill) → campaign → generation (mock SSE in CI) → edit post → export CSV
- Visual check of previews at 375 / 768 / 1280 px

## 9. Definition of done

Typed with generated API types · loading/empty/error states · responsive · keyboard accessible · test for main path · no console errors.

## 10. Open items

- Final design system (colours, type) — create in Figma first
- Whether landing page moves to Next.js for SEO
- Image generation UI (P2)
