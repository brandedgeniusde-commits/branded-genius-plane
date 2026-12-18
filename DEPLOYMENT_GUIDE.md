# Deploying Plane on GitHub + Vercel + Supabase

This guide deploys this fork of Plane with no VPS and no self-managed Docker server:

| Piece                                    | Runs on                                                                                 |
| ---------------------------------------- | --------------------------------------------------------------------------------------- |
| Web app, God mode (admin), public boards | Vercel project **plane** (repository root)                                              |
| API (Django) + background task runner    | Vercel project **plane-api** (`apps/api`), Python Functions                             |
| Database, cache, task queue              | Supabase Postgres                                                                       |
| Scheduled jobs                           | Supabase Cron (pg_cron) + pg_net                                                        |
| File uploads                             | Supabase Storage (private bucket, S3 protocol)                                          |
| Real-time page co-editing                | Not available without an extra server; see [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) |

What changed in the code and why: [MIGRATION_PLAN.md](MIGRATION_PLAN.md). What was tested: [TEST_REPORT.md](TEST_REPORT.md).

Everything new is switched on by environment variables. The Docker deployment in `deployments/` keeps working unchanged.

> **License:** Plane is AGPL-3.0. If you modify it and let people use it over a network, you must offer them the source of your modified version. Keep `LICENSE.txt` and the copyright headers, and link your fork from your deployment (for example in God mode → General, or in your login page footer).

---

## 0. What you need

- A GitHub account with this repository pushed to it (your fork; see step 1).
- A Vercel account. **Hobby is for non-commercial use only**; for a team or company use Pro. All limits used below fit Hobby (function duration 300 s).
- Two Supabase projects: one for **production**, one for **preview** deployments. Never point a preview at the production database.
- An SMTP provider for email (invitations, magic codes, notifications). Supabase's built-in email is for Supabase Auth only and cannot be used by Plane.
- Your domain (optional but recommended), e.g. `plane.example.com`.

## 1. Push the code to GitHub

```powershell
git remote rename origin upstream
git remote add origin https://github.com/<you>/plane.git
git push -u origin feat/vercel-supabase
```

Make the branch you deploy from the production branch in Vercel (step 4). Keep pulling releases from `upstream` and merge them into your branch.

## 2. Supabase (do this for each of the two projects)

### 2.1 Create the project

Choose a region close to your Vercel functions' region (Vercel → Project → Settings → Functions → Region; set both to the same area, e.g. Frankfurt `fra1` with Supabase `eu-central-1`).

### 2.2 Connection strings

Dashboard → **Connect**:
Recommended layout (used by this deployment, see [VERCEL_ENV_GUIDE.md](VERCEL_ENV_GUIDE.md)): Plane's tables in their own schema `plane`, a runtime role `plane_app` (read/write on `plane`, no DDL) and a migration role `plane_migrator` (owns `plane`), both with `search_path=plane`. Configure the parts, not URLs: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_SCHEMA`, `DB_SSLMODE`, `DB_USER`/`DB_PASSWORD` and `MIGRATION_DB_USER`/`MIGRATION_DB_PASSWORD`. Plane builds the connection strings and URL-encodes the passwords. `manage.py` uses the migration role only for `migrate`, `createcachetable`, `supabase_lockdown` and `supabase_setup`.

- **Session pooler** (port **5432**): `DATABASE_POOL_MODE=session`.
- **Transaction pooler** (port **6543**): `DATABASE_POOL_MODE=transaction`, better for many concurrent serverless requests. The schema then comes from the role's default `search_path`.

Check both connections without changing anything: `cd apps/api; uv run python bin/check_database.py`.

Both poolers work over IPv4, which Vercel needs. Add `?sslmode=require` to both URLs.

### 2.3 Extensions

Dashboard → Database → Extensions: enable **pg_cron** and **pg_net**. The setup step also runs `create extension if not exists` for both.

### 2.4 Close the Data API

Plane does not use Supabase's auto-generated REST/GraphQL API, and the `anon` key is public. Either:

