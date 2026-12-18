# Known limitations: Plane on Vercel + Supabase

Each item says what does not work the same as the Docker deployment, the exact technical reason, and the smallest way to close the gap. Nothing here was removed from the code: the Docker deployment still has every feature, and the Vercel + Supabase deployment can get each one back by adding the piece named.

## 1. Real-time page co-editing (blocker for "Vercel + Supabase only")

**What you lose:** two people editing the same _page_ at the same moment do not see each other's changes live. Everything else about pages works: create, edit, format, embed, version history, sharing, archiving. Work items, comments, kanban and notifications are not affected; they never used the live server.

**What happens instead:** with `VITE_LIVE_ENABLED=0` the editor never opens a WebSocket. It loads the page through the API, and saves every 10 seconds, on Ctrl/Cmd+S, and when the tab is hidden. Each save first fetches the latest stored version and merges it into the local document (Yjs CRDT merge), so concurrent edits from two people are merged, not overwritten; each person sees the other's changes after their next save (about 10 s), not keystroke by keystroke. Unsaved edits also stay in the browser's IndexedDB.

**Why it cannot run on Vercel or Supabase:** `apps/live` is a Hocuspocus (Yjs) server. It keeps every open document in memory, holds a long-lived WebSocket per editor, merges updates as they arrive, and writes the merged document back to the API.

- Vercel Functions: WebSocket support is beta, each connection ends at the function's maximum duration (300 s on Hobby), and separate instances share no memory, so two editors connected to different instances would never see each other.
- Supabase Realtime: a message relay (Broadcast/Presence/Postgres Changes). It does not merge Yjs documents, hold document state or persist it.
- Supabase Edge Functions: request/response with short wall-clock limits; not a long-lived server.

**Smallest ways to get it back:**
| Option | Effort | Cost |
|---|---|---|
| A. Run `apps/live` unchanged as one small always-on container on any host (Render, Railway, Fly.io, a small VM), with Redis optional for one instance. Set `VITE_LIVE_BASE_URL`, `LIVE_BASE_URL`, `LIVE_SERVER_SECRET_KEY`. | Configuration only | One extra service: needs your approval (free tiers exist but sleep when idle) |
| B. Write a Yjs provider on Supabase Realtime Broadcast: clients exchange Yjs updates over a private channel, Django mints short-lived Realtime JWTs after checking page access, RLS on `realtime.messages` limits channels to members, and saves use optimistic concurrency. | Large (custom provider replacing `HocuspocusProvider` in 9 files, auth, tests) | None beyond Supabase |

## 2. Background jobs run within seconds, not instantly

Celery workers pick up a job within milliseconds. Here a job is run when the API's task runner is called: by a database trigger right after a job that is due now is queued (throttled to one call per 2 seconds; measured 2.5 s from insert to finished on Supabase PG17), and by a check that Supabase Cron runs every 30 seconds inside the database, which calls the runner only when a job is due (delayed, retried or abandoned jobs). Expect 1–30 s for activity logs, notifications, emails, webhooks and exports.

- **Time limits:** Celery killed some tasks after a time limit (`webhook_send_task` 120 s, link-title crawl 30 s). Here the limit is the Vercel function's `maxDuration` (300 s). Both tasks' HTTP calls carry their own per-read timeouts (30 s and 1 s), but an endpoint that keeps sending bytes slowly can now hold a runner for up to 300 s instead of 120 s.
- **At-least-once:** a runner that is killed mid-job (function timeout) leaves the job to be retried after its lease (15 min), up to 3 times. This matches Celery with late acknowledgement. Email sending keeps its existing duplicate-send lock.
- **Large exports:** exports of very large workspaces must finish within 300 s (800 s on Vercel Pro).
- **Cost:** every runner call is one function invocation. An idle queue makes none (the 30-second check runs in the database; tested: 0 HTTP calls over 95 s idle). Calls happen when work is queued, at most one per 2 s, plus the scheduled jobs in `003` (about 600 a day, most of them the two five-minute jobs). After failed calls the check backs off (30 s up to 5 minutes between calls); newly queued jobs still call at once.
- **Monitoring:** `bin/production_db.py health` (or `select * from plane.plane_task_queue_health();`) reports backlog, abandoned and failed jobs, failed runner calls and failed cron runs; exit code 1 on failure. Nothing alerts on its own: run it from a scheduled job of your choice if you want notifications.
- **pg_net visibility:** on Supabase, pg_net's request and response tables are readable by every database role (granted to PUBLIC by `supabase_admin`; the project's `postgres` cannot revoke it). Plane therefore never sends a reusable secret through pg_net: each call carries a single-use token valid for 10 minutes. Someone who reads one could at most trigger a run of already-queued jobs.

## 3. Storage

