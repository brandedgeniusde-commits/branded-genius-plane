# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
SQL that runs Plane's background work on Supabase (TASK_QUEUE_BACKEND=database).

- ``admin_access_sql`` (run as the migration role, which owns the schema): lets the
  Supabase administrator role (postgres) create the objects below next to
  ``task_queue`` and queue tasks from pg_cron.
- ``task_queue_sql`` (run as the administrator: needs pg_net, pg_cron and Vault):
  * a trigger that calls the API's task runner (pg_net) right after tasks that are due
    now are queued;
  * a pg_cron job that checks every 30 seconds, inside the database, whether any task is
    due (queued and ``run_at`` reached, or running with an expired lease, the same rule
    the runner uses to claim work) and only then calls the runner. An idle queue makes no
    HTTP calls; after failed calls the check backs off up to 5 minutes;
  * one-time runner tokens: each call carries a fresh random token, valid 10 minutes and
    stored only as a SHA-256 hash, so pg_net's request queue never holds a reusable secret;
  * monitoring: the outcome of every runner call is recorded, and
    ``plane_task_queue_health()`` reports backlog, abandoned and failed tasks, failed
    runner calls and failed cron runs, without reading any request headers.
- ``schedule_sql``: Celery beat's schedule as pg_cron jobs that queue the same tasks.

Celery beat's schedule in plane/celery.py stays the single source of truth.
"""

from datetime import timedelta

from celery.schedules import crontab, schedule

from plane.utils.database_url import SCHEMA_NAME

RUNNER_URL_SECRET = "plane_task_runner_url"
JOB_PREFIX = "plane-"
RUNNER_JOB = JOB_PREFIX + "task-runner"
CLEANUP_JOB = JOB_PREFIX + "task-runner-cleanup"
API_ROLES = ("anon", "authenticated", "service_role")


def _sql_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def crontab_to_cron(entry_schedule):
    """Return a pg_cron schedule for a Celery crontab or fixed-interval schedule."""
    if isinstance(entry_schedule, crontab):
        fields = (
            entry_schedule._orig_minute,
            entry_schedule._orig_hour,
            entry_schedule._orig_day_of_month,
            entry_schedule._orig_month_of_year,
            entry_schedule._orig_day_of_week,
        )
        return " ".join(str(field).replace(" ", "") for field in fields)
    if isinstance(entry_schedule, schedule):
        run_every = entry_schedule.run_every
        if not isinstance(run_every, timedelta):
            run_every = timedelta(seconds=float(run_every))
        seconds = int(run_every.total_seconds())
        if seconds <= 0:
            raise ValueError(f"Unsupported interval: {run_every}")
        if seconds < 60 and seconds == run_every.total_seconds():
            return f"{seconds} seconds"
        minutes, remainder = divmod(seconds, 60)
        if remainder == 0 and minutes < 60 and 60 % minutes == 0:
            return f"*/{minutes} * * * *"
        hours, remainder = divmod(minutes, 60)
        if remainder == 0 and hours < 24 and 24 % hours == 0:
            return f"0 */{hours} * * *" if hours > 1 else "0 * * * *"
        if remainder == 0 and hours % 24 == 0 and hours // 24 == 1:
            return "0 0 * * *"
        raise ValueError(f"Interval {run_every} has no exact cron equivalent; use a crontab schedule")
    raise ValueError(f"Unsupported schedule type: {type(entry_schedule).__name__}")


def _schema(schema):
    """A schema name safe to put in SQL unquoted (lowercase identifier)."""
    if not SCHEMA_NAME.match(schema or ""):
        raise ValueError(f"Invalid schema name: {schema!r}")
    return schema


def _role(role):
    if not SCHEMA_NAME.match(role or ""):
        raise ValueError(f"Invalid role name: {role!r}")
    return role


def schedule_entries(beat_schedule):
    """
    Yield (job_name, cron, task_name) for each beat entry.

    Each task may be scheduled once: two entries for the same task (as upstream Plane once
    had for delete_old_s3_link) would run it twice, so they are refused, not guessed at.
    """
    by_task = {}
    for entry_name, entry in sorted(beat_schedule.items()):
        if entry.get("args") or entry.get("kwargs"):
            raise ValueError(f"Beat entry {entry_name!r} has arguments; add them to the generated SQL")
        if entry["task"] in by_task:
            raise ValueError(
                f"Beat entries {by_task[entry['task']]!r} and {entry_name!r} both schedule {entry['task']}; "
                "remove one from plane/celery.py"
            )
        by_task[entry["task"]] = entry_name
        yield JOB_PREFIX + entry_name, crontab_to_cron(entry["schedule"]), entry["task"]


def schedule_sql(beat_schedule, schema="public"):
    schema = _schema(schema)
    entries = list(schedule_entries(beat_schedule))
    keep = ", ".join(_sql_literal(name) for name in [RUNNER_JOB, CLEANUP_JOB] + [e[0] for e in entries])
    lines = [
        "-- Celery beat schedule as Supabase Cron jobs (generated by `manage.py export_supabase_sql`).",
        f"-- Each job queues a task in {schema}.task_queue; the queue trigger then calls the task runner.",
        "-- Run as postgres after 002. Re-running replaces jobs with the same name. Times are UTC.",
        "",
        "-- Remove Plane jobs that are no longer in the schedule (only jobs named plane-* that queue",
        f"-- tasks in {schema}.task_queue; other cron jobs are never touched).",
        "select cron.unschedule(jobid) from cron.job",
        f" where jobname like 'plane-%' and command like '%{schema}.task_queue%'",
        f"   and jobname not in ({keep});",
        "",
    ]
    for job_name, cron, task_name in entries:
        command = f"insert into {schema}.task_queue (name) values ({_sql_literal(task_name)})"
        lines.append(f"select cron.schedule({_sql_literal(job_name)}, {_sql_literal(cron)}, {_sql_literal(command)});")
    lines.append("")
    return "\n".join(lines)


def admin_access_sql(schema="public", admin_role="postgres"):
    """Grants, run by the schema owner, that task_queue_sql needs when run as admin_role."""
    schema, admin_role = _schema(schema), _role(admin_role)
    return (
        f"grant usage, create on schema {schema} to {admin_role};\n"
        f"grant select, insert, trigger on {schema}.task_queue to {admin_role};\n"
    )


def runner_token_sql(schema="public"):
    """The one-time runner token table and the function the API uses to accept a token."""
    schema = _schema(schema)
    return f"""-- One-time runner tokens, as SHA-256 hashes.
