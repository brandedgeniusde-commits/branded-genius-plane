# Self-hosting Plane: the complete guide

Sources: this repository (`deployments/`, `apps/api`, `apps/proxy`), https://docs.plane.so/, https://developers.plane.so/ and https://developers.plane.so/self-hosting/overview — read on 2026-12-18.

Companion file: [SELF_HOSTING_DB_SCHEMA.md](SELF_HOSTING_DB_SCHEMA.md) — every database table with its columns.

---

## 0. The short answer

1. Get a Linux server (Ubuntu 22.04/24.04), **2 vCPU / 4 GB RAM minimum, 8 GB recommended**, ~40 GB disk.
2. Install Docker.
3. Download `setup.sh`, run **Install**, edit `plane-app/plane.env` (domain, secrets, HTTPS), run **Start**.
4. Open `https://your-domain/god-mode/`, create the instance admin, configure SMTP + sign-in methods.
5. Open `https://your-domain/`, create your workspace, invite people.

**You do not create any database tables yourself.** Plane ships a `migrator` container that runs Django migrations automatically every time it starts and creates/updates all ~111 tables (96 Plane tables + ~15 framework tables). The only database thing you provide is an empty PostgreSQL database (or you let Plane run its own Postgres container — the default).

---

## 1. Pick an edition and an install method

|                | Community Edition (this repo, AGPL-3.0) | Commercial Edition ("Plane One/Prime")                                      |
| -------------- | --------------------------------------- | --------------------------------------------------------------------------- |
| Cost           | Free, no seat limit                     | Free plan (12 seats/workspace) + paid Pro/Business/Enterprise               |
| Installer      | `setup.sh` (from GitHub releases)       | `curl -fsSL https://prime.plane.so/install/ \| sh -` then `prime-cli`       |
| Install dir    | `./plane-app/` next to `setup.sh`       | `/opt/plane/`                                                               |
| Extra services | —                                       | Silo (integrations), OpenSearch, Plane AI, email intake, Plane Doctor, etc. |

**This guide covers the Community Edition** — it's what you cloned. The online docs mostly describe the Commercial Edition; where they differ, this guide follows the code in this repo.

Install methods for Community:

| Method                                                     | When                                                   | Where in repo                       |
| ---------------------------------------------------------- | ------------------------------------------------------ | ----------------------------------- |
| **Docker Compose via `setup.sh`** (recommended)            | One server, production or test                         | `deployments/cli/community/`        |
| Docker Swarm via `swarm.sh`                                | Several nodes                                          | `deployments/swarm/community/`      |
| Kubernetes / Helm chart `makeplane/plane-ce`               | You already run K8s                                    | `deployments/kubernetes/community/` |
| All-in-one (AIO) single container                          | Quick evaluation, you bring Postgres/Redis/RabbitMQ/S3 | `deployments/aio/community/`        |
| Build from this source (`docker-compose.yml` at repo root) | You modified the code                                  | repo root                           |

---

## 2. Architecture: what you are running

```
                    Internet (80/443)
                          │
                   ┌──────▼──────┐
                   │    proxy    │  Caddy — routes by path, does HTTPS (Let's Encrypt)
                   └──┬──┬──┬──┬─┘
   /            /spaces/  /god-mode/   /live/       /api/ /auth/ /static/     /uploads/
   ▼               ▼          ▼          ▼                 ▼                     ▼
  web            space      admin       live              api               plane-minio
 (Next/React)   (public   (instance   (Node, real-  (Django + gunicorn,     (S3-compatible
  :3000          boards)   admin UI)   time editor)       :8000)            file storage :9000)
                 :3000      :3000       :3000               │
                                         │      ┌───────────┼─────────────┐
                                         │      ▼           ▼             ▼
                                         └─► plane-redis  plane-db     plane-mq
                                            (Valkey 7.2)  (Postgres    (RabbitMQ 3.13)
                                             cache/       15.7)          task queue
                                             sessions)                     │
                                                                ┌──────────┴─────────┐
                                                             worker            beat-worker
                                                          (Celery jobs:      (Celery scheduler:
                                                           emails, exports,    periodic jobs)
                                                           webhooks, etc.)
                                         migrator — runs DB migrations at start, then exits
```

Containers (from `deployments/cli/community/docker-compose.yml`):