- Dashboard → Settings → API → turn **off** the Data API (simplest), **and/or**
- run `manage.py supabase_lockdown` as the migration role (the GitHub migration workflow does). It revokes `anon`/`authenticated` only on objects that role owns, and on the `plane` schema itself; other tables (e.g. a website's tables in `public`) are never touched. In a dedicated schema it does not enable RLS, since deny-all RLS would also lock out `plane_app`, which is not the owner. In `public` (single-role setups) it does. The same SQL for the `plane` schema is in [supabase/sql/001_plane_lockdown.sql](supabase/sql/001_plane_lockdown.sql).

Plane needs neither the `anon` key nor the `service_role` key: it connects with the database password only. The `service_role` key bypasses RLS and these revokes, so keep it out of every Plane environment variable.

### 2.5 Storage bucket

Dashboard → Storage → **New bucket**:

- Name `plane-uploads` (`AWS_S3_BUCKET_NAME`), **Public: off** (files are served only through short-lived signed URLs).
- File size limit: `50 MB` (50 MiB, same as `FILE_SIZE_LIMIT=52428800`; change both together).

Dashboard → Storage → **S3 Connection** → create an access key. You get the endpoint, region, access key ID and secret. These keys bypass Storage RLS: they go only into the **API** project's environment, never into a `VITE_` variable.

## 3. Vercel project `plane-api` (Django)

1. Vercel → Add New → Project → import your repository.
2. **Root Directory:** `apps/api`. Framework preset: Django (set in [apps/api/vercel.json](apps/api/vercel.json)). Leave build and install commands empty: `apps/api/pyproject.toml` declares the entrypoint (`plane.wsgi:application`) and the build script (`bin/vercel_build.py`).
3. Environment variables: copy [deployments/vercel/api.env.example](deployments/vercel/api.env.example) and fill it in **twice**, once scoped to _Production_ (production Supabase) and once to _Preview_ (preview Supabase). Generate `SECRET_KEY` and `TASK_QUEUE_SECRET` with:
   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   ```
   `SECRET_KEY` also encrypts settings stored in the database (SMTP and OAuth secrets): keep it stable per environment.
4. Deploy. The build log shows, in order: migrations (`PLANE_MIGRATE_ON_BUILD=1`), `createcachetable`, `register_instance`, `configure_instance`, `supabase_setup` when `PLANE_SUPABASE_SETUP=1` (single-role setups only; with separate roles run `002`/`003` as `postgres`, see supabase/README.md). Vercel then runs `collectstatic` and serves `/static/` from its CDN.
5. Use the API project's production domain (here `plane-api-rho.vercel.app`, later a custom domain) for the task runner: `https://plane-api-rho.vercel.app/api/internal/tasks/run/` in Vault (supabase/README.md) and in `TASK_QUEUE_RUNNER_URL`. Do not use the generated address of a single deployment (`<project>-<hash>-<team>.vercel.app`): Vercel's deployment protection can put those behind a login, which pg_net cannot pass.

Check: `https://<api>/` returns `{"status": "OK"}`.

**Region:** `regions` in [apps/api/vercel.json](apps/api/vercel.json) must be the Vercel region next to the Supabase database (`syd1` for `ap-southeast-2`). Each request makes many database round trips: from Vercel's default region in Washington, every API call took 4 to 6 seconds.

### The task runner on Vercel

| Limit             | Value                                                                                                | Why it fits                                                                                                                                                                       |
| ----------------- | ---------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Function duration | `maxDuration` 300 s (`apps/api/vercel.json`); Hobby allows up to 300 s with Fluid compute, Pro 800 s | The runner stops claiming new jobs after `TASK_QUEUE_RUN_SECONDS` (50 s); a job already started may run until the 300 s limit.                                                    |
| Caller timeout    | pg_net waits 300 s (`timeout_milliseconds` in `002`)                                                 | The same as `maxDuration`, so a long run is not recorded as a failure while it is still working.                                                                                  |
| Killed function   | Job lease `TASK_QUEUE_LEASE_SECONDS` 900 s                                                           | Longer than 300 s, so a job is never run twice while its first run is alive; after a kill it is retried (up to 3 attempts) by the 30-second check.                                |
| Authentication    | `Authorization: Bearer <one-time token>`; CSRF-exempt; `POST` (and `GET` for Vercel Cron)            | No cookies or Vercel login. Deployment protection applies to preview and generated URLs, not to the project's production domain, so keep the runner URL on the production domain. |
| Firewall          | Bot protection and Attack Challenge Mode answer non-browsers with a challenge                        | If you turn either on, add a bypass rule for the path `/api/internal/tasks/run/`, or the runner calls fail (health shows `runner_calls_24h` with HTTP 403/429).                   |
| URL               | The trailing slash is required                                                                       | Without it Django redirects, and pg_net does not follow a redirect for a `POST`.                                                                                                  |

### What the build never does

It never flushes, resets or drops anything. Migrations are Django's forward migrations. To run them yourself instead, set `PLANE_MIGRATE_ON_BUILD=0`: the build then fails fast if migrations are pending, so a new release never runs against an old schema. Run them from your machine:

```powershell
cd apps/api
$env:DATABASE_URL = "<session pooler URL>"; uv run python manage.py migrate
```

## 4. Vercel project `plane` (web, admin, public boards)

1. Add New → Project → import the **same** repository again.
2. **Root Directory:** the repository root. Framework preset: **Other**. The root [vercel.json](vercel.json) sets the install command (`pnpm install --frozen-lockfile`) and the build command (`node deployments/vercel/build.mjs`); Node.js version 22.x (`engines.node` in `package.json` keeps Vercel on 22; without the upper bound it would pick its newest major).
3. Environment variables from [deployments/vercel/web.env.example](deployments/vercel/web.env.example):
   - `PLANE_API_ORIGIN` = the API project's URL for that environment (Production → production API, Preview → preview API).
   - `PLANE_PUBLIC_URL` = your domain (Production only; previews use their own URL).
   - `ENABLE_EXPERIMENTAL_COREPACK=1` (all environments): makes Vercel install with the pnpm version pinned in `package.json` (pnpm 11) instead of its built-in pnpm.
4. Deploy, then add your domain (Project → Settings → Domains).

The build writes a Build Output directory with: the web app at `/`, God mode at `/god-mode/`, public boards at `/spaces/` (server-rendered by a Node.js function), and proxy routes `/api/*`, `/auth/*`, `/static/*` → API project. Because the browser only ever talks to your domain, Plane's session cookie stays first-party, and no cookie-domain or cross-site cookie settings are needed.

## 5. First start

1. Open `https://<your-domain>/god-mode/` and create the instance admin.
2. God mode → **Email**: SMTP host, port, user, password, sender. Send a test email.
3. God mode → **Authentication**: enable the sign-in methods you want (email/password, magic code, Google, GitHub, GitLab, Gitea). OAuth callback URLs are `https://<your-domain>/auth/<provider>/callback/` and for public boards `https://<your-domain>/auth/spaces/<provider>/callback/`.
4. Open `https://<your-domain>/`, sign up and create a workspace.

## 6. Verify the deployment (10 minutes)

Run through [TEST_REPORT.md → "Checks on a real deployment"](TEST_REPORT.md#checks-on-a-real-deployment). The ones that matter most, because they cannot be tested without real Vercel and Supabase accounts:

- **Uploads:** upload an image to a work item and a profile avatar. In the browser's network tab the upload is a `PUT` to `<ref>.storage.supabase.co` returning 200. If it fails with a CORS error, see KNOWN_LIMITATIONS.md → Storage.
- **Background jobs:** create a work item, then in Supabase SQL editor:
  ```sql
  select name, status, attempts, left(last_error, 200), created_at from plane.task_queue order by id desc limit 20;
  select jobname, schedule from cron.job where jobname like 'plane-%' order by jobname;
  select * from plane.plane_task_queue_health();
  ```
  Jobs should reach `succeeded` within seconds and every health row should be `ok`. If
  `runner_calls_24h` shows HTTP 401, the URL in Vault points at the wrong deployment; 403 or
  a challenge page means Vercel's firewall or deployment protection is in the way (§3).
- **Rate limits use the client's IP:** see section 8.

## 7. Day-2 operations

| Task                       | How                                                                                                                                                                                                                                                                                                                                             |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Upgrade Plane              | Merge the upstream release into your branch, push. Preview deploys against preview Supabase first; promote when it works.                                                                                                                                                                                                                       |
| Back up                    | Supabase backs up daily (Pro: point-in-time recovery). Before upgrades: `pg_dump "<session pooler URL>" -Fc -f plane.dump`. Files: copy the bucket with any S3 tool (`aws s3 sync s3://uploads ./uploads --endpoint-url <endpoint>`).                                                                                                           |
| Restore                    | `pg_restore --no-owner -d "<url>" plane.dump` into a **new** project; never over a live one. A restored project keeps its cron jobs: run `select cron.unschedule(jobname) from cron.job where jobname like 'plane-%';` on it if it must not run jobs.                                                                                           |
| Roll back a release        | Vercel → Deployments → previous deployment → **Instant Rollback** (both projects). Database migrations are not rolled back automatically; Plane's migrations are additive, so the previous code normally runs on the newer schema. If a migration must be reversed, restore the pre-upgrade dump into a new project and repoint `DATABASE_URL`. |
| Failed jobs                | `select * from plane.task_queue where status = 'failed' order by id desc;` To retry one: `update task_queue set status='queued', run_at=now(), attempts=0 where id = <id>;`                                                                                                                                                                     |
| Run jobs by hand           | `cd apps/api; uv run python manage.py run_task_queue` (with the environment's `DATABASE_URL`).                                                                                                                                                                                                                                                  |
| Pause background work      | `select cron.unschedule('plane-task-runner');` (re-run `supabase/sql/002_plane_task_queue.sql` to restore). Jobs queued for now still trigger the runner.                                                                                                                                                                                       |
| Check background work      | `cd apps/api; uv run python bin/production_db.py health` (read-only; exit 1 on failure), or `select * from plane.plane_task_queue_health();` in the SQL editor.                                                                                                                                                                                 |
| Change the runner URL      | `select vault.update_secret(id, 'https://<api-domain>/api/internal/tasks/run/') from vault.secrets where name = 'plane_task_runner_url';`                                                                                                                                                                                                       |
| Rotate `TASK_QUEUE_SECRET` | Change it in Vercel and redeploy the API. Only manual calls use it; Supabase uses one-time tokens.                                                                                                                                                                                                                                              |

## 8. Client IPs and rate limits

Django's throttles (sign-in attempts, anonymous requests, API keys) key on the client IP taken from `X-Forwarded-For`, counting `NUM_PROXIES` proxies from the right. Requests reach Django through your domain's Vercel project and then the API project. After the first deploy, check what Django sees:

1. Open your Plane domain, then look at the API project's logs (Vercel → plane-api → Logs). Plane's request logger writes the client IP it derived as `remote_addr`.
2. Compare it with your own public IP (search "what is my IP"). If they match, `NUM_PROXIES` is right. If `remote_addr` is a cloud address, raise `NUM_PROXIES` by one and check again; if it is an address you do not recognise to the _left_ of yours, lower it.

If no value of `NUM_PROXIES` yields your IP, every user shares one rate-limit bucket; see KNOWN_LIMITATIONS.md.

## 9. Optional: real-time collaboration

Pages are fully editable and saved through the API without the live server, but two people editing the same page do not see each other's keystrokes live. To get live co-editing back you need one always-on Node.js process for `apps/live` (not possible on Vercel Functions or Supabase; see KNOWN_LIMITATIONS.md for the options and costs). When you have one, set `VITE_LIVE_BASE_URL` (frontend project) and `LIVE_BASE_URL` + `LIVE_SERVER_SECRET_KEY` (API project) and redeploy.

## 10. GitHub workflow

None is required: Vercel's Git integration builds every push (Preview) and the production branch (Production), and the API build applies migrations. The repository's existing workflows (lint, type-check, tests, migration-check) keep running on pull requests.

### 10.1 Migrating from your own machine (Windows)

`apps/api/bin/production_db.py` runs the same steps as the workflow, reading `apps/api/.env.production`:

```powershell
cd D:\plane\plane\apps\api
python -m uv run python bin/production_db.py plan      # read-only
python -m uv run python bin/production_db.py migrate   # asks you to type the project ref
python -m uv run python bin/production_db.py verify    # read-only
python -m uv run python bin/production_db.py storage   # one test file, uploaded and deleted
```

`plan` records a fingerprint of the `public` and `storage` schemas in `.production-db-baseline.json`; `verify` compares against it. Each migration is its own transaction: if the run is interrupted, run `migrate` again and it continues where it stopped.
