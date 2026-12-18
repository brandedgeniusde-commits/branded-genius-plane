# Migration plan: Plane on GitHub + Vercel + Supabase

Branch: `feat/vercel-supabase` (from `preview` @ 4883554, Plane 1.5.2 line).
Status of each item is tracked in [TEST_REPORT.md](TEST_REPORT.md) and [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

Design rule for every change: **the existing Docker/self-hosted deployment keeps working unchanged.** All new behaviour is opt-in through environment variables, so the same code runs on Docker (Redis, RabbitMQ, MinIO, live server) and on Vercel + Supabase.

---

## 1. Audit summary (what Plane needs at runtime)

| Component         | Path                                                                 | Today                                                                                                                                                                                                               | Serverless fit                                                                                                                                  |
| ----------------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Web app           | `apps/web`                                                           | React Router 7, `ssr: false`, static build → `build/client`                                                                                                                                                         | ✅ static on Vercel                                                                                                                             |
| Admin (God mode)  | `apps/admin`                                                         | React Router 7, `ssr: false`, Vite `base: /god-mode/`                                                                                                                                                               | ✅ static on Vercel                                                                                                                             |
| Public boards     | `apps/space`                                                         | React Router 8, **`ssr: true`**, `react-router-serve`, basename `/spaces`                                                                                                                                           | ✅ as a Node.js function (`@vercel/react-router` only supports React Router 7, so the server build is bundled into a Build Output API function) |
| API               | `apps/api`                                                           | Django 5.2 + DRF, gunicorn/uvicorn, Python 3.12                                                                                                                                                                     | ✅ as a Vercel Python Function, after the fixes below                                                                                           |
| Background worker | Celery 5.5 `worker`                                                  | 45 tasks, 166 `.delay()` call sites in 52 files; no results read, no chains/groups; 2 `apply_async(countdown=…)`                                                                                                    | ❌ long-running → replaced (§3.2)                                                                                                               |
| Scheduler         | Celery `beat` + `django_celery_beat`                                 | 13 schedule entries (2 × 5 min, 1 × 6 h, 10 daily)                                                                                                                                                                  | ❌ → Supabase Cron (§3.3)                                                                                                                       |
| Broker            | RabbitMQ 3.13                                                        | Celery only; no direct kombu/AMQP use                                                                                                                                                                               | ❌ → Postgres queue table                                                                                                                       |
| Cache / KV        | Redis (Valkey)                                                       | Django cache (django-redis), DRF throttles, `cache_response`/`invalidate_cache` (uses `delete_pattern`), magic-code OTP (Lua `INCR`+`EXPIRE`, `TTL`), email-change counters, 2 task-to-task keys + an `SET NX` lock | ❌ → Postgres (§3.4)                                                                                                                            |
| Sessions          | `sessions` table                                                     | DB-backed custom session engine                                                                                                                                                                                     | ✅ unchanged                                                                                                                                    |
| Real-time editing | `apps/live` (Hocuspocus 3.4, Yjs, Express, WebSocket)                | Project **pages** only; Redis mandatory; auth via session cookie                                                                                                                                                    | ❌ blocker (§5)                                                                                                                                 |
| File storage      | MinIO, S3 presigned **POST** policy uploads, presigned GET downloads | 9 upload endpoints, 1 shared FormData helper, 2 upload services                                                                                                                                                     | ⚠️ Supabase Storage has no POST-policy or bucket-CORS API → switch to presigned **PUT** (§4)                                                    |
| Database          | Postgres 15                                                          | 96 Plane tables, 125 + 6 migrations, no extensions, advisory xact locks, `select_for_update`, 5 `.iterator()` (cleanup tasks only)                                                                                  | ✅ Supabase                                                                                                                                     |

Facts that forced code changes (file:line from the audit):

- `plane/celery.py:22` connects to Redis **at import time** (unused variable) → the API cannot import without Redis.
- `plane/settings/production.py:25-27,46-59` create `plane/logs/` and open a rotating log file at import → crashes on a read-only filesystem.
- `plane/settings/common.py:225-226` sets both WSGI and ASGI; Vercel prefers ASGI, and `plane/asgi.py:10` reads settings before setting `DJANGO_SETTINGS_MODULE` → use WSGI entrypoint explicitly.
- No `CONN_MAX_AGE`, pool or pooler-safe options → add them for Supabase's pooler.
- `bgtasks/exporter_expired_task.py:36-43` ignores `AWS_S3_ENDPOINT_URL` (would call AWS instead of Supabase) → bug fix.
- `utils/cache.py:67-71` uses django-redis-only `delete_pattern`.
- `authentication/provider/credentials/magic_code.py` and `app/views/user/base.py` need **atomic** fixed-window counters with TTL (brute-force limits on 8-digit codes); Django's `DatabaseCache.incr` is not atomic and resets the TTL.
- `api/rate_limit.py` stores the **raw API key** in the cache key.

---

## 2. Target architecture

```
                         Vercel project "plane"  (your domain, e.g. plane.example.com)
 browser ──HTTPS──►  static web SPA (/)  +  static admin SPA (/god-mode/)
                     /spaces/*  → Node.js function (public boards, React Router SSR)
                     /api/*  /auth/*  /static/*  ──proxy──►  Vercel project "plane-api" (Django, Python Function)
                                                                   │
                                     ┌─────────────────────────────┼───────────────────────────┐
                                     ▼                             ▼                           ▼
                            Supabase Postgres              Supabase Storage (S3 API)     SMTP provider
                            - Plane tables                 - private bucket "uploads"
                            - task_queue (jobs)            - presigned PUT / GET
                            - cache table + kv table
                            - pg_cron  ──pg_net──► POST /api/internal/tasks/run/ (on enqueue; 30 s check, only when due)
```

Why one public domain with proxy routes: Plane authenticates with an HttpOnly session cookie. Serving web, admin, API and boards from one origin (exactly like the Docker Caddy proxy does) keeps cookies first-party, needs no `COOKIE_DOMAIN`, no cross-site cookie settings, and works on `*.vercel.app` preview URLs. The proxy targets come from environment variables at build time, so Preview and Production deployments point at different API/Space projects and different Supabase projects.

---

## 3. Backend replacements

### 3.1 Django on Vercel Functions (Phase 3)

| Change          | Detail                                                                                                                                                         |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Entrypoint      | `[tool.vercel] entrypoint = "plane.wsgi:application"` in `apps/api/pyproject.toml`                                                                             |
| Logging         | file handler only when `PLANE_LOG_TO_FILE=1` (default on in Docker images, off on Vercel via `VERCEL=1`)                                                       |
| Redis at import | removed from `plane/celery.py`                                                                                                                                 |
| DB driver       | `psycopg[binary]` added for environments without libpq (Vercel); Docker still prefers `psycopg-c`                                                              |
| Build step      | `bin/vercel_build.py`: `migrate` (opt-in `PLANE_MIGRATE_ON_BUILD=1`), `createcachetable`, `register_instance`, `configure_instance`                            |
| Static          | `collectstatic` run by Vercel, served from CDN at `/static/`                                                                                                   |
| Limits          | function `maxDuration` 300 s (Hobby max); request body 4.5 MB (Vercel) → `FILE_SIZE_LIMIT` uploads are unaffected because files go browser → Supabase directly |

### 3.2 Celery + RabbitMQ → Postgres task queue (Phase 3)

Celery stays as the **task definition library** (`@shared_task`, `bind`, `autoretry_for`, `retry_backoff`, `max_retries`) so the 45 tasks and 166 call sites are untouched. Only the transport changes, selected by `TASK_QUEUE_BACKEND`:

| `TASK_QUEUE_BACKEND` | Behaviour                                                                                                                                                    |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `celery` (default)   | Unchanged: publish to RabbitMQ, Celery worker/beat                                                                                                           |
| `database`           | `apply_async`/`delay` insert a row in `task_queue` (inside the caller's transaction, if any → no job for a rolled-back transaction). A runner executes jobs. |

Runner: `POST /api/internal/tasks/run/` (header `X-Plane-Task-Secret`, constant-time compared) and `python manage.py run_task_queue` (for Docker/CLI).

- Claims jobs with `SELECT … FOR UPDATE SKIP LOCKED` + a lease (`locked_until`), so concurrent runners never run the same job.
- Runs each job with Celery's request context (`retries`, `id`), so `self.request.retries` and Celery's own `retry()`/`autoretry_for`/`retry_backoff`/`max_retries` behave as on a worker: a retry re-enqueues a new row with the computed countdown.
- Job raises → marked `failed` with the traceback (Celery default: no retry unless the task asks for it).
- Runner dies mid-job (timeout) → lease expires → job reclaimed, up to `TASK_QUEUE_MAX_ATTEMPTS` (default 3), then `failed`. **Delivery is at-least-once**, the same guarantee as Celery with `acks_late`; tasks that send mail keep their existing idempotency lock.
- Time budget per invocation (`TASK_QUEUE_RUN_SECONDS`, default 50 s) so it stays far below `maxDuration`; lease (`TASK_QUEUE_LEASE_SECONDS`, default 900 s) longer than any function run.
- Finished rows are deleted after `TASK_QUEUE_RETENTION_DAYS` (default 7) by a scheduled cleanup.

Triggering on Supabase: an `AFTER INSERT` statement trigger calls the runner through `pg_net` when a job that is due now is queued (throttled to one call per 2 s, never blocking the inserting transaction). A pg_cron check every 30 s runs inside the database and calls the runner only when a job is due (delayed, retried or with an expired lease), so an idle queue makes no HTTP calls; after failures it backs off up to 5 minutes. Each call carries a one-time token (SHA-256 hash stored, 10-minute expiry, consumed by the API), because pg_net's request table is readable by every role on Supabase. Only the runner URL is in Supabase Vault. SQL: `supabase/sql/002_plane_task_queue.sql`; monitoring: `plane.plane_task_queue_health()`.

Why a Django table and not Supabase Queues (pgmq): pgmq is a Postgres table with visibility timeouts; the Django table gives the same semantics (lease = visibility timeout, `SKIP LOCKED`), works on any Postgres (local tests, Docker, Supabase), and is managed by Django migrations. Nothing in the design prevents swapping the storage for pgmq later.

### 3.3 Celery beat → Supabase Cron (Phase 3)

`python manage.py export_supabase_sql` turns `app.conf.beat_schedule` (single source of truth) into `cron.schedule(...)` statements that **enqueue** the job (`insert into task_queue …`), written to `supabase/sql/003_plane_task_schedule.sql`; `manage.py supabase_setup` (run by the API build) applies the same SQL. Beat runs `delete_old_s3_link` twice a day (01:30 and 03:45); both entries are kept, as the job is idempotent.

### 3.4 Redis → Postgres (Phase 3)

Selected by `CACHE_BACKEND` (`redis` default, `database`).
| Redis use | Replacement in `database` mode | Equivalence |
|---|---|---|
| Django cache, `cache_response`, DRF throttles | `django.core.cache.backends.db.DatabaseCache` (`plane_cache` table, large `MAX_ENTRIES`) | Same API; throttles were already non-atomic get/set on Redis |
| `delete_pattern` | SQL `DELETE … WHERE cache_key LIKE` (glob translated, `%`/`_` escaped) | Same result |
| Keys > 250 chars (query strings) | readable prefix + SHA-256 suffix | Pattern deletes still match path prefixes |
| Magic-code OTP counters (Lua `INCR`+`EXPIRE`), `TTL`, `EXISTS` | `redis_instance()` returns `plane.utils.db_redis.DatabaseRedis`, a client with the same methods and return types backed by the cache table; the counter script becomes an atomic row-locked increment that sets the expiry once | Same limits, still atomic; callers unchanged |
| Email-change counters (`cache.add` + `cache.incr`) | `PlaneDatabaseCache.incr`: row-locked, keeps the expiry (Django's default resets it) | Same |
| Task-to-task keys + `SET NX EX` lock | same client (`set(nx=True)` = `cache.add`) | Same |

---

## 4. Storage: MinIO → Supabase Storage (Phase 5)

- `STORAGE_UPLOAD_METHOD=post` (default, unchanged contract) or `put`.
- `put`: the 9 upload endpoints return `upload_data = {url, method: "PUT", headers: {"Content-Type": …}, fields: {}}`; the signature binds bucket, key, Content-Type **and Content-Length** (the declared size, capped at `FILE_SIZE_LIMIT`), so the POST policy's size and type limits still hold.
- Frontend: one shared upload function handles both shapes (POST form for MinIO/S3, raw PUT for Supabase) in `apps/web` and `packages/services`.
- Second size cap: the bucket's file size limit (= `FILE_SIZE_LIMIT`).
- Path-style addressing + region for Supabase's S3 endpoint; bucket is **private**; downloads stay presigned GET redirects (no public bucket policy).
- Bug fix: export cleanup task now uses the configured endpoint.
- `/api/v1` clients: contract unchanged in `post` mode; in `put` mode the response adds `method`/`headers` (documented as a breaking change for external API clients that upload files).
- Data move: DEPLOYMENT_GUIDE.md gives an `aws s3 sync` copy keeping keys identical.

## 5. Real-time collaboration (Phase 6) — **blocker**

`apps/live` is a stateful WebSocket server (Hocuspocus/Yjs). Vercel Functions WebSockets are beta, cut connections at the function's max duration and do not share state between instances; Supabase Realtime is a message bus, not a Yjs sync/persistence server. Only **project pages** use it; work items, comments, notifications do not (they use REST + SWR refresh).

| Option                                                                   | Work                                                                                                          | Result                                                                                                                                                                                                                                                                                             |
| ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **A. REST mode (implemented)** — `VITE_LIVE_ENABLED=0`                   | small                                                                                                         | No WebSocket is opened; pages are fully editable and saved through the existing REST fallback (fetch → CRDT merge → save) every 10 s, on Ctrl/Cmd+S and when the tab is hidden; the sync badge is not shown as an error. **No live co-editing**: concurrent editors converge on each save (~10 s). |
| B. Supabase Realtime Broadcast Yjs provider                              | large: custom provider, Django-minted Realtime JWTs, RLS on `realtime.messages`, optimistic-concurrency saves | Live co-editing on Supabase only. Proposed as a follow-up; not implemented.                                                                                                                                                                                                                        |
| C. Run `apps/live` unchanged on one small always-on container (any host) | none in code (already supported: set `VITE_LIVE_BASE_URL`)                                                    | Full live co-editing; needs one non-Vercel/Supabase service → requires approval.                                                                                                                                                                                                                   |

## 6. Authentication (Phase 4)

Plane auth is kept as is (email/password, magic code, Google/GitHub/GitLab/Gitea OAuth, DB sessions, workspace/project roles 20/15/5). Supabase Auth was evaluated and **not** adopted: Plane's permission checks, invitations, God-mode admin, API tokens and Space sessions are all keyed on Plane's `users`/`sessions` tables; swapping the identity provider would touch every authentication view and risks cross-workspace access bugs. A future integration path (Supabase Auth as an OIDC-style provider mapped to `accounts`) is described in KNOWN_LIMITATIONS.md.

## 7. Database (Phase 2)

- `DATABASE_URL` (Supabase pooler) with `sslmode=require`.
- `DATABASE_POOL_MODE=transaction` (Supabase port 6543, recommended for serverless) → `prepare_threshold=None`, `DISABLE_SERVER_SIDE_CURSORS=True`, `CONN_MAX_AGE=0`. `session` (port 5432) → `CONN_MAX_AGE` configurable with health checks.
- Separate roles: `plane_app` at runtime (`DB_*`), `plane_migrator` only for schema changes (`MIGRATION_DB_*` / `MIGRATION_DATABASE_URL`, switched in by `manage.py` for migration commands); tables in schema `DB_SCHEMA=plane`. Connection strings are built from parts with URL-encoded passwords (`plane/utils/database_url.py`).
- `supabase/sql/001_plane_lockdown.sql` and `manage.py supabase_lockdown`: revoke `anon`/`authenticated` on objects the migration role owns and on the `plane` schema; never touches other schemas' tables. Deny-all RLS only in `public` single-role setups.
- Migration and rollback runbook in DEPLOYMENT_GUIDE.md (pg_dump → pg_restore; never `flush`/`reset`).

## 8. Vercel (Phase 7)

| Project   | Root                                                            | Build                                                                                                                        | Output                                 |
| --------- | --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| plane     | repo root (`vercel.json` → `deployments/vercel/build.mjs`)      | builds `web`, `admin`, `space`; bundles Space's server build with Vite; writes `.vercel/output` with env-driven proxy routes | static + one Node.js function + routes |
| plane-api | `apps/api` (`vercel.json`, `[tool.vercel]` in `pyproject.toml`) | Vercel Python (Django, WSGI) + `bin/vercel_build.py`                                                                         | Python Function                        |

Environments: Vercel Production ↔ Supabase production project; Vercel Preview ↔ a separate Supabase project (or branch). Each env var is scoped per environment in Vercel.

## 9. Implementation phases and validation

| Phase      | Validation                                                                                                                  |
| ---------- | --------------------------------------------------------------------------------------------------------------------------- |
| 1 Audit    | this document                                                                                                               |
| 2 Database | settings unit tests; lockdown SQL reviewed; migration generated with `makemigrations`                                       |
| 3 Backend  | unit tests: queue enqueue/claim/retry/lease, schedule export, cache pattern delete, KV atomic counters; existing test suite |
| 4 Auth     | existing authentication contract tests with `CACHE_BACKEND=database`                                                        |
| 5 Storage  | storage unit tests for PUT presign; frontend type-check                                                                     |
| 6 Realtime | type-check; manual test steps                                                                                               |
| 7 Vercel   | build of web/admin output locally; config review                                                                            |
| 8 Testing  | TEST_REPORT.md lists what was run, what passed, and what can only be verified on real Vercel/Supabase accounts              |

License: Plane is AGPL-3.0; this fork keeps `LICENSE.txt` and copyright headers, and the deployment guide explains the network-use source obligation.