| Service       | Image                               | Role                                       | Persistent volume            |
| ------------- | ----------------------------------- | ------------------------------------------ | ---------------------------- |
| `web`         | `makeplane/plane-frontend`          | Main app UI                                | —                            |
| `space`       | `makeplane/plane-space`             | Public/published project pages (`/spaces`) | —                            |
| `admin`       | `makeplane/plane-admin`             | Instance admin "God mode" (`/god-mode`)    | —                            |
| `live`        | `makeplane/plane-live`              | Real-time collaborative editing for Pages  | —                            |
| `api`         | `makeplane/plane-backend`           | REST API, auth                             | `logs_api`                   |
| `worker`      | `makeplane/plane-backend`           | Background jobs (Celery)                   | `logs_worker`                |
| `beat-worker` | `makeplane/plane-backend`           | Scheduled jobs (Celery beat)               | `logs_beat-worker`           |
| `migrator`    | `makeplane/plane-backend`           | Runs `manage.py migrate`, exits            | `logs_migrator`              |
| `plane-db`    | `postgres:15.7-alpine`              | Database (`max_connections=1000`)          | **`pgdata`**                 |
| `plane-redis` | `valkey/valkey:7.2.11-alpine`       | Cache, sessions                            | `redisdata`                  |
| `plane-mq`    | `rabbitmq:3.13.6-management-alpine` | Message queue                              | `rabbitmq_data`              |
| `plane-minio` | MinIO-compatible (`pgsty/silo`)     | File uploads (bucket `uploads`)            | **`uploads`**                |
| `proxy`       | `makeplane/plane-proxy` (Caddy)     | Entry point on 80/443, TLS                 | `proxy_config`, `proxy_data` |

The two volumes that matter most for backups are **`pgdata`** (all your data) and **`uploads`** (all attachments/images).

---

## 3. Prerequisites checklist

**Server**

- [ ] Linux VM (Ubuntu/Debian/CentOS/Amazon Linux) — x86_64 or ARM64. macOS works; Windows only via WSL2 or Git Bash (fine for testing, not for production).
- [ ] CPU: 2 cores min. RAM: 4 GB min, 8 GB recommended. Disk: 20 GB min (more for uploads).
- [ ] Root or sudo (or your user in the `docker` group).
- [ ] Ports **80** and **443** open in the firewall / cloud security group.

**Software**

- [ ] Docker Engine + the Compose plugin (`docker compose version` must work). Install: `curl -fsSL https://get.docker.com | sh -`
- [ ] `bash`, `curl`; `jq` (only needed for `restore.sh`).

**DNS / domain (for production)**

- [ ] A domain or subdomain, e.g. `plane.example.com`, with an **A record → your server's public IP**. Required for automatic HTTPS.

**Email (strongly recommended)**

- [ ] SMTP credentials (Gmail/Google Workspace app password, Amazon SES, SendGrid, Mailgun, Microsoft 365, …). Without SMTP you cannot send invites, magic-link codes or password-reset emails.

**Optional**

- [ ] OAuth apps for Google / GitHub / GitLab / Gitea sign-in.
- [ ] External PostgreSQL / Redis / RabbitMQ / S3 if you don't want the bundled containers.
- [ ] Unsplash access key (cover images), LLM API key (AI features).

---

## 4. Install (Docker Compose, Community Edition)

### 4.1 Prepare the server

```bash
# as root (or prefix with sudo)
apt update && apt -y upgrade
curl -fsSL https://get.docker.com | sh -
docker --version && docker compose version

# firewall (if ufw is on)
ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp
```

### 4.2 Download the installer

```bash
mkdir plane-selfhost && cd plane-selfhost
curl -fsSL -o setup.sh https://github.com/makeplane/plane/releases/latest/download/setup.sh
chmod +x setup.sh
```

### 4.3 Run "Install"

```bash
./setup.sh install        # or ./setup.sh and choose 1
```

This creates `plane-app/` with `docker-compose.yaml` and `plane.env`, picks the latest release tag, and **generates random MinIO keys** (`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`). It does **not** generate `SECRET_KEY` or `LIVE_SERVER_SECRET_KEY` — you must do that next.

Menu reference (`./setup.sh` with no args):

| #   | Action      | CLI form             |
| --- | ----------- | -------------------- |
| 1   | Install     | `./setup.sh install` |
| 2   | Start       | `./setup.sh start`   |
| 3   | Stop        | `./setup.sh stop`    |
| 4   | Restart     | `./setup.sh restart` |
| 5   | Upgrade     | `./setup.sh upgrade` |
| 6   | View logs   | `./setup.sh logs`    |
| 7   | Backup data | `./setup.sh backup`  |
| 8   | Exit        |                      |

