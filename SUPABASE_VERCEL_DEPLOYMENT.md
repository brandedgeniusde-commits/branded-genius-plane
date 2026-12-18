# Deploying Plane with Supabase + GitHub + Vercel

> **Superseded:** this guide keeps the API on a server. The branch `feat/vercel-supabase` runs everything on Vercel + Supabase instead; follow [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

Companion to [SELF_HOSTING_GUIDE.md](SELF_HOSTING_GUIDE.md). Checked against this repo's code on 2026-12-18.

---

## 1. The key fact: Vercel can host only part of Plane

Plane is 9+ programs, not one website. Vercel runs static sites and short-lived serverless functions. It cannot run long-lived processes.

| Plane piece             | What it is                                               | Vercel?                                                  | Where it goes                           |
| ----------------------- | -------------------------------------------------------- | -------------------------------------------------------- | --------------------------------------- |
| `web` (main app)        | React Router SPA, `ssr: false`, static files             | ✅ Yes                                                   | **Vercel**                              |
| `admin` (God mode)      | React Router SPA, `ssr: false`, served under `/god-mode` | ✅ Yes                                                   | **Vercel**                              |
| `space` (public boards) | React Router **SSR** server                              | ⚠️ Only with code changes (Vercel adapter)               | Backend server                          |
| `api`                   | Django + gunicorn, long-running                          | ❌                                                       | Backend server                          |
| `worker`                | Celery worker (emails, webhooks, exports) — runs forever | ❌                                                       | Backend server                          |
| `beat-worker`           | Celery scheduler — runs forever                          | ❌                                                       | Backend server                          |
| `live`                  | Hocuspocus WebSocket server for real-time page editing   | ❌ (Vercel WebSockets are beta, cut off after 300–800 s) | Backend server                          |
| RabbitMQ                | Message queue                                            | ❌                                                       | Backend server (or CloudAMQP)           |
| Redis/Valkey            | Cache, sessions                                          | ❌                                                       | Backend server (or Upstash/Redis Cloud) |
| File storage            | S3-compatible                                            | ❌                                                       | MinIO on backend server, or AWS S3      |
| PostgreSQL              | Database                                                 | —                                                        | **Supabase** ✅                         |

**So the realistic setup is three places:**

```
              ┌────────────── Vercel ──────────────┐
 browser ───► │ app.example.com    (web SPA)       │
              │ admin.example.com  (/god-mode SPA) │
              └──────────────┬─────────────────────┘
                             │  HTTPS (XHR/fetch with cookies, WebSocket)
                             ▼
              ┌──── Backend server (VPS / Railway / Render, Docker) ────┐
              │ api.example.com  → Caddy proxy                          │
              │   /api /auth /static → api      /live → live (WS)       │
              │   /spaces → space               /uploads → MinIO        │
              │ worker, beat-worker, migrator, Valkey, RabbitMQ, MinIO  │
              └──────────────┬──────────────────────────────────────────┘
                             │ postgres (TLS)
                             ▼
                    ┌──── Supabase ────┐
                    │ PostgreSQL only  │
                    └──────────────────┘
```

> **Honest note:** you still need a server for the backend, and that server could serve `web` and `admin` too at no extra cost. Using Vercel for the two frontends buys you a global CDN and preview deployments, but adds the cross-domain setup below. Both work; this guide does what you asked.

Cheapest backend options: a VPS with 2 vCPU / 4 GB RAM (Hetzner, DigitalOcean, Lightsail; ~$5–25/month) running Docker Compose — this guide uses that. Railway, Render or Fly.io also work, as one service per container, but cost more and need each service configured by hand.

---

## 2. Rules you cannot skip

1. **Use your own domain with subdomains** (`app.`, `admin.`, `api.` on one `example.com`). Plane logs in with **cookies**. Default `*.vercel.app` + `*.railway.app` domains are different "sites" to the browser, so the login cookie will not be sent and login fails. On subdomains of one domain it works, with `COOKIE_DOMAIN=.example.com`.
2. **Do not use Supabase Storage for files.** Plane's browser uploads use S3 **presigned POST** (`generate_presigned_post` in `apps/api/plane/settings/storage.py`) and need bucket CORS. Supabase's S3 compatibility table has no POST Object row and marks `PutBucketCors` ❌ ([Supabase S3 compatibility](https://supabase.com/docs/guides/storage/s3/compatibility)). Use MinIO on the backend server (default) or AWS S3.
3. **Use Supabase's Session pooler (port 5432), not the Transaction pooler (port 6543).** Plane's Django code uses server-side cursors (`.iterator()`), which break in transaction mode. The direct connection is IPv6-only on free/Pro plans; the session pooler works over IPv4 ([Supabase: connecting](https://supabase.com/docs/guides/database/connecting-to-postgres)).
4. **Lock down Supabase's Data API** (section 4.3). Plane creates ~111 tables in the `public` schema without row-level security. If Supabase's REST API stays on, anyone holding your project's public `anon` key could read or write them.
5. **Deploy a release, not `preview`.** You cloned the `preview` (development) branch. Build from the latest stable tag (`v1.5.2` today) and run the **same version** of the backend images, or frontend and API can disagree.

---

## 3. Step 1 — Put the code in your own GitHub repo

Your clone's `origin` points at `makeplane/plane`, which you can't push to. On GitHub create an empty repo (private is fine), e.g. `your-name/plane`, then:

```powershell
cd D:\plane\plane
git fetch --tags origin
git switch -c production v1.5.2
git remote rename origin upstream
git remote add origin https://github.com/your-name/plane.git
git push -u origin production
```

Later, to take a new Plane release: `git fetch upstream --tags`, then `git merge v1.x.y` (or a new branch from the tag), push, and bump `APP_RELEASE` on the backend to the same tag.

> License: Plane is AGPL-3.0. If you change the code and let people use it over the network, you must offer them your modified source (keeping the GitHub repo public, or giving access on request, satisfies this).

---

## 4. Step 2 — Supabase (database)

### 4.1 Create the project

1. supabase.com → **New project**. Pick the **region closest to your backend server** (every API request talks to the DB; distance = latency).
2. Set a strong DB password **without special characters** like `@ : / ? #` (or URL-encode them later). Save it.
3. Plan: the Free plan pauses projects after a period of inactivity and has small connection limits — fine for trying it out; use **Pro** for real use (daily backups, no pausing).

### 4.2 Get the connection string

Supabase dashboard → **Connect** → **Session pooler**. It looks like:

```
postgresql://postgres.<project-ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres
```

Append `?sslmode=require`. This is your `DATABASE_URL`.

You don't create tables. The backend's `migrator` container runs Django migrations against this database on start and creates all ~111 tables (full list: [SELF_HOSTING_DB_SCHEMA.md](SELF_HOSTING_DB_SCHEMA.md)). Plane needs no Postgres extensions. It uses the `public` schema; Supabase's own tables live in other schemas (`auth`, `storage`), so names like `users` don't clash.

### 4.3 Close the Data API (security — do this before starting Plane)

Supabase exposes the `public` schema over a REST API that browsers can call with the public `anon` key. Plane doesn't use it. Either:

- **Easiest:** Project Settings → **Data API** → turn the Data API off, or remove `public` from **Exposed schemas**.
- **And/or** run in the SQL editor:
  ```sql
  revoke all on all tables    in schema public from anon, authenticated;
  revoke all on all sequences in schema public from anon, authenticated;
  revoke all on all functions in schema public from anon, authenticated;
  alter default privileges in schema public revoke all on tables    from anon, authenticated;
  alter default privileges in schema public revoke all on sequences from anon, authenticated;
  alter default privileges in schema public revoke all on functions from anon, authenticated;
  ```

Supabase's Security Advisor will still warn "RLS disabled" on Plane's tables; with the Data API closed that warning is harmless. Plane enforces its own permissions in Django.

### 4.4 Watch connections

In session mode every Plane DB connection holds one Supabase pooler slot, and the pool on small compute sizes is small (see Database → Settings → **Pool size**). Keep `GUNICORN_WORKERS=1–2` and one worker replica at first; if you see "too many clients" / "max client connections" errors, raise the Supabase compute size or pool size.

---

## 5. Step 3 — Backend server (Docker)

### 5.1 DNS

Create an A record `api.example.com → <server IP>`. Open ports 80 and 443.

### 5.2 Install

```bash
curl -fsSL https://get.docker.com | sh -
mkdir plane-selfhost && cd plane-selfhost
curl -fsSL -o setup.sh https://github.com/makeplane/plane/releases/download/v1.5.2/setup.sh
chmod +x setup.sh
./setup.sh install
```

(Use the same version as your Vercel build. `releases/latest/download/setup.sh` also works if latest is that version.)

### 5.3 Edit `plane-app/docker-compose.yaml`

1. **Delete the `web`, `admin` and `plane-db` services** (Vercel and Supabase replace them).
2. Remove those names from every `depends_on:` list (`space`, `live`, `api`, `worker`, `beat-worker`, `migrator`, `proxy` reference them).
3. **Add the split-domain settings.** The stock compose file doesn't pass them to the API, so add them to the `x-app-env` block at the top:
   ```yaml
   x-app-env: &app-env # ...existing lines stay...
     APP_BASE_URL: ${APP_BASE_URL}
     ADMIN_BASE_URL: ${ADMIN_BASE_URL}
     SPACE_BASE_URL: ${SPACE_BASE_URL}
     LIVE_BASE_URL: ${LIVE_BASE_URL}
     COOKIE_DOMAIN: ${COOKIE_DOMAIN}
   ```
4. **Give `live` the allowed origins** — in the `x-live-env` block add:
   ```yaml
   CORS_ALLOWED_ORIGINS: ${CORS_ALLOWED_ORIGINS}
   ```

(Leave the proxy's routes as they are: `/god-mode/*` and `/*` point at containers that no longer exist, which only matters if someone opens `https://api.example.com/` directly.)

### 5.4 Edit `plane-app/plane.env`

```dotenv
APP_RELEASE=v1.5.2
APP_DOMAIN=api.example.com

# HTTPS for the backend (Caddy + Let's Encrypt)
SITE_ADDRESS=api.example.com
CERT_EMAIL=email you@example.com
MINIO_ENDPOINT_SSL=1

# Where users actually are — the Vercel frontends
WEB_URL=https://app.example.com
APP_BASE_URL=https://app.example.com
ADMIN_BASE_URL=https://admin.example.com
SPACE_BASE_URL=https://api.example.com
LIVE_BASE_URL=https://api.example.com
CORS_ALLOWED_ORIGINS=https://app.example.com,https://admin.example.com,https://api.example.com
COOKIE_DOMAIN=.example.com

# Supabase
DATABASE_URL=postgresql://postgres.<ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require

# Secrets (openssl rand -hex 32 each)
SECRET_KEY=<random>
LIVE_SERVER_SECRET_KEY=<random>
RABBITMQ_PASSWORD=<random>

GUNICORN_WORKERS=1
TRUSTED_PROXIES=private_ranges
```

What each one does (from `apps/api/plane/settings/common.py` and `plane/utils/host.py`):

- `WEB_URL` / `APP_BASE_URL` — where the API redirects after login and the links in emails.
- `ADMIN_BASE_URL` — where God-mode logins redirect (`+ /god-mode/`).
- `COOKIE_DOMAIN=.example.com` — makes the session cookie valid on `app.`, `admin.` and `api.`; the `live` server authenticates with that same cookie.
- `CORS_ALLOWED_ORIGINS` — also becomes Django's `CSRF_TRUSTED_ORIGINS`; must list both Vercel domains exactly.

### 5.5 Start and check

```bash
./setup.sh start
docker compose -f plane-app/docker-compose.yaml logs -f migrator api
```

Expect the migrator to finish with exit code 0 (tables now exist in Supabase → Table editor) and the API to log `Listening at: http://0.0.0.0:8000`. Then `https://api.example.com/api/instances/` should return JSON.

**File storage:** MinIO runs on this server and uploads go through `https://api.example.com/uploads/...`. The `uploads` Docker volume is now the one thing on this server you must back up (`./setup.sh backup`, or `docker run --rm -v plane-app_uploads:/d -v $PWD:/b alpine tar czf /b/uploads.tgz -C /d .`). To use AWS S3 instead: `USE_MINIO=0`, the `AWS_*` variables, delete the `plane-minio` service, and add a bucket CORS rule allowing `GET, PUT, POST, DELETE, HEAD` from `https://app.example.com` and `https://admin.example.com`.

---

## 6. Step 4 — Vercel (web + admin)

Create **two Vercel projects** from the same GitHub repo and branch (`production`).

### 6.1 Shared environment variables (both projects, all environments)

These are baked in at **build time** (Vite), so redeploy after changing them.

```dotenv
VITE_API_BASE_URL=https://api.example.com
VITE_WEB_BASE_URL=https://app.example.com
VITE_ADMIN_BASE_URL=https://admin.example.com
VITE_ADMIN_BASE_PATH=/god-mode
VITE_SPACE_BASE_URL=https://api.example.com
VITE_SPACE_BASE_PATH=/spaces
VITE_LIVE_BASE_URL=https://api.example.com
VITE_LIVE_BASE_PATH=/live
ENABLE_EXPERIMENTAL_COREPACK=1
```

`ENABLE_EXPERIMENTAL_COREPACK=1` makes Vercel use the pnpm version pinned in `package.json` (`pnpm@11`). Set Node.js to **22.x** in Project Settings → General (the repo pins 22 in `.node-version`).

### 6.2 Project "plane-web" → `app.example.com`

| Setting          | Value                                                          |
| ---------------- | -------------------------------------------------------------- |
| Root Directory   | `apps/web` (enable "Include files outside the root directory") |
| Framework Preset | Other                                                          |
| Install Command  | `pnpm install --frozen-lockfile`                               |
| Build Command    | `cd ../.. && pnpm turbo run build --filter=web`                |
| Output Directory | `build/client`                                                 |

Add `apps/web/vercel.json` (SPA fallback — every route serves `index.html`):

```json
{
  "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
}
```

### 6.3 Project "plane-admin" → `admin.example.com`

The admin build expects to be served under `/god-mode/` (its Vite `base`), so the build copies it into that folder.

| Setting          | Value                                                                                                                                                    |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Root Directory   | `apps/admin` (enable "Include files outside the root directory")                                                                                         |
| Framework Preset | Other                                                                                                                                                    |
| Install Command  | `pnpm install --frozen-lockfile`                                                                                                                         |
| Build Command    | `cd ../.. && pnpm turbo run build --filter=admin && cd apps/admin && rm -rf vercel-out && mkdir -p vercel-out && cp -r build/client vercel-out/god-mode` |
| Output Directory | `vercel-out`                                                                                                                                             |

Add `apps/admin/vercel.json`:

```json
{
  "redirects": [{ "source": "/", "destination": "/god-mode/", "permanent": false }],
  "rewrites": [{ "source": "/god-mode/(.*)", "destination": "/god-mode/index.html" }]
}
```

(Vercel serves real files first and only rewrites when no file matches, so `/god-mode/assets/*.js` are served as files.)

### 6.4 Domains

In each Vercel project → Settings → Domains add `app.example.com` / `admin.example.com` and create the CNAME records Vercel shows you.

Commit the two `vercel.json` files and push — Vercel builds on every push to `production`.

---

## 7. Step 5 — First login and configuration

1. Open `https://admin.example.com/god-mode/` → create the **instance admin** (do it immediately).
2. God mode → **Email**: SMTP host/port/user/password → _Send test email_.
3. God mode → **Authentication**: OAuth callback URLs now live on the **API** domain:
   `https://api.example.com/auth/google/callback/`, `.../auth/github/callback/`, `.../auth/gitlab/callback/`, `.../auth/gitea/callback/`.
4. Open `https://app.example.com/` → create the workspace, invite the team.

---

## 8. Checking it works

| Test                                     | Expected                                                                                                                      |
| ---------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Sign up / log in at `app.example.com`    | Lands in the app, stays logged in after refresh. If not: `COOKIE_DOMAIN`, `CORS_ALLOWED_ORIGINS`, HTTPS on all three domains. |
| Browser devtools → Application → Cookies | `session-id` with domain `.example.com`, `Secure`, `HttpOnly`                                                                 |
| Create a work item, upload an image      | Upload succeeds (MinIO via `api.example.com/uploads`)                                                                         |
| Open a Page, type in two browser tabs    | Text syncs live (WebSocket to `wss://api.example.com/live/`)                                                                  |
| Invite a member                          | Email arrives (SMTP + worker running)                                                                                         |
| Publish a project                        | `https://api.example.com/spaces/...` loads                                                                                    |

---

## 9. Troubleshooting specific to this setup

| Symptom                                                             | Cause / fix                                                                                                       |
| ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Login loops back to sign-in                                         | Cookie not shared: set `COOKIE_DOMAIN=.example.com`; don't use `*.vercel.app` domains; all three must be HTTPS.   |
| `CSRF Failed` / 403 on login                                        | The Vercel origin is missing from `CORS_ALLOWED_ORIGINS` (exact scheme + host, no trailing slash).                |
| After login you're sent to `api.example.com`                        | `APP_BASE_URL` / `ADMIN_BASE_URL` not reaching the API — check you added them to `x-app-env` in the compose file. |
| `migrator` exits 1, "connection refused" / "Network is unreachable" | Using Supabase's IPv6 direct host — switch to the Session pooler string.                                          |
| `prepared statement ... does not exist` / cursor errors             | Using port 6543 (transaction pooler) — switch to 5432 session pooler.                                             |
| `FATAL: Max client connections reached`                             | Supabase pool too small — lower `GUNICORN_WORKERS`/replicas or raise Supabase compute/pool size.                  |
| Admin page blank, 404s on `/god-mode/assets/...`                    | Admin output not nested under `god-mode/` — check the build command and output directory.                         |
| Vercel build: wrong pnpm version / lockfile error                   | Set `ENABLE_EXPERIMENTAL_COREPACK=1`; Node 22.x.                                                                  |
| Pages don't sync live                                               | `live` container down, or `LIVE_SERVER_SECRET_KEY` empty, or `VITE_LIVE_BASE_URL` wrong at build time.            |

---

## 10. Cost sketch (small team)

| Piece                       | Typical                                                                         |
| --------------------------- | ------------------------------------------------------------------------------- |
| Supabase                    | Free to try; Pro ~$25/month for production                                      |
| Backend VPS (2 vCPU / 4 GB) | ~$5–25/month                                                                    |
| Vercel                      | Hobby is free (non-commercial use only); Pro ~$20/user/month for commercial use |
| Domain                      | ~$10–15/year                                                                    |

---

Sources: this repo (`apps/*/react-router.config.ts`, `apps/admin/vite.config.ts`, `apps/admin/caddy/Caddyfile`, `apps/api/plane/settings/common.py`, `apps/api/plane/settings/storage.py`, `apps/api/plane/utils/host.py`, `apps/live/src/env.ts`, `deployments/cli/community/docker-compose.yml`, `turbo.json`), [Supabase S3 compatibility](https://supabase.com/docs/guides/storage/s3/compatibility), [Supabase: connecting to Postgres](https://supabase.com/docs/guides/database/connecting-to-postgres), [Vercel: WebSocket support](https://vercel.com/support/articles/do-vercel-serverless-functions-support-websocket-connections).
