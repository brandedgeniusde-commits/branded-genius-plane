# Vercel environment variables

Plane runs as **two Vercel projects** from the same GitHub repository. Values come from
`apps/api/.env.production` and `deployments/vercel/web.env.production` (both git-ignored;
templates: [deployments/vercel/api.env.example](deployments/vercel/api.env.example),
[deployments/vercel/web.env.example](deployments/vercel/web.env.example)).

| Project            | Root Directory  | Domain                     | Serves                                                                                                      |
| ------------------ | --------------- | -------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `plane` (frontend) | repository root | `plane-web-chi.vercel.app` | web app `/`, God mode `/god-mode/`, public boards `/spaces/`; proxies `/api`, `/auth`, `/static` to the API |
| `plane-api`        | `apps/api`      | `plane-api-rho.vercel.app` | Django API, task runner                                                                                     |

Users only ever open `plane-web-chi.vercel.app`. Because the frontend proxies the API on the
same origin, the session cookie is first-party and no cookie-domain or cross-site settings
are needed.

**Domains from the original proposal that are not used:**

- `tasks-admin.brandedgenius.de`: God mode is served at `/god-mode/` on the main domain. A separate admin domain would need a third project and cross-site cookies.
- `SPACE_BASE_URL=tasks-api…`: public boards are served at `/spaces/` on the main domain. `tasks-api` is the API project's domain.
- `tasks-live.brandedgenius.de`: no live collaboration server exists yet (KNOWN_LIMITATIONS.md §1). Setting `LIVE_BASE_URL` to an address with no server behind it would make page duplication wait for timeouts.

Scope everything below to **Production**. Do not give Preview deployments the production
database. Either leave Preview without database variables, or point it at a separate
Supabase project with its own values. Mark every secret as **Sensitive** (Vercel → Settings → Environment Variables).

## Project `plane-api` (Root Directory `apps/api`)