### 4.4 Edit `plane-app/plane.env` (the important part)

Generate two secrets first:

```bash
openssl rand -hex 32   # use for SECRET_KEY
openssl rand -hex 32   # use for LIVE_SERVER_SECRET_KEY
openssl rand -hex 16   # use for POSTGRES_PASSWORD
openssl rand -hex 16   # use for RABBITMQ_PASSWORD
```

Then set at least these (example for `plane.example.com` with automatic HTTPS):

```dotenv
APP_DOMAIN=plane.example.com
WEB_URL=https://plane.example.com
CORS_ALLOWED_ORIGINS=https://plane.example.com

# HTTPS via the bundled Caddy proxy (Let's Encrypt)
SITE_ADDRESS=plane.example.com
CERT_EMAIL=email admin@example.com
LISTEN_HTTP_PORT=80
LISTEN_HTTPS_PORT=443
MINIO_ENDPOINT_SSL=1          # files are served over https

# Secrets — NEVER keep the defaults
SECRET_KEY=<64-hex-chars>
LIVE_SERVER_SECRET_KEY=<64-hex-chars>
POSTGRES_PASSWORD=<random>
RABBITMQ_PASSWORD=<random>

# Behind the bundled proxy only (no extra load balancer)
TRUSTED_PROXIES=private_ranges
NUM_PROXIES=
```

> Note `CERT_EMAIL` uses Caddy syntax: `email you@domain.com`.
> Change `POSTGRES_PASSWORD` **before the first start** — Postgres only applies it when the volume is first created.
> Changing `SECRET_KEY` later logs everyone out.

For a quick **local/IP-only test** (no domain), keep the defaults but still set the two secrets: `APP_DOMAIN=<server-ip>`, `WEB_URL=http://<server-ip>`, `CORS_ALLOWED_ORIGINS=http://<server-ip>`, `SITE_ADDRESS=:80`.

### 4.5 Start

```bash
./setup.sh start
docker compose -f plane-app/docker-compose.yaml ps
```

First start pulls ~13 images and runs migrations (a few minutes). In the API logs you should see `No migrations Pending. Starting processes ...` and `Bucket 'uploads' created successfully.` The `migrator` container ending with **exit code 0** is normal.

Open `https://plane.example.com/`.

---

## 5. Complete `plane.env` reference (Community)

All variables the Community compose file reads (defaults from `deployments/cli/community/variables.env`).

**General / app**

| Variable                                                                       | Default                             | Meaning                                                        |
| ------------------------------------------------------------------------------ | ----------------------------------- | -------------------------------------------------------------- |
| `APP_DOMAIN`                                                                   | `localhost`                         | Domain or IP                                                   |
| `APP_RELEASE`                                                                  | `stable` (installer pins a version) | Image tag for all Plane images                                 |
| `WEB_URL`                                                                      | `http://${APP_DOMAIN}`              | Public URL (used in emails/links) — include port if not 80/443 |
| `CORS_ALLOWED_ORIGINS`                                                         | `http://${APP_DOMAIN}`              | Same as `WEB_URL` (comma-separate several)                     |
| `DEBUG`                                                                        | `0`                                 | Never `1` in production                                        |
| `SECRET_KEY`                                                                   | `change-this-key-on-deployment`     | Django secret — **change**                                     |
| `LIVE_SERVER_SECRET_KEY`                                                       | `change-this-key-on-deployment`     | Shared secret api↔live — **change**                            |
| `API_BASE_URL`                                                                 | `http://api:8000`                   | How `live` reaches the API                                     |
| `GUNICORN_WORKERS`                                                             | `1`                                 | API worker processes (raise to 2–4 on bigger boxes)            |
| `*_REPLICAS` (`WEB`, `SPACE`, `ADMIN`, `API`, `WORKER`, `BEAT_WORKER`, `LIVE`) | `1`                                 | Container counts                                               |

**Proxy / HTTPS**

