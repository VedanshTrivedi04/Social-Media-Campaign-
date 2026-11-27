# CampaignCraft AI — Frontend

Production React 18 + TypeScript + Vite SPA for **AI Marketing Campaign Planner** (single-user subscription SaaS).

## Setup

```bash
cd frontend
pnpm install
cp .env.example .env
pnpm gen:api
pnpm dev
```

## Scripts

- `pnpm dev` — Start Vite dev server
- `pnpm build` — Type-check and build production bundle
- `pnpm preview` — Preview production build
- `pnpm gen:api` — Generate `src/api/schema.d.ts` from `{VITE_API_URL}/openapi.json` (falls back to `openapi.json` when backend is offline)
- `pnpm lint` — ESLint (`typescript-eslint`, `react-hooks`, `jsx-a11y`, zero warnings)
- `pnpm typecheck` — `tsc --noEmit`
- `pnpm test` — Vitest + React Testing Library + MSW
- `pnpm test:coverage` — Unit/component coverage report
- `pnpm test:e2e` — Playwright E2E + `@axe-core/playwright` accessibility checks
- `pnpm format` — Prettier formatting

## Folder Structure

- `src/api/` — Generated `schema.d.ts`, `openapi-fetch` client with single-flight 401 refresh, error mapping, and TanStack Query hooks
- `src/app/` — `App.tsx`, `providers.tsx`, `router.tsx` (lazy routes)
- `src/components/ui/` — Customised shadcn/ui Radix primitives
- `src/components/common/` — Shared components (`ScoreRing`, `PlatformIcon`, `ColorPicker`, `FileDropzone`, `Stepper`, `ConfirmDialog`, `CommandPalette`, `UpgradeModal`, etc.)
- `src/components/previews/` — 8 generic platform preview frames
- `src/components/layout/` — `AppShell`, `Sidebar`, `Topbar`, `MobileNav`, `UserMenu`
- `src/features/` — Feature-owned pages (`auth`, `dashboard`, `brand-kit`, `campaign-wizard`, `generation`, `strategy`, `calendar`, `post-editor`, `assets`, `settings`, `billing`, `marketing`, `dev`)
- `src/hooks/` — `useJobStream` (SSE + backoff + polling fallback), `useDebounce`, `useMediaQuery`, `useUnsavedChangesPrompt`
- `src/stores/` — `authStore` (in-memory token), `wizardStore`, `uiStore`
- `src/lib/` — `format.ts` (`₹` en-IN, IST dates/times), `platform.ts`, `storage.ts`, `analytics.ts`, `sentry.ts`

## Design Tokens

Light-theme HSL CSS variables live in `src/styles/globals.css` and are mapped in `tailwind.config.ts`. Visit `/dev/ui` in development mode to inspect all tokens and components.

## Adding a Feature, Route, or Platform Preview

1. **Feature**: Create `src/features/<name>/` and register a lazy route in `src/app/router.tsx`.
2. **Platform Preview**: Add platform metadata in `src/lib/platform.ts` and a branch in `src/components/previews/PlatformPreviews.tsx`.

## Decisions

- **OpenAPI offline fallback**: `scripts/gen-api.mjs` fetches `{VITE_API_URL}/openapi.json` when the FastAPI server is running and falls back to `frontend/openapi.json` (generated from `backend/app/schemas/api/`) in offline/CI environments.
- **Single-user tenancy**: No workspaces, teams, roles, or org switcher exist anywhere in the UI.
- **AI-edit custom instruction**: Uses the backend `AiEditRequest` schema (`action` + `custom_instruction`).

## Backend requests

- `backend/app/main.py` and `backend/app/api/v1/*.py` routers are not yet wired in the backend directory; once wired, run `pnpm gen:api` against the live FastAPI `/openapi.json` to verify 1:1 path alignment.
- Confirm `GET /api/v1/campaigns/{id}/strategy` returns `200` (or `404` when not yet generated) and `POST /api/v1/jobs/{id}/cancel` returns `JobResponse`.
