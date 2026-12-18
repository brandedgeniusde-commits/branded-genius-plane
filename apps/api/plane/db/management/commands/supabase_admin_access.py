# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Let the Supabase administrator role install Plane's task queue SQL (supabase/sql/002, 003).

Run as the migration role, which owns Plane's schema (manage.py switches to it). Grants the
administrator (default: postgres) USAGE and CREATE on the schema, and SELECT, INSERT and
TRIGGER on task_queue: enough to create the runner's tables, functions and trigger next to
task_queue and to queue tasks from pg_cron. Nothing is granted to any other role, and no
other table is touched. Safe to run repeatedly.
"""

from django.conf import settings
from django.core.management import BaseCommand
from django.db import connection

from plane.utils.supabase_sql import admin_access_sql


class Command(BaseCommand):
    help = "Grant the Supabase administrator role what Plane's task queue SQL needs"

    def add_arguments(self, parser):
        parser.add_argument("--admin-role", default="postgres", help="Role that runs 002/003 (default: postgres)")

    def handle(self, *args, **options):
        schema = getattr(settings, "DATABASE_SCHEMA", None) or "public"
        with connection.cursor() as cursor:
            cursor.execute("select 1 from pg_roles where rolname = %s", [options["admin_role"]])
            if not cursor.fetchone():
                self.stdout.write(f"Role {options['admin_role']} does not exist; nothing granted.")
                return
            cursor.execute(admin_access_sql(schema, options["admin_role"]))
        self.stdout.write(
            f"Granted {options['admin_role']} USAGE, CREATE on schema {schema} and "
            f"SELECT, INSERT, TRIGGER on {schema}.task_queue."
        )