- **Upload protocol:** Supabase Storage's S3 API has no POST policies, so uploads use presigned **PUT** (`STORAGE_UPLOAD_METHOD=put`). The signature covers the exact size and type the client declared (capped at `FILE_SIZE_LIMIT`), and the bucket's file size limit is a second cap. Verified end to end against the production Supabase project (`bin/production_db.py storage`): signed PUT, wrong-size upload refused, metadata, signed download, delete. Supabase's S3 API needs the batch-delete body labelled `application/xml`; `plane/settings/storage.py` does that for every endpoint.
- **CORS:** Supabase's S3 API has no bucket CORS settings; it answers every origin (`Access-Control-Allow-Origin: *`, preflight for `PUT` with `Content-Type` allowed; checked against the production project). If that ever changes and an upload fails with a CORS error, the smallest fix is an upload proxy route on the API (not implemented, because Vercel's 4.5 MB request body limit would then cap uploads at 4.5 MB).
- **Public API clients:** `/api/v1/` upload endpoints return `upload_data.method = "PUT"` and `upload_data.headers` in PUT mode instead of a POST form. Integrations that upload files through the public API must send a PUT.
- **Existing files:** moving from MinIO/S3, copy the bucket with the same object keys (`aws s3 sync`); keys in the database do not change. Old absolute MinIO URLs stored in a few columns (avatars, workspace logos, project covers from very old versions) keep pointing at the old host until re-uploaded.

## 4. Rate limits behind Vercel's proxy

Throttles key on the client IP from `X-Forwarded-For` (`NUM_PROXIES`). Requests pass two Vercel hops (your domain's project, then the API project). If Vercel's external rewrite does not forward the original client address, every user shares one bucket and the anonymous limit (30/min) applies to everyone together. Check after deploying (DEPLOYMENT_GUIDE.md §8). Smallest fix if it does not: serve the API project on a subdomain of your domain (`api.plane.example.com`), set `VITE_API_BASE_URL` to it, `COOKIE_DOMAIN=.plane.example.com`, and add the origin to `CORS_ALLOWED_ORIGINS`, so browsers reach the API directly.

## 5. Cache in Postgres

`CACHE_BACKEND=database` stores Django's cache, rate-limit counters, sign-in codes and short-lived locks in the `plane_cache` table. Counters for sign-in and email-change codes are atomic (row lock). Each cached read/write is a database round trip (~1–5 ms in the same region) instead of a Redis call, and the response cache saves less than it did. Expired rows are deleted hourly. `manage.py clear_cache` empties the whole table, sign-in codes included; the Vercel build does not run it.

## 6. Authentication stays Plane's own

Supabase Auth is not used. Plane's sign-in (email/password, magic code, Google, GitHub, GitLab, Gitea), its database sessions, workspace and project roles, invitations and API tokens are unchanged. Replacing them would rewrite every authentication view and every permission check that is keyed on Plane's users and sessions, with a real risk of cross-workspace access bugs, for no functional gain. Supabase Auth could later be added as one more sign-in provider (OIDC-style, mapped to Plane's `accounts` table) without touching permissions.

## 7. Vercel plan limits that apply

| Limit             | Hobby       | Pro                      | Effect on Plane                                 |
| ----------------- | ----------- | ------------------------ | ----------------------------------------------- |
| Commercial use    | not allowed | allowed                  | Use Pro for a company                           |
| Function duration | 300 s       | 300 s default, 800 s max | Exports and imports must finish within it       |
| Request body      | 4.5 MB      | 4.5 MB                   | API requests only; files go straight to Storage |
| Python bundle     | 500 MB      | 500 MB                   | Plane's API is well under it                    |
| Vercel Cron       | daily only  | per minute               | Not used: Supabase Cron schedules the jobs      |

## 8. Things not ported

- **Server-side PDF export of pages** through the live server (`/convert-document`, `/pdf-export`): needs the live server. The web app's own export does not use it.
- **Images in duplicated pages and work items**: duplicating copies the embedded images and rewrites their IDs in the HTML, then asks the live server to rebuild the editor's binary document from that HTML. Without a live server (same as a Docker setup without `LIVE_URL`) the binary keeps pointing at the original images: the copy shows them as long as the originals exist.
- **Celery flower / RabbitMQ management UI**: use the `task_queue` table instead (see DEPLOYMENT_GUIDE.md §7).

## 9. Verified locally, not yet on the real platforms

No Vercel or Supabase account was available, so these were tested only with local stand-ins (details in [TEST_REPORT.md](TEST_REPORT.md)):

| What                                                     | Tested with                                                                                                                  | Open risk on the real platform                                                                              |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Supabase SQL (lockdown, pg_cron, pg_net, Vault, trigger) | Supabase's own Postgres image, as the non-superuser `postgres` role                                                          | Low: same image and role model                                                                              |
| Presigned PUT uploads                                    | Production Supabase Storage (server-side self-test, CORS preflight)                                                          | An upload from a real browser session after deploying                                                       |
| API on Vercel Python                                     | `bin/vercel_build.py` and the WSGI app run locally with Vercel's environment                                                 | Vercel's install of `pyproject.toml`/`uv.lock` dependencies and the `[tool.vercel]` entrypoint              |
| Frontend build                                           | `node deployments/vercel/build.mjs`, the Space function run standalone in Node 22, the route table checked with an evaluator | Vercel's pnpm install via Corepack (`ENABLE_EXPERIMENTAL_COREPACK=1`), external rewrites to the API project |