create table if not exists {schema}.task_runner_token (
  token_hash bytea primary key,
  expires_at timestamptz not null
);
alter table {schema}.task_runner_token enable row level security;

-- Used by the API to accept a runner call: true once per valid, unexpired token.
create or replace function {schema}.plane_consume_runner_token(token text)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  consumed integer;
begin
  if token is null or length(token) <> 64 then
    return false;
  end if;
  delete from {schema}.task_runner_token
   where token_hash = sha256(convert_to(token, 'UTF8')) and expires_at > now();
  get diagnostics consumed = row_count;
  return consumed = 1;
end;
$$;
"""


def task_queue_sql(schema="public", app_role=None):
    schema = _schema(schema)
    app_grant = ""
    if app_role:
        app_role = _role(app_role)
        app_grant = (
            "-- The API (runtime role) checks runner tokens and reads the health report.\n"
            f"grant execute on function {schema}.plane_consume_runner_token(text) to {app_role};\n"
            f"grant execute on function {schema}.plane_task_queue_health() to {app_role};\n"
        )
    api_roles = ", ".join(_sql_literal(role) for role in API_ROLES)
    tables = f"{schema}.task_queue_kick, {schema}.task_runner_token, {schema}.task_runner_call"
    functions = (
        f"{schema}.plane_task_queue_has_due_work(), {schema}.plane_kick_task_runner(boolean, text), "
        f"{schema}.plane_task_queue_after_insert(), {schema}.plane_task_runner_tick(), "
        f"{schema}.plane_consume_runner_token(text), {schema}.plane_task_queue_health(), "
        f"{schema}.plane_task_runner_cleanup()"
    )
    return f"""-- Runs Plane's background task queue from Supabase (generated by `manage.py export_supabase_sql`).
