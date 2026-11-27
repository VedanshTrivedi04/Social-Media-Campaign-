# Deploying: backend on Render, frontend on Vercel

This sets up a **test deployment** (`APP_ENV=staging`) on free plans, using Groq for AI and
Supabase for the database and file storage.

```
Browser ──> Vercel (React app) ── /api/* proxied ──> Render web service ──> Supabase Postgres
   └──────── file uploads/downloads (signed URLs) ───────> Supabase Storage      │
                                                         (API + worker) ──> Render Key Value
                                                                        └─> Groq
```

The browser only calls the Vercel domain for the API. This is required: the login cookie is
`SameSite=Lax`, so a browser would not send it from a `vercel.app` page directly to
`onrender.com`.

## Before you start

- Commit and push this repository to GitHub. Render and Vercel deploy what is on GitHub.
- Never commit `.env` files. They are git-ignored.

## 1. Supabase: database and storage

Use a project dedicated to this app: the migrations create tables such as `users` and
`campaigns` in the `public` schema.

1. **Database:** press **Connect** and copy the **Session pooler** string (port 5432). Put
   your database password into it. URL-encode special characters (`@` is `%40`, `#` is
   `%23`, `:` is `%3A`, `/` is `%2F`). Do not use the direct `db.<ref>.supabase.co` address:
   it is IPv6 by default.