| Variable                                 | Default            | Meaning                                                                           |
| ---------------------------------------- | ------------------ | --------------------------------------------------------------------------------- |
| `LISTEN_HTTP_PORT` / `LISTEN_HTTPS_PORT` | `80` / `443`       | Host ports                                                                        |
| `SITE_ADDRESS`                           | `:80`              | Caddy site; set to your domain to enable auto-HTTPS                               |
| `CERT_EMAIL`                             | empty              | `email you@x.com` for the ACME account                                            |
| `CERT_ACME_CA`                           | Let's Encrypt prod | ACME directory                                                                    |
| `CERT_ACME_DNS`                          | empty              | DNS-challenge: `acme_dns <provider> <api-key>`                                    |
| `TRUSTED_PROXIES`                        | `0.0.0.0/0`        | Proxies whose `X-Forwarded-For` is trusted — set `private_ranges` or your LB CIDR |
| `NUM_PROXIES`                            | empty (=1)         | Proxy hops in front of API (+1 per extra LB/CDN)                                  |
| `FILE_SIZE_LIMIT`                        | `5242880`          | Max upload size in bytes (5 MB)                                                   |

**PostgreSQL**

| Variable                     | Default                                                                              |
| ---------------------------- | ------------------------------------------------------------------------------------ |
| `PGHOST`                     | `plane-db`                                                                           |
| `PGDATABASE` / `POSTGRES_DB` | `plane`                                                                              |
| `POSTGRES_USER`              | `plane`                                                                              |
| `POSTGRES_PASSWORD`          | `plane` — **change**                                                                 |
| `POSTGRES_PORT`              | `5432`                                                                               |
| `PGDATA`                     | `/var/lib/postgresql/data`                                                           |
| `DATABASE_URL`               | empty → built from the above; if set, it wins: `postgresql://user:pass@host:5432/db` |

**Redis**

| Variable                    | Default                                              |
| --------------------------- | ---------------------------------------------------- |
| `REDIS_HOST` / `REDIS_PORT` | `plane-redis` / `6379`                               |
| `REDIS_URL`                 | empty → `redis://plane-redis:6379/`                  |
| `REDIS_SSL_CERT_REQS`       | `required` (for `rediss://`)                         |
| `REDIS_SSL_CA_CERTS`        | empty — CA path inside the container for private CAs |

**RabbitMQ**

| Variable                              | Default                                                          |
| ------------------------------------- | ---------------------------------------------------------------- |
| `RABBITMQ_HOST` / `RABBITMQ_PORT`     | `plane-mq` / `5672`                                              |
| `RABBITMQ_USER` / `RABBITMQ_PASSWORD` | `plane` / `plane` — **change**                                   |
| `RABBITMQ_VHOST`                      | `plane`                                                          |
| `AMQP_URL`                            | empty → built from the above: `amqp://user:pass@host:5672/vhost` |

**File storage**

| Variable                                      | Default                   | Meaning                                |
| --------------------------------------------- | ------------------------- | -------------------------------------- |
| `USE_MINIO`                                   | `1`                       | `1` = bundled MinIO, `0` = external S3 |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | generated by installer    | MinIO root creds or your S3 keys       |
| `AWS_REGION`                                  | empty                     | e.g. `us-east-1` for S3                |
| `AWS_S3_ENDPOINT_URL`                         | `http://plane-minio:9000` | S3 endpoint                            |
| `AWS_S3_BUCKET_NAME`                          | `uploads`                 | Bucket (auto-created on MinIO)         |
| `MINIO_ENDPOINT_SSL`                          | `0`                       | `1` when the site is served over HTTPS |

**Rate limits & webhooks**

| Variable                                          | Default                                                        |
| ------------------------------------------------- | -------------------------------------------------------------- |
| `API_KEY_RATE_LIMIT`                              | `60/minute` per API key                                        |
| `AUTHENTICATION_RATE_LIMIT`                       | `10/minute` per IP on login endpoints                          |
| `WEB_ASSET_RATE_LIMIT` / `ADMIN_ASSET_RATE_LIMIT` | `3000` req/min/IP (raise if users behind one NAT see HTTP 429) |
| `WEBHOOK_ALLOWED_IPS`                             | empty — CIDRs allowed as webhook targets despite being private |
| `WEBHOOK_ALLOWED_HOSTS`                           | empty — hostnames that bypass the private-IP SSRF check        |