-- Run as postgres, after the Django migrations and `manage.py supabase_admin_access`.
-- Requires pg_net, pg_cron and Supabase Vault (secret {RUNNER_URL_SECRET}). Safe to re-run.
--
-- * A trigger calls the task runner right after a statement queues tasks that are due now.
-- * Every 30 seconds a pg_cron job checks inside the database whether any task is due
--   (queued and run_at reached, or running with an expired lease) and only then calls the
--   runner: an idle queue makes no HTTP calls. After failed calls it backs off (up to 5 min).
-- * Each call carries a fresh one-time token (valid 10 minutes, stored only as a SHA-256
--   hash): pg_net's request queue never holds a reusable secret.
-- * Every call's outcome is recorded; {schema}.plane_task_queue_health() reports problems.

create extension if not exists pg_net;
create extension if not exists pg_cron;

-- Earlier versions sent a static secret from Vault; their kick function is replaced below.
drop function if exists {schema}.plane_kick_task_runner(boolean);

-- When the runner was last called (throttling and back-off).
create table if not exists {schema}.task_queue_kick (
  id integer primary key check (id = 1),
  last_kick timestamptz not null default 'epoch'
);
insert into {schema}.task_queue_kick (id) values (1) on conflict (id) do nothing;

{runner_token_sql(schema)}
-- Every runner call and its outcome (pg_net itself keeps responses for a few hours only).
create table if not exists {schema}.task_runner_call (
  request_id bigint primary key,
  called_at timestamptz not null default now(),
  reason text not null,
  status_code integer,
  timed_out boolean,
  error text,
  checked_at timestamptz
);
create index if not exists task_runner_call_called_at_idx on {schema}.task_runner_call (called_at);

alter table {schema}.task_queue_kick enable row level security;
alter table {schema}.task_runner_call enable row level security;

-- True when the runner has work: the same rule plane.utils.task_queue uses to claim jobs.
create or replace function {schema}.plane_task_queue_has_due_work()
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (select 1 from {schema}.task_queue where status = 'queued' and run_at <= now())
      or exists (select 1 from {schema}.task_queue where status = 'running' and locked_until < now());
$$;

-- POSTs to the runner URL from Vault with a fresh one-time token. Without force, at most one
-- call per 2 seconds, and concurrent callers never wait on each other. Returns pg_net's id.
create or replace function {schema}.plane_kick_task_runner(force boolean default false, reason text default 'manual')
returns bigint
language plpgsql
security definer
set search_path = ''
as $$
declare
  runner_url text;
  token text;
  request_id bigint;
  kicked integer;
begin
  -- Recreate the throttle row if someone deleted it.
  insert into {schema}.task_queue_kick (id) values (1) on conflict (id) do nothing;
  if force then
    update {schema}.task_queue_kick set last_kick = now() where id = 1;
  else
    with due as (
      select id from {schema}.task_queue_kick
      where id = 1 and last_kick < now() - interval '2 seconds'
      for update skip locked
    )
    update {schema}.task_queue_kick k set last_kick = now() from due where k.id = due.id;
    get diagnostics kicked = row_count;
    if kicked = 0 then
      return null;
    end if;
  end if;

  select decrypted_secret into runner_url
    from vault.decrypted_secrets where name = {_sql_literal(RUNNER_URL_SECRET)};
  if runner_url is null then
    raise warning 'plane_kick_task_runner: Vault secret {RUNNER_URL_SECRET} is not set';
    return null;
  end if;

  -- 64 hex characters from two random UUIDs (244 random bits).
  token := replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
  insert into {schema}.task_runner_token (token_hash, expires_at)
    values (sha256(convert_to(token, 'UTF8')), now() + interval '10 minutes');

  request_id := net.http_post(
    url := runner_url,
    body := jsonb_build_object('reason', reason),
    headers := jsonb_build_object('Authorization', 'Bearer ' || token, 'Content-Type', 'application/json'),
    timeout_milliseconds := 300000
  );
  insert into {schema}.task_runner_call (request_id, reason) values (request_id, reason);
  return request_id;
