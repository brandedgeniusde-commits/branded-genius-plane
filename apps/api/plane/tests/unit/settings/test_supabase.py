# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Settings and SQL generation for running Plane on Supabase + Vercel."""

from datetime import timedelta

import pytest
from celery.schedules import crontab, schedule

from plane.settings.common import configure_database_connection
from plane.utils.supabase_sql import (
    admin_access_sql,
    crontab_to_cron,
    schedule_entries,
    schedule_sql,
    task_queue_sql,
)


@pytest.mark.unit
class TestDatabasePoolMode:
    def test_default_changes_nothing(self):
        assert configure_database_connection({"NAME": "plane"}, environ={}) == {"NAME": "plane"}

    def test_transaction_pooler(self):
        database = configure_database_connection(
            {"NAME": "plane"}, environ={"DATABASE_POOL_MODE": "transaction", "DATABASE_CONN_MAX_AGE": "60"}
        )
        assert database["CONN_MAX_AGE"] == 0
        assert database["DISABLE_SERVER_SIDE_CURSORS"] is True
        assert database["OPTIONS"]["prepare_threshold"] is None

    def test_session_pooler_with_persistent_connections(self):
        database = configure_database_connection(
            {"NAME": "plane"}, environ={"DATABASE_POOL_MODE": "session", "DATABASE_CONN_MAX_AGE": "60"}
        )
        assert database["CONN_MAX_AGE"] == 60
        assert database["CONN_HEALTH_CHECKS"] is True
        assert "OPTIONS" not in database

    def test_invalid_values_are_ignored(self):
        database = configure_database_connection(
            {"NAME": "plane"}, environ={"DATABASE_POOL_MODE": "bogus", "DATABASE_CONN_MAX_AGE": "abc"}
        )
        assert database == {"NAME": "plane"}


@pytest.mark.unit
class TestCronConversion:
    @pytest.mark.parametrize(
        "entry_schedule, expected",
        [
            (crontab(minute="*/5"), "*/5 * * * *"),
            (crontab(hour=0, minute=0), "0 0 * * *"),
            (crontab(hour=3, minute=45), "45 3 * * *"),
            (crontab(minute=10), "10 * * * *"),
            (schedule(run_every=timedelta(minutes=360)), "0 */6 * * *"),
            (schedule(run_every=timedelta(minutes=5)), "*/5 * * * *"),
            (schedule(run_every=timedelta(minutes=60)), "0 * * * *"),
            (schedule(run_every=timedelta(days=1)), "0 0 * * *"),
            (schedule(run_every=timedelta(seconds=30)), "30 seconds"),
        ],
    )
    def test_conversion(self, entry_schedule, expected):
        assert crontab_to_cron(entry_schedule) == expected

    def test_inexact_interval_is_refused(self):
        with pytest.raises(ValueError):
            crontab_to_cron(schedule(run_every=timedelta(minutes=7 * 60)))

    def test_every_beat_entry_converts(self):
        from plane.celery import DATABASE_BACKEND_SCHEDULE, app

        beat = {**app.conf.beat_schedule, **DATABASE_BACKEND_SCHEDULE}
        entries = list(schedule_entries(beat))
        assert {task for _name, _cron, task in entries} == {entry["task"] for entry in beat.values()}

    def test_schedule_sql_quotes_task_names(self):
        sql = schedule_sql({"x": {"task": "it's", "schedule": crontab(minute=0)}})
        assert "select cron.schedule('plane-x', '0 * * * *', " in sql
        assert "values (''it''''s'')" in sql

    def test_every_task_is_scheduled_once(self):
        from plane.celery import DATABASE_BACKEND_SCHEDULE, app

        tasks = [entry["task"] for entry in {**app.conf.beat_schedule, **DATABASE_BACKEND_SCHEDULE}.values()]
        assert len(tasks) == len(set(tasks))

    def test_duplicate_task_is_refused(self):
        beat = {
            "a": {"task": "plane.x", "schedule": crontab(minute=0)},
            "b": {"task": "plane.x", "schedule": crontab(minute=30)},
        }
        with pytest.raises(ValueError, match="both schedule plane.x"):
            list(schedule_entries(beat))

    def test_schedule_sql_removes_only_stale_plane_jobs(self):
        sql = schedule_sql({"x": {"task": "plane.x", "schedule": crontab(minute=0)}}, "plane")
        assert "where jobname like 'plane-%' and command like '%plane.task_queue%'" in sql
        assert "jobname not in ('plane-task-runner', 'plane-task-runner-cleanup', 'plane-x')" in sql

    def test_task_queue_sql_calls_runner_only_with_due_work(self):
        sql = task_queue_sql("plane", "plane_app")
        assert "status = 'queued' and run_at <= now()" in sql
        assert "status = 'running' and locked_until < now()" in sql
        assert "if not plane.plane_task_queue_has_due_work() then" in sql
        assert "select cron.schedule('plane-task-runner', '30 seconds', 'select plane.plane_task_runner_tick()')" in sql
        # The trigger only calls the runner for tasks that are due now.
        assert "referencing new table as inserted_jobs" in sql

    def test_task_queue_sql_sends_no_reusable_secret(self):
        sql = task_queue_sql("plane", "plane_app")
        assert "plane_task_runner_secret" not in sql
        assert "'Bearer ' || token" in sql
        assert "sha256(convert_to(token, 'UTF8'))" in sql
        assert "interval '10 minutes'" in sql
        # Monitoring never reads pg_net's stored request headers.
        assert "headers from" not in sql and ".headers" not in sql

    def test_task_queue_sql_grants(self):
        sql = task_queue_sql("plane", "plane_app")
        assert "revoke all on function plane.plane_task_queue_has_due_work()" in sql
        assert "grant execute on function plane.plane_consume_runner_token(text) to plane_app;" in sql
        assert "grant execute on function plane.plane_task_queue_health() to plane_app;" in sql
        assert "grant execute" not in task_queue_sql("plane")

    def test_admin_access_sql(self):
        assert admin_access_sql("plane", "postgres") == (
            "grant usage, create on schema plane to postgres;\n"
            "grant select, insert, trigger on plane.task_queue to postgres;\n"
        )
        with pytest.raises(ValueError):
            admin_access_sql("plane", "postgres; drop table x")

    def test_generated_files_are_current(self):
        import os

        from plane.celery import DATABASE_BACKEND_SCHEDULE, app

        root = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..", "..", "supabase", "sql")
        with open(os.path.join(root, "002_plane_task_queue.sql"), encoding="utf-8") as handle:
            assert handle.read().endswith(task_queue_sql("plane", "plane_app"))
        with open(os.path.join(root, "003_plane_task_schedule.sql"), encoding="utf-8") as handle:
            beat = {**app.conf.beat_schedule, **DATABASE_BACKEND_SCHEDULE}
            assert handle.read().endswith(schedule_sql(beat, "plane"))