| Variable                                                      | Value                                                                  | Secret  |
| ------------------------------------------------------------- | ---------------------------------------------------------------------- | ------- |
| `DJANGO_SETTINGS_MODULE`                                      | `plane.settings.production`                                            |         |
| `DEBUG`                                                       | `0`                                                                    |         |
| `SECRET_KEY`                                                  | from `.env.production`                                                 | **yes** |
| `APP_VERSION`                                                 | `v1.5.2`                                                               |         |
| `DB_HOST`                                                     | `aws-1-ap-southeast-2.pooler.supabase.com`                             |         |
| `DB_PORT`                                                     | `5432` (session pooler)                                                |         |
| `DB_NAME`                                                     | `postgres`                                                             |         |
| `DB_SCHEMA`                                                   | `plane`                                                                |         |
| `DB_SSLMODE`                                                  | `require`                                                              |         |
| `DB_USER`                                                     | `plane_app.wrdwiaknqvpqrdtzkqun`                                       |         |
| `DB_PASSWORD`                                                 | plane_app's password                                                   | **yes** |
| `DATABASE_POOL_MODE`                                          | `session`                                                              |         |
| `CACHE_BACKEND`                                               | `database`                                                             |         |
| `TASK_QUEUE_BACKEND`                                          | `database`                                                             |         |
| `TASK_QUEUE_SECRET`                                           | from `.env.production`                                                 | **yes** |
| `TASK_QUEUE_RUNNER_URL`                                       | `https://plane-api-rho.vercel.app/api/internal/tasks/run/`             |         |
| `AWS_S3_ENDPOINT_URL`                                         | `https://wrdwiaknqvpqrdtzkqun.storage.supabase.co/storage/v1/s3`       |         |
| `AWS_REGION`                                                  | `ap-southeast-2`                                                       |         |
| `AWS_S3_BUCKET_NAME`                                          | `plane-uploads`                                                        |         |
| `AWS_S3_ADDRESSING_STYLE`                                     | `path`                                                                 |         |
| `AWS_ACCESS_KEY_ID`                                           | Supabase Storage S3 access key ID                                      | **yes** |
| `AWS_SECRET_ACCESS_KEY`                                       | Supabase Storage S3 secret                                             | **yes** |
| `STORAGE_UPLOAD_METHOD`                                       | `put`                                                                  |         |
| `USE_MINIO`                                                   | `0`                                                                    |         |
| `FILE_SIZE_LIMIT`                                             | `52428800` (50 MiB, the bucket's limit)                                |         |
| `SIGNED_URL_EXPIRATION`                                       | `3600`                                                                 |         |
| `WEB_URL`, `APP_BASE_URL`, `ADMIN_BASE_URL`, `SPACE_BASE_URL` | `https://plane-web-chi.vercel.app`                                     |         |
| `APP_BASE_PATH`                                               | (empty)                                                                |         |
| `ADMIN_BASE_PATH`                                             | `/god-mode/`                                                           |         |
| `SPACE_BASE_PATH`                                             | `/spaces/`                                                             |         |
| `CORS_ALLOWED_ORIGINS`                                        | `https://plane-web-chi.vercel.app` (also used as CSRF trusted origins) |         |
| `ALLOWED_HOSTS`                                               | `plane-api-rho.vercel.app,plane-web-chi.vercel.app`                    |         |
| `NUM_PROXIES`                                                 | `1` (verify after deploy: DEPLOYMENT_GUIDE.md §8)                      |         |
| `LIVE_BASE_PATH`                                              | `/live/` (unused until a live server exists)                           |         |
| `LIVE_SERVER_SECRET_KEY`                                      | from `.env.production` (unused until a live server exists)             | **yes** |
| `ENABLE_SIGNUP`                                               | `0` (invitation only)                                                  |         |
| `ENABLE_EMAIL_PASSWORD`                                       | `1`                                                                    |         |
| `ENABLE_MAGIC_LINK_LOGIN`                                     | `0`                                                                    |         |
| `PLANE_MIGRATE_ON_BUILD`                                      | `0`: migrations run in GitHub Actions                                  |         |
| `PLANE_SUPABASE_SETUP`                                        | `0`                                                                    |         |

**Never add these to Vercel:**

- `MIGRATION_DB_USER`, `MIGRATION_DB_PASSWORD`, `MIGRATION_DATABASE_URL`: the migration role stays in GitHub Actions only.
- `SUPABASE_SECRET_KEY`: Plane does not use it.
- Anything prefixed `VITE_` or `NEXT_PUBLIC_` in this project.

The other variables in `.env.production` are documentation only and harmless to omit:
`SUPABASE_URL`, `SUPABASE_PROJECT_REF`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_JWKS_URL`
and `PROTECTED_TABLES`.

`ALLOWED_HOSTS` rejects every other host name with a 400, and the web app then shows "Looks like
Plane didn't start up correctly!". It must contain the host name of `PLANE_API_ORIGIN`, because
Vercel's proxy sends that one. A Preview deployment therefore needs its own value.

### Moving to a custom domain

Add the domain in Vercel, then change these together and redeploy both projects (a variable
change only reaches new deployments):

- `plane-api`: `WEB_URL`, `APP_BASE_URL`, `ADMIN_BASE_URL`, `SPACE_BASE_URL`, `CORS_ALLOWED_ORIGINS`, `ALLOWED_HOSTS`, `TASK_QUEUE_RUNNER_URL`
- `plane`: `PLANE_PUBLIC_URL`, and `PLANE_API_ORIGIN` if the API's domain changes
- Supabase Vault: `plane_task_runner_url`, if the API's domain changes (supabase/README.md)

## Project `plane` (Root Directory: repository root)

No secrets belong here. Everything prefixed `VITE_` is compiled into browser JavaScript.

| Variable                       | Value                                                   |
| ------------------------------ | ------------------------------------------------------- |
| `ENABLE_EXPERIMENTAL_COREPACK` | `1` (install with the pnpm 11 pinned in `package.json`) |
| `PLANE_API_ORIGIN`             | `https://plane-api-rho.vercel.app`                      |
| `PLANE_PUBLIC_URL`             | `https://plane-web-chi.vercel.app`                      |

Leave `VITE_LIVE_BASE_URL` unset until a live server exists: pages then save through the API.

## Order of the first deployment

1. Run the GitHub workflow **Supabase database migrations** with `apply: true` (GITHUB_SECRETS_GUIDE.md).
2. Deploy `plane-api`, add its domain, then deploy `plane` and add its domain.
3. Open `https://plane-web-chi.vercel.app/god-mode/` and create the instance admin. To send no usage metrics to Plane, untick telemetry on that form (God mode → General can change it later). Check that "Allow anyone to sign up" is off.
4. In the SQL editor (as `postgres`), store the runner URL in Vault, then run `supabase/sql/002_plane_task_queue.sql` and `003_plane_task_schedule.sql` (supabase/README.md):

   ```sql
   select vault.create_secret('https://plane-api-rho.vercel.app/api/internal/tasks/run/', 'plane_task_runner_url');
   ```

   That is the only Vault secret. Supabase calls the runner with a fresh one-time token per call, so no password is stored in Vault or sent through pg_net. `TASK_QUEUE_SECRET` stays in Vercel for manual runs (`curl -H "Authorization: Bearer …"`).

   Doing this after step 3 matters for telemetry: the deploy queues one metrics push, and the task checks the setting only when it runs. Jobs queued before this step (that push, any emails) run as soon as `002` is installed.

5. Check `uv run python bin/production_db.py health` (all `ok`), then invite the team.