end;
$$;

-- Queueing a task must never fail because the runner could not be called: the 30-second
-- check picks the task up anyway. Delayed tasks (run_at in the future) wait for that check.
create or replace function {schema}.plane_task_queue_after_insert()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if exists (select 1 from inserted_jobs where status = 'queued' and run_at <= now()) then
    begin
      perform {schema}.plane_kick_task_runner(false, 'queued');
    exception when others then
      raise warning 'plane_task_queue_after_insert: %', sqlerrm;
    end;
  end if;
  return null;
end;
$$;

create or replace trigger plane_task_queue_kick
  after insert on {schema}.task_queue
  referencing new table as inserted_jobs
  for each statement execute function {schema}.plane_task_queue_after_insert();

-- Run by pg_cron every 30 seconds: records finished calls, then calls the runner only when
-- work is due, no call is in flight, and any back-off after failed calls has passed.
create or replace function {schema}.plane_task_runner_tick()
returns text
language plpgsql
security definer
set search_path = ''
as $$
declare
  failures integer;
  last_call timestamptz;
begin
  update {schema}.task_runner_call c
     set status_code = r.status_code, timed_out = r.timed_out, error = left(r.error_msg, 500), checked_at = now()
    from net._http_response r
   where r.id = c.request_id and c.checked_at is null;
  update {schema}.task_runner_call
     set error = 'no response recorded by pg_net', checked_at = now()
   where checked_at is null and called_at < now() - interval '10 minutes';

  if not {schema}.plane_task_queue_has_due_work() then
    return 'idle';
  end if;

  -- A call still in flight (timeout 300 s) picks the work up.
  if exists (
    select 1 from {schema}.task_runner_call
     where checked_at is null and called_at > now() - interval '330 seconds'
  ) then
    return 'runner busy';
  end if;

  select count(*) into failures from {schema}.task_runner_call
   where checked_at is not null
     and not coalesce(status_code between 200 and 299, false)
     and called_at > coalesce(
       (select max(called_at) from {schema}.task_runner_call where status_code between 200 and 299),
       '-infinity');
  if failures > 0 then
    select last_kick into last_call from {schema}.task_queue_kick where id = 1;
    if last_call > now() - least(interval '30 seconds' * power(2, least(failures, 6) - 1), interval '5 minutes') then
      return 'backing off';
    end if;
  end if;

  perform {schema}.plane_kick_task_runner(true, 'due');
  return 'called';
end;
$$;

-- Health report: one row per check, status ok / warn / fail. Never reads request headers,
-- tokens or Vault values.
create or replace function {schema}.plane_task_queue_health()
returns table (check_name text, status text, detail text)
language plpgsql
security definer
set search_path = ''
as $$
#variable_conflict use_column
declare
  n integer;
  bad integer;
  oldest interval;
  last_name text;
  last_error text;
  recent_failed integer;