2. **Bucket:** Storage → New bucket → name it `planner` and keep it **private**.
3. **S3 access keys:** open
   [Storage S3 settings](https://supabase.com/dashboard/project/_/storage/s3). Note the
   endpoint (`https://<ref>.storage.supabase.co/storage/v1/s3`) and region, then create an
   access key. These keys bypass row level security, so they belong only in Render.

Tables are created automatically when the backend first starts.

## 2. Render: backend

1. Dashboard → **New** → **Blueprint** → choose the repository. Render reads
   [render.yaml](render.yaml) and creates a free web service and a free Key Value instance
   in Singapore. If your Supabase project is far from there, change both `region` values
   in the file first.
2. Fill in the values it asks for. You do not know the Vercel address yet, so for the first
   three URL settings enter your best guess and correct them in step 4.

| Variable | Value |
| --- | --- |
| `FRONTEND_URL`, `CORS_ORIGINS` | `https://<your-app>.vercel.app` (no trailing slash) |
| `API_BASE_URL` | `https://<your-service>.onrender.com` |
| `EXTERNAL_DATABASE_URL` | the Session pooler string |
| `GROQ_API_KEY` | your Groq key |
| `S3_ENDPOINT`, `S3_REGION` | from the Supabase S3 settings |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | the key pair you created |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | leave blank to disable Google sign-in |

`JWT_SECRET` is generated for you, and `REDIS_URL` is wired to the Key Value instance.

3. Wait for the deploy, then copy the real service URL from the dashboard (Render may add a
   suffix to the name) and check it:

```bash
curl https://<your-service>.onrender.com/api/v1/health/ready
# {"status":"ok","checks":{"database":"ok","redis":"ok"}}
```

The first start runs the database migrations and creates the plans.

## 3. Vercel: frontend

1. **Add New** → **Project** → import the repository.
2. Set **Root Directory** to `frontend`. Leave the build settings alone;
   [frontend/vercel.mjs](frontend/vercel.mjs) provides them.
3. Add environment variables:

| Variable | Value |
| --- | --- |
| `BACKEND_URL` | `https://<your-service>.onrender.com`. **Required**; the build fails without it. |
| `VITE_API_URL` | **Do not set it.** The app must call its own domain. |
| `VITE_RAZORPAY_KEY_ID` | optional, only when billing is configured |
| `VITE_SENTRY_DSN`, `VITE_POSTHOG_KEY` | optional |

4. Deploy. If you later change `BACKEND_URL`, redeploy: it is read at build time.

## 4. Connect the two

In Render → your service → **Environment**, set `FRONTEND_URL` and `CORS_ORIGINS` to the
real Vercel production URL, and `API_BASE_URL` to the real Render URL. Save; Render
redeploys.

## 5. Test it

1. Open the Vercel URL and sign up.
2. **Verification email:** with `EMAIL_BACKEND=console` no email is sent. Open Render →
   **Logs**, find the line with `/verify?token=` and open that link.
3. Sign in, create a brand, then a campaign. **Start with one platform.**
4. While it generates, reload the page: you should stay signed in and progress should
   resume. This confirms the cookie and the proxy work.
5. Export CSV and PDF.
6. **Upload a logo.** This is the one thing that could not be tested without your accounts:
   the browser uploads straight to Supabase. If the browser console shows a CORS error,
   or the confirm step rejects the file, use Cloudflare R2 instead: set the `S3_*`
   variables to R2 values with `S3_REGION=auto`, and add a bucket CORS rule allowing `PUT`
   and `GET` from your Vercel URL with the `Content-Type` header.

## What to expect on the free plan

- **Sleeping:** the service sleeps after 15 minutes without incoming requests. The next
  request takes about a minute or more. If you close the tab during a generation, the
  service can sleep mid-job; the job is then marked failed and refunded, and generating
  again resumes it.
- **Memory is tight:** in a local simulation limited to 512 MB, the full flow peaked at
  428 MB. Keep `WORKER_CONCURRENCY=1`. If Render reports an out-of-memory restart, move to
  a paid instance.
- **Speed:** free instances have a small CPU share (0.1), slower than the simulation, which
  had 0.5. Groq's free limits also throttle generation. A full campaign is roughly 50 model
  calls and can take many minutes. A full campaign against live Groq has not been tested;
  only a one-brand, one-post eval has.
- **Key Value** is not persisted. A restart can drop queued jobs; they are refunded after
  60 minutes.
- **Voice samples** need an embeddings provider, which Groq does not offer. To enable them,
  add `OPENAI_API_KEY` and `OPENAI_EMBEDDING_MODEL`. Everything else works without it.
- **Preview deployments** on Vercel use the same backend and database as production.
- **Rate limits by IP** rely on the forwarded client address. Someone calling the
  `onrender.com` URL directly can fake that header and avoid the per-IP login limit.

## Before real users: switch to production

Free plans are not suited to production. Do all of the following.

1. **Separate worker.** Upgrade the web service, add a paid background worker with the same
   Docker image and environment, and remove `RUN_WORKER_IN_WEB`. Worker command:
   `celery -A app.workers.celery_app worker -Q generation,interactive,media,default -l info`.
   Add exactly one beat process:
   `celery -A app.workers.celery_app beat --schedule /tmp/celerybeat-schedule`.
2. **Real email.** Set `EMAIL_BACKEND=resend`, `RESEND_API_KEY` and an `EMAIL_FROM` on a
   verified domain. Console mode writes sign-in links to the logs, and free Render services
   cannot use SMTP ports.
3. **Billing.** Set every `RAZORPAY_*` variable and point the Razorpay webhook at
   `https://<your-app>.vercel.app/api/v1/billing/webhook`.
4. Set `APP_ENV=prod`. The app refuses to start and lists anything still missing. It also
   requires an embeddings model and its API key.
5. Fill `LLM_PRICING` so cost reporting is accurate, and run `make evals` against all 20
   brands.
6. For Google sign-in, set `GOOGLE_REDIRECT_URI` to
   `https://<your-app>.vercel.app/api/v1/auth/google/callback` and register the same URI in
   Google Cloud. It must be the Vercel domain.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Deploy log: `Refusing to start in staging: ...` | The message names the setting to fix. |
| Deploy log: connection or password error | Wrong pooler string, or the password is not URL-encoded. |
| Vercel build: `Set the BACKEND_URL environment variable` | Add `BACKEND_URL` and redeploy. |
| Signed out after every reload | `VITE_API_URL` is set on Vercel. Remove it and redeploy. |
| `ROUTER_EXTERNAL_TARGET_ERROR` | Render was waking up and exceeded Vercel's 120 s proxy limit. Retry. |
| Jobs fail with "The AI service could not complete this request" | Check the Render logs and your Groq limits. If the model rejects JSON schema, set `GROQ_STRUCTURED_MODE=json_object`. |
