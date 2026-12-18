# GitHub Actions: secrets for database migrations

The workflow [.github/workflows/supabase-migrate.yml](.github/workflows/supabase-migrate.yml)
("Supabase database migrations") is the only place the migration role `plane_migrator` is
used. It runs **manually only** (Actions → the workflow → Run workflow):

- `apply: false`: read-only connection check of both roles, plus the migration plan. Changes nothing.
- `apply: true`: applies Django's migrations (forward only), creates the cache table, keeps the Supabase Data API out of the `plane` schema, and finally verifies as `plane_app` that every table is in `plane` and nothing is pending.

To run the same from your own machine instead, see DEPLOYMENT_GUIDE.md §10.1.

The repository must be **your own** GitHub repository. Pushes to `makeplane/plane` are not possible.

## 1. Create the environment

Settings → Environments → **New environment** → `production`.

- **Required reviewers:** add yourself, so every run waits for an approval.
- **Deployment branches:** limit to the branch you deploy from, e.g. `main`.

Secrets and variables stored on the environment, not the repository, reach only jobs that
name the environment, and only after approval.

## 2. Environment secrets (encrypted)

| Secret                  | Value                                                                                                                                                |
| ----------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `MIGRATION_DB_PASSWORD` | password of `plane_migrator`                                                                                                                         |
| `DB_PASSWORD`           | password of `plane_app`. Used only by the read-only check that this role cannot reach `public.blog_posts`, `public.cities` and `public.local_pages`. |

Plane's migrations do not need `SECRET_KEY`, the Supabase secret key or the storage keys:
do not add them.

## 3. Environment variables (not secret)

| Variable            | Value                                                |
| ------------------- | ---------------------------------------------------- |
| `DB_HOST`           | `aws-1-ap-southeast-2.pooler.supabase.com`           |
| `DB_PORT`           | `5432`                                               |
| `DB_NAME`           | `postgres`                                           |
| `DB_SCHEMA`         | `plane`                                              |
| `DB_SSLMODE`        | `require`                                            |
| `DB_USER`           | `plane_app.wrdwiaknqvpqrdtzkqun`                     |
| `MIGRATION_DB_USER` | `plane_migrator.wrdwiaknqvpqrdtzkqun`                |
| `PROTECTED_TABLES`  | `public.blog_posts,public.cities,public.local_pages` |

Connection strings are built from these parts with the passwords URL-encoded, so each
password is stored once, in its secret, and may contain any character.

## 4. Setting them from a terminal (optional)

With the GitHub CLI, `gh secret set` asks for the value with hidden input. Nothing appears
in your shell history:

```powershell
gh secret set MIGRATION_DB_PASSWORD --env production
```

```powershell
gh secret set DB_PASSWORD --env production
```

```powershell
gh variable set DB_HOST --env production --body "aws-1-ap-southeast-2.pooler.supabase.com"
```

Repeat `gh variable set` for the other variables in the table.

## 5. What the workflow does not do

- It never runs on push or pull request, and never resets, flushes or drops anything.
- It does not install the task-queue cron jobs. `plane_migrator` has no rights on the
  `cron`, `net` and `vault` schemas (tested), and should not get them. Its last step
  (`manage.py supabase_admin_access`) grants `postgres` USAGE and CREATE on schema `plane`
  and SELECT, INSERT, TRIGGER on `plane.task_queue`, which is exactly what `002`/`003`
  need, because `postgres` is not a member of `plane_migrator`. Then run
  `supabase/sql/002_plane_task_queue.sql` and `003_plane_task_schedule.sql` once as
  `postgres` in the SQL editor (supabase/README.md). Re-run `003` after an upgrade that
  changes the schedule: it also removes Plane jobs that are no longer scheduled.
- It does not deploy. Vercel deploys from Git; the API build checks that no migration is
  pending and fails if one is, so run this workflow before merging a release that adds
  migrations.