begin
  check_name := 'runner_url';
  if exists (select 1 from vault.secrets where name = {_sql_literal(RUNNER_URL_SECRET)}) then
    status := 'ok'; detail := 'Vault secret {RUNNER_URL_SECRET} is set';
  else
    status := 'fail'; detail := 'Vault secret {RUNNER_URL_SECRET} is missing: no task can run';
  end if;
  return next;

  check_name := 'cron_jobs';
  select count(*) filter (where jobname = {_sql_literal(RUNNER_JOB)} and active), count(*)
    into n, bad from cron.job where jobname like 'plane-%';
  status := case when n = 1 then 'ok' else 'fail' end;
  detail := format('%s Plane cron jobs; runner check %s', bad,
                   case when n = 1 then 'active' else 'missing or inactive' end);
  return next;

  check_name := 'backlog';
  select count(*), now() - min(run_at) into n, oldest
    from {schema}.task_queue where status = 'queued' and run_at <= now();
  status := case when n = 0 or oldest < interval '5 minutes' then 'ok'
                 when oldest < interval '30 minutes' then 'warn' else 'fail' end;
  detail := case when n = 0 then 'no tasks waiting'
                 else format('%s tasks due, oldest waiting %s', n, date_trunc('second', oldest)) end;
  return next;

  check_name := 'abandoned';
  select count(*) into n from {schema}.task_queue where status = 'running' and locked_until < now();
  status := case when n = 0 then 'ok' else 'warn' end;
  detail := case when n = 0 then 'none'
                 else format('%s tasks whose run stopped before finishing; they are retried', n) end;
  return next;

  check_name := 'failed_tasks_24h';
  select count(*) into n from {schema}.task_queue
   where status = 'failed' and finished_at > now() - interval '24 hours';
  select name into last_name from {schema}.task_queue
   where status = 'failed' and finished_at > now() - interval '24 hours' order by finished_at desc limit 1;
  status := case when n = 0 then 'ok' else 'warn' end;
  detail := case when n = 0 then 'none' else format('%s failed, latest %s', n, last_name) end;
  return next;

  check_name := 'runner_calls_24h';
  select count(*),
         count(*) filter (where checked_at is not null and not coalesce(status_code between 200 and 299, false))
    into n, bad from {schema}.task_runner_call where called_at > now() - interval '24 hours';
  select count(*) into recent_failed from (
    select status_code from {schema}.task_runner_call where checked_at is not null
     order by called_at desc limit 3) last_three
   where not coalesce(status_code between 200 and 299, false);
  select coalesce('HTTP ' || status_code::text, '') || case when timed_out then ' timed out' else '' end
         || coalesce(' ' || error, '')
    into last_error from {schema}.task_runner_call
   where checked_at is not null and not coalesce(status_code between 200 and 299, false)
   order by called_at desc limit 1;
  status := case when recent_failed = 3 then 'fail' when bad > 0 then 'warn' else 'ok' end;
  detail := format('%s calls, %s failed', n, bad) || coalesce('; last failure: ' || trim(last_error), '');
  return next;

  check_name := 'cron_failures_24h';
  select count(*), max(left(d.return_message, 200)) into n, last_error
    from cron.job_run_details d join cron.job j on j.jobid = d.jobid
   where j.jobname like 'plane-%' and d.status = 'failed' and d.start_time > now() - interval '24 hours';
  status := case when n = 0 then 'ok' else 'warn' end;
  detail := case when n = 0 then 'none' else format('%s failed runs; %s', n, last_error) end;
  return next;
end;
$$;

-- Daily housekeeping: expired tokens, old call records, and old run logs of Plane's cron jobs.
create or replace function {schema}.plane_task_runner_cleanup()
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from {schema}.task_runner_token where expires_at < now();
  delete from {schema}.task_runner_call where called_at < now() - interval '14 days';
  delete from cron.job_run_details
   where jobid in (select jobid from cron.job where jobname like 'plane-%')
     and end_time < now() - interval '7 days';
end;
$$;

-- Nothing here is for Supabase's API roles or for PUBLIC.
revoke all on {tables} from public;
revoke all on function {functions} from public;
do $$
declare
  api_role text;
begin
  foreach api_role in array array[{api_roles}] loop
    if exists (select 1 from pg_roles where rolname = api_role) then
      execute format('revoke all on {tables} from %I', api_role);
      execute format('revoke all on function {functions} from %I', api_role);
    end if;
  end loop;
end;
$$;
{app_grant}
select cron.schedule({_sql_literal(RUNNER_JOB)}, '30 seconds', 'select {schema}.plane_task_runner_tick()');
select cron.schedule({_sql_literal(CLEANUP_JOB)}, '30 4 * * *', 'select {schema}.plane_task_runner_cleanup()');
"""


def vault_statements(runner_url):
    """(sql, params) pairs that create or update the runner URL in Supabase Vault."""
    return [
        ("select vault.update_secret(id, %s) from vault.secrets where name = %s", [runner_url, RUNNER_URL_SECRET]),
        (
            "select vault.create_secret(%s, %s) where not exists (select 1 from vault.secrets where name = %s)",
            [runner_url, RUNNER_URL_SECRET, RUNNER_URL_SECRET],
        ),
    ]
