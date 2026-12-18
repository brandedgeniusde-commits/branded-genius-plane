# Supabase SQL for Plane

Plane's tables live in the `plane` schema and are created by Django migrations
(`manage.py migrate`, run as `plane_migrator`), not by these files. These files add what
Supabase needs on top. All are safe to re-run. None touches the `public` schema, its tables,
Storage, or any cron job not named `plane-*`.

| File                              | What it does                                                                                                                          | Run as                                         |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| `sql/001_plane_lockdown.sql`      | Keeps the Data API (`anon`/`authenticated`) out of the `plane` schema                                                                 | `manage.py supabase_lockdown` (migration role) |
| `sql/002_plane_task_queue.sql`    | Task runner: insert trigger, 30-second due-work check, one-time runner tokens, call records, health report, daily cleanup             | `postgres`, SQL editor                         |
| `sql/003_plane_task_schedule.sql` | Celery beat's schedule as Supabase Cron jobs that queue tasks in `plane.task_queue`; removes `plane-*` jobs no longer in the schedule | `postgres`, SQL editor                         |

## Order

1. Migrations, as the migration role: `bin/production_db.py migrate` (or the GitHub workflow).
   This also runs `manage.py supabase_admin_access`, which grants `postgres` USAGE and CREATE
   on schema `plane` and SELECT, INSERT, TRIGGER on `plane.task_queue`: exactly what 002 and
   003 need. Nothing else is granted.
2. Store the runner URL in Vault (SQL editor, as `postgres`):

   ```sql
   select vault.create_secret('https://plane-api-rho.vercel.app/api/internal/tasks/run/', 'plane_task_runner_url');
   ```

   To change it later: `select vault.update_secret(id, '<new url>') from vault.secrets where name = 'plane_task_runner_url';`
   The trailing slash is required. The URL is the API project's production domain, not the
   generated address of one deployment (those are behind Vercel's deployment protection).

3. Paste and run `002`, then `003`.
4. Check: `bin/production_db.py health`.

## How the runner is called

- **Immediately:** a trigger on `plane.task_queue` calls the runner after a statement queues a
  task that is due now (at most one call per 2 seconds). Delayed tasks do not cause a call.
- **Only when needed:** every 30 seconds `plane_task_runner_tick()` checks inside the database
  whether a task is due (queued and `run_at` reached, or running with an expired lease: the
  rule the runner uses to claim work). An idle queue makes no HTTP calls. A call still in
  flight is not duplicated. After failed calls the check backs off (30 s, 1, 2, 4, then every
  5 min) and resumes normally after the first success.
- **No reusable secret in pg_net:** each call carries a fresh random token (valid 10 minutes,
  single use, stored only as a SHA-256 hash in `plane.task_runner_token`). The API accepts it
  through `plane.plane_consume_runner_token()`. Reading pg_net's request queue therefore
  yields nothing an attacker can reuse. No Vault secret holds a password.
- **Recovery:** tasks whose run stopped (Vercel timeout, crash) are retried when their lease
  expires (`TASK_QUEUE_LEASE_SECONDS`, default 900), up to `TASK_QUEUE_MAX_ATTEMPTS` (3).

## Monitoring

`plane.plane_task_queue_health()` returns one row per check (`ok`/`warn`/`fail`): Vault URL
set, cron jobs active, backlog of due tasks (warn after 5 min, fail after 30), abandoned
tasks, failed tasks (24 h), failed runner calls (24 h; fail when the last three failed) and
failed cron runs (24 h). It reads call outcomes from `plane.task_runner_call`, never request
headers, tokens or Vault values. From your machine: `bin/production_db.py health` (exit code
1 on failure). In the SQL editor: `select * from plane.plane_task_queue_health();`

`plane_task_runner_cleanup()` runs daily at 04:30 UTC: it removes expired tokens, call records
older than 14 days and run logs of `plane-*` cron jobs older than 7 days.

## Regenerating

`002` and `003` are generated from the code. After changing the beat schedule in
`apps/api/plane/celery.py`, run `python manage.py export_supabase_sql` (defaults: schema
`plane`, app role `plane_app`). A test fails when the files are out of date, and the
generator refuses a schedule that runs the same task twice.