**Not in `plane.env` — set in God mode instead** (stored in the `instance_configurations` table): SMTP (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_FROM`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`), sign-up/sign-in toggles (`ENABLE_SIGNUP`, `ENABLE_EMAIL_PASSWORD`, `ENABLE_MAGIC_LINK_LOGIN`, `DISABLE_WORKSPACE_CREATION`), OAuth (`GOOGLE_CLIENT_ID/SECRET`, `GITHUB_CLIENT_ID/SECRET`, `GITHUB_ORGANIZATION_ID`, `GITLAB_HOST/CLIENT_ID/SECRET`, `GITEA_HOST/CLIENT_ID/SECRET`), `UNSPLASH_ACCESS_KEY`, `LLM_PROVIDER`/`LLM_MODEL`/`LLM_API_KEY`. (If you do put these in the API's environment, the API reads them on boot — but God mode is the supported way.)

---

## 6. First-run configuration (God mode)

1. Go to `https://plane.example.com/god-mode/`.
2. **"Let's secure your instance"** — enter your email + password. This user becomes the **instance admin** (`instance_admins` table). Do this immediately after first start, before anyone else finds the URL.
   - Lost access? `docker compose -f plane-app/docker-compose.yaml exec api python manage.py create_instance_admin you@example.com`
3. **General** — instance name, telemetry on/off.
4. **Email** — enable "Secure emails from your own instance", fill Host / Port / Sender / Security (TLS for 587, SSL for 465) / Username / Password → **Send test email**.
   - Test from CLI: `docker compose -f plane-app/docker-compose.yaml exec worker python manage.py test_email someone@example.com`
5. **Authentication** — choose sign-up open/closed, unique-code (magic link; needs SMTP), password login, and configure Google / GitHub / GitLab / Gitea.
   OAuth callback URLs to register with the provider (check the exact value shown in God mode):
   - Google: `https://plane.example.com/auth/google/callback/`
   - GitHub: `https://plane.example.com/auth/github/callback/`
   - GitLab: `https://plane.example.com/auth/gitlab/callback/`
   - Gitea: `https://plane.example.com/auth/gitea/callback/`
   - For sign-in on published boards (Space), also register `https://plane.example.com/auth/spaces/<provider>/callback/` for Google, GitHub and GitLab.
6. **Workspaces** — optionally restrict workspace creation to admins.
7. **Images** — Unsplash key (optional).

Useful admin CLI commands (run inside the `api` container):

| Command                                          | Purpose                        |
| ------------------------------------------------ | ------------------------------ |
| `python manage.py create_instance_admin <email>` | Make a user instance admin     |
| `python manage.py reset_password <email>`        | Reset a user's password        |
| `python manage.py activate_user <email>`         | Re-activate a deactivated user |
| `python manage.py test_email <to>`               | SMTP test (run in `worker`)    |
| `python manage.py clear_cache`                   | Flush Redis cache              |
| `python manage.py create_bucket`                 | (Re)create the MinIO bucket    |

---

## 7. Set up the app for your team

Recommended order (from docs.plane.so → Workspaces):

1. **Create a workspace** at `https://plane.example.com/` — name, URL slug, timezone. One workspace per organisation is recommended.
2. **Decide structure** — projects (and Teamspaces if you have many teams) before inviting people.
3. **Invite members** with roles: **Admin (20)**, **Member (15)**, **Guest (5)**. Keep admin access small. Project roles are separate from workspace roles.
4. **Create projects** — name, **Project ID** (≤10 chars, prefix for work items like `WEB-123`), Public/Private, lead.
5. **Per project** — configure States (groups: Backlog / Unstarted / Started / Completed / Cancelled), Labels, Estimates, and enable features: Cycles, Modules, Views, Pages, Intake.
6. **Import** existing work (Jira/Asana/Linear/ClickUp importers vary by edition) — bring only active items.
7. **API & webhooks** (optional):
   - API: `https://plane.example.com/api/v1/workspaces/<slug>/projects/`, header `X-API-Key: plane_api_...`. Create a token under Profile settings → Personal Access Tokens. 60 req/min per key, cursor pagination (`per_page` ≤100, `cursor`).
   - Webhooks: Workspace settings → Webhooks. Verify `X-Plane-Signature` (HMAC-SHA256 of body with the secret). Private/localhost targets are refused unless listed in `WEBHOOK_ALLOWED_IPS/HOSTS`.
   - MCP server for AI tools: `uvx plane-mcp-server stdio` with `PLANE_API_KEY`, `PLANE_WORKSPACE_SLUG`, `PLANE_BASE_URL=https://plane.example.com`.

---

## 8. Database: what you need to set up

### 8.1 What you actually do

**Option A — bundled Postgres (default):** nothing. `plane-db` creates database `plane`, user `plane`; `migrator` creates every table.

**Option B — external/managed Postgres (recommended for serious production: RDS, Cloud SQL, Azure, Supabase, your own server):**

```sql
-- PostgreSQL 15+ recommended (bundled is 15.7)
CREATE USER plane WITH PASSWORD 'strong-password';
CREATE DATABASE plane OWNER plane;
-- the plane user must be able to create tables/indexes in it (owner covers this)
```

Then in `plane.env`:

```dotenv
DATABASE_URL=postgresql://plane:strong-password@db.example.internal:5432/plane
```

and comment out the `plane-db` service in `plane-app/docker-compose.yaml` (and remove it from `depends_on`). Rules from the docs: **never use `localhost`** as host (inside a container that's the container itself — the migrator will exit with status 1), and avoid special characters in the password (or URL-encode them). Allow enough connections (bundled uses `max_connections=1000`; plan ≥200 for a small team).

Start Plane → the migrator runs `manage.py migrate` → all tables exist.

### 8.2 How many tables, and which

- **96 Plane tables** (Django models in `apps/api/plane/db/models/` + `apps/api/plane/license/models/`), built by **125 migrations** in `apps/api/plane/db/migrations/` (+ 6 in `license`).
- **~15 framework tables**: `django_migrations`, `django_content_type`, `auth_permission`, `auth_group`, `auth_group_permissions`, `users_groups`, `users_user_permissions`, `django_session`, and 6 `django_celery_beat_*` tables.

Grouped overview (full column lists in [SELF_HOSTING_DB_SCHEMA.md](SELF_HOSTING_DB_SCHEMA.md)):

| Area                    | Tables                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Users & auth (9)        | `users`, `profiles`, `accounts` (OAuth links), `sessions`, `devices`, `device_sessions`, `social_login_connections`, `api_tokens`, `api_activity_logs`                                                                                                                                                                                                                                                                                                                                                                           |
| Instance / God mode (4) | `instances`, `instance_admins`, `instance_configurations` (SMTP, OAuth, toggles), `changelogs`                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Workspaces (13)         | `workspaces`, `workspace_members`, `workspace_member_invites`, `teams`, `workspace_themes`, `workspace_user_properties`, `workspace_user_links`, `workspace_home_preferences`, `workspace_user_preferences`, `user_favorites`, `user_recent_visits`, `stickies`, `analytic_views`                                                                                                                                                                                                                                                |
| Projects (8)            | `projects`, `project_members`, `project_member_invites`, `project_identifiers`, `project_deploy_boards`, `project_public_members`, `project_user_properties`, `deploy_boards`                                                                                                                                                                                                                                                                                                                                                    |
| Work items (34)         | `issues`, `issue_assignees`, `issue_labels`, `issue_relations`, `issue_blockers`, `issue_mentions`, `issue_links`, `issue_attachments`, `issue_activities`, `issue_comments`, `issue_sequences`, `issue_subscribers`, `issue_reactions`, `comment_reactions`, `issue_votes`, `issue_versions`, `issue_description_versions`, `issue_types`, `project_issue_types`, `draft_issues` (+ `_assignees`, `_labels`, `_modules`, `_cycles`), `descriptions`, `description_versions`, `states`, `labels`, `estimates`, `estimate_points` |
| Cycles & modules (8)    | `cycles`, `cycle_issues`, `cycle_user_properties`, `modules`, `module_members`, `module_issues`, `module_links`, `module_user_properties`                                                                                                                                                                                                                                                                                                                                                                                        |
| Intake (2)              | `intakes`, `intake_issues`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Pages (5)               | `pages`, `page_logs`, `page_labels`, `project_pages`, `page_versions`                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Views (1)               | `issue_views`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| Notifications (3)       | `notifications`, `user_notification_preferences`, `email_notification_logs`                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Files (1)               | `file_assets` (metadata; the bytes live in MinIO/S3)                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Webhooks (3)            | `webhooks`, `webhook_logs`, `project_webhooks`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Import/export (2)       | `importers`, `exporters`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Legacy integrations (7) | `integrations`, `workspace_integrations`, `github_repositories`, `github_repository_syncs`, `github_issue_syncs`, `github_comment_syncs`, `slack_project_syncs`                                                                                                                                                                                                                                                                                                                                                                  |

Core relationships:

```
users ─┬─< workspace_members >── workspaces ──< projects ──< project_members >── users
       │                              │              │
       │                              │              ├──< states, labels, estimates ──< estimate_points
       │                              │              ├──< cycles  ──< cycle_issues  >──┐
       │                              │              ├──< modules ──< module_issues >──┤
       │                              │              ├──< pages (via project_pages)    │
       │                              │              └──< issues >─────────────────────┘
       │                              │                    ├── state_id → states, parent_id → issues
       │                              │                    ├──< issue_assignees >── users
       │                              │                    ├──< issue_labels >── labels
       │                              │                    ├──< issue_comments, issue_activities,
       │                              │                    │    issue_attachments, issue_links …
       └── instance_admins ── instances ── instance_configurations
```

Conventions: every table's PK is `id uuid`; almost every table has `created_at`, `updated_at`, `created_by_id`, `updated_by_id` and `deleted_at` (soft delete); project-scoped tables carry both `project_id` and `workspace_id`.

**Never edit the schema by hand.** Upgrades ship new migrations; manual changes will break them.

### 8.3 Other stateful services

| Service        | Bundled                          | External option                                                                                                                                                                                                                                                      |
| -------------- | -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Redis/Valkey   | `plane-redis`                    | `REDIS_URL=redis://host:6379/0` (or `rediss://` for TLS)                                                                                                                                                                                                             |
| RabbitMQ       | `plane-mq` (vhost `plane`)       | `AMQP_URL=amqp://user:pass@host:5672/plane` — create the user + vhost first                                                                                                                                                                                          |
| Object storage | `plane-minio` (bucket `uploads`) | `USE_MINIO=0` + `AWS_*` vars. Bucket must exist, keys need `s3:GetObject` + `s3:PutObject` (+ `DeleteObject`), and the bucket needs a **CORS policy** allowing `GET, PUT, POST, DELETE, HEAD` from `https://plane.example.com` (browser uploads use presigned URLs). |

When switching to an external service, comment out the bundled container in `plane-app/docker-compose.yaml`.

---

## 9. HTTPS and reverse proxy options

**A. Bundled Caddy does HTTPS (simplest)** — section 4.4: `SITE_ADDRESS=plane.example.com`, `CERT_EMAIL=email you@x.com`, ports 80+443 reachable, DNS pointing at the server. Certificates are stored in the `proxy_data` volume and renewed automatically.

**B. Your own Nginx/Traefik/Cloudflare in front:**

- Keep the bundled proxy on internal ports: `LISTEN_HTTP_PORT=8080`, `LISTEN_HTTPS_PORT=8443`, `SITE_ADDRESS=:80`.
- Point your proxy at `http://127.0.0.1:8080`. Set `WEB_URL`/`CORS_ALLOWED_ORIGINS` to the public `https://` URL, `MINIO_ENDPOINT_SSL=1`, `TRUSTED_PROXIES=private_ranges` (or your proxy's IP), `NUM_PROXIES=2`.
- Must-haves: WebSocket upgrade (for `/live/`), `client_max_body_size` ≥ your `FILE_SIZE_LIMIT`.

```nginx
server {
    listen 443 ssl http2;
    server_name plane.example.com;
    ssl_certificate     /etc/letsencrypt/live/plane.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/plane.example.com/privkey.pem;
    client_max_body_size 50M;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }
}
```

Routing the bundled proxy does (from `apps/proxy/Caddyfile.ce`), in case you replace it completely:

| Path                             | Upstream           |
| -------------------------------- | ------------------ |
| `/spaces/*`                      | `space:3000`       |
| `/god-mode/*`                    | `admin:3000`       |
| `/live/*`                        | `live:3000`        |
| `/api/*`, `/auth/*`, `/static/*` | `api:8000`         |
| `/uploads/*` (bucket name)       | `plane-minio:9000` |
| `/*`                             | `web:3000`         |

---

## 10. Operations

### Logs

```bash
./setup.sh logs                                     # menu per service
docker compose -f plane-app/docker-compose.yaml logs -f api worker
docker compose -f plane-app/docker-compose.yaml logs -f admin live   # not in the menu
```

### Backup (do this on a schedule)

```bash
./setup.sh backup        # services must be RUNNING
# → plane-app/backup/<timestamp>/{pgdata,uploads,redisdata,rabbitmq_data}.tar.gz
```

Copy the backup folder off the server (S3, another host). Extra safety: a logical dump too:

```bash
docker compose -f plane-app/docker-compose.yaml exec -T plane-db pg_dump -U plane plane | gzip > plane-$(date +%F).sql.gz
```

Cron example (daily 02:00): `0 2 * * * cd /root/plane-selfhost && ./setup.sh backup >> backup.log 2>&1`

### Restore

```bash
# Plane installed, started once, then stopped (volumes exist); jq installed
curl -fsSL -o restore.sh https://github.com/makeplane/plane/releases/latest/download/restore.sh
chmod +x restore.sh
./restore.sh /path/to/plane-app/backup/<timestamp>
./setup.sh start
```

### Upgrade

```bash
./setup.sh backup                                   # always first
curl -fsSL -o setup.sh https://github.com/makeplane/plane/releases/latest/download/setup.sh
./setup.sh upgrade                                  # stops, fetches new compose + env (old kept as backup)
# review plane-app/plane.env — your custom values must still be there
./setup.sh start                                    # migrator applies new migrations
```

### Scale

Raise `API_REPLICAS`, `WORKER_REPLICAS`, `GUNICORN_WORKERS`, `WEB_REPLICAS` in `plane.env`, then `./setup.sh restart`. Keep `BEAT_WORKER_REPLICAS=1` (one scheduler only). Move Postgres/Redis/S3 to managed services before going multi-node.

---

## 11. Troubleshooting

| Symptom                                                           | Fix                                                                                                                                        |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| "Error during Docker Compose execution. Please check permissions" | Run as root/sudo; install the `docker compose` plugin (not old `docker-compose`).                                                          |
| `migrator` exited with status 1                                   | External DB unreachable — don't use `localhost`; check `DATABASE_URL`, firewall, password chars. `docker compose ... logs migrator`.       |
| API logs "Waiting for database migrations…" forever               | Migrator failed — read its logs.                                                                                                           |
| Blank page / CORS errors in browser                               | `WEB_URL` and `CORS_ALLOWED_ORIGINS` must exactly match the URL in the browser (scheme + host + port). Restart after changing.             |
| Images/attachments don't load or upload fails                     | `MINIO_ENDPOINT_SSL=1` when on HTTPS; for S3 check the bucket CORS policy and keys; raise `FILE_SIZE_LIMIT` (and your proxy's body limit). |
| No HTTPS certificate                                              | DNS A record must point to the server, ports 80+443 open, `SITE_ADDRESS` = domain, `CERT_EMAIL` set. Check `logs proxy`.                   |
| Invite / magic-link emails not arriving                           | Configure SMTP in God mode; run `test_email` in the worker; check `logs worker`.                                                           |
| Page editor not syncing in real time                              | `live` container running? `LIVE_SERVER_SECRET_KEY` set? WebSocket upgrade allowed by your proxy for `/live/`.                              |
| HTTP 429 on page load                                             | Many users behind one NAT — raise `WEB_ASSET_RATE_LIMIT`; set `TRUSTED_PROXIES`/`NUM_PROXIES` correctly behind a load balancer.            |
| Everyone was logged out                                           | `SECRET_KEY` changed.                                                                                                                      |

---

## 12. Production hardening checklist

- [ ] `SECRET_KEY`, `LIVE_SERVER_SECRET_KEY`, `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD` set to random values (API logs a critical warning if the placeholder secret is used).
- [ ] HTTPS on; `WEB_URL` uses `https://`; `MINIO_ENDPOINT_SSL=1`.
- [ ] Instance admin claimed at `/god-mode/` right after first start.
- [ ] Sign-up policy decided (close public sign-up if it's internal-only).
- [ ] SMTP working (test email sent).
- [ ] Only ports 22/80/443 exposed; Postgres/Redis/RabbitMQ/MinIO not published to the internet (the compose file doesn't publish them — keep it that way).
- [ ] `TRUSTED_PROXIES` narrowed from `0.0.0.0/0`.
- [ ] Daily backups copied off-server, and one restore tested.
- [ ] `APP_RELEASE` pinned to a version; upgrade deliberately, backup first.
- [ ] Server monitoring (disk space — `pgdata` and `uploads` grow).

---

## 13. Running this cloned source instead of release images

Only needed if you change Plane's code.

- **Production-like, built from source:** the repo-root `docker-compose.yml` builds every image from `apps/*`. Run `./setup.sh` at the repo root first (creates `.env` and `apps/api/.env` from the examples), set secrets, then `docker compose up -d --build`.
- **Or** use the installer's build option: `deployments/cli/community/install.sh` has a "build your own image" path that clones the repo and builds with `build.yml` (images tagged `myplane/*:local`).
- **Development:** `docker compose -f docker-compose-local.yml up` for the API stack (API on :8000), then `pnpm install && pnpm dev` (web :3000, admin :3001, space :3002, live :3100).

Remember Plane CE is **AGPL-3.0**: if you modify it and let users access it over a network, you must offer them your modified source.
