# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Report the health of the Postgres task queue and its Supabase runner (read-only).

Prints plane_task_queue_health() from supabase/sql/002: Vault configuration, cron jobs,
backlog of due tasks, abandoned and failed tasks, failed runner calls and failed cron runs.
Never prints tokens, headers or Vault values. Exits 1 if a check fails (also on warnings
with --strict), so it can drive an alert.
"""

from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction


class Command(BaseCommand):
    help = "Report the health of the task queue and its runner"

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Exit 1 on warnings too")

    def handle(self, *args, **options):
        schema = getattr(settings, "DATABASE_SCHEMA", None) or "public"
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute(f"select check_name, status, detail from {schema}.plane_task_queue_health()")
                rows = cursor.fetchall()
        except DatabaseError as error:
            raise CommandError(
                f"plane_task_queue_health() is not available ({str(error).splitlines()[0]}); "
                "install supabase/sql/002 as postgres"
            ) from error

        width = max(len(name) for name, _, _ in rows)
        for name, status, detail in rows:
            self.stdout.write(f"  [{status.upper():4}] {name.ljust(width)}  {detail}")
        bad = [name for name, status, _ in rows if status == "fail" or (options["strict"] and status == "warn")]
        if bad:
            raise CommandError(f"Task queue unhealthy: {', '.join(bad)}")
        self.stdout.write(self.style.SUCCESS("Task queue healthy."))
