# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Prepare a Supabase database for Plane after `migrate`; safe to run on every deploy.

1. Closes the Data API on Plane's tables (supabase_lockdown).
2. With TASK_QUEUE_BACKEND=database: installs the task runner trigger and cron jobs, stores
   TASK_QUEUE_RUNNER_URL in Supabase Vault, and schedules the Celery beat jobs with
   Supabase Cron.

Needs a role with access to pg_cron, pg_net and Vault (single-role setups). With separate
roles (plane_migrator without those rights), run supabase/sql/002 and 003 as postgres
instead, after `manage.py supabase_admin_access`.
"""

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection

from plane.utils.supabase_sql import schedule_sql, task_queue_sql, vault_statements


class Command(BaseCommand):
    help = "Lock down the Data API and install Plane's task queue cron jobs on Supabase"

    def add_arguments(self, parser):
        parser.add_argument("--skip-lockdown", action="store_true")
        parser.add_argument("--skip-task-queue", action="store_true")

    def handle(self, *args, **options):
        if not options["skip_lockdown"]:
            call_command("supabase_lockdown", stdout=self.stdout)

        if options["skip_task_queue"] or settings.TASK_QUEUE_BACKEND != "database":
            self.stdout.write("TASK_QUEUE_BACKEND is not 'database'; task queue cron jobs not installed.")
            return

        import os

        runner_url = os.environ.get("TASK_QUEUE_RUNNER_URL", "").strip()
        if not runner_url:
            raise CommandError("Set TASK_QUEUE_RUNNER_URL to install the task queue jobs")
        if not runner_url.startswith("https://"):
            raise CommandError("TASK_QUEUE_RUNNER_URL must be an https:// URL")

        from plane.celery import DATABASE_BACKEND_SCHEDULE, app
        from plane.utils.database_url import runtime_role

        schema = getattr(settings, "DATABASE_SCHEMA", None) or "public"
        app_role = runtime_role(os.environ)
        with connection.cursor() as cursor:
            cursor.execute(task_queue_sql(schema, app_role))
            for sql, params in vault_statements(runner_url):
                cursor.execute(sql, params)
            cursor.execute(schedule_sql({**app.conf.beat_schedule, **DATABASE_BACKEND_SCHEDULE}, schema))
        self.stdout.write(self.style.SUCCESS("Installed the task runner trigger, Vault secret and cron jobs."))
