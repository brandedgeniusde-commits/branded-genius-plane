# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os

from django.conf import settings
from django.core.management import BaseCommand

from plane.utils.supabase_sql import schedule_sql, task_queue_sql


class Command(BaseCommand):
    help = "Write the Supabase SQL for the Postgres task queue and the Celery beat schedule"

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            default=os.path.join(settings.BASE_DIR, "..", "..", "..", "supabase", "sql"),
            help="Directory for 002_plane_task_queue.sql and 003_plane_task_schedule.sql",
        )
        parser.add_argument("--schema", default="plane", help="Schema of Plane's tables (default: plane)")
        parser.add_argument(
            "--app-role", default="plane_app", help="Role the API connects as; may call the token and health functions"
        )

    def handle(self, *args, **options):
        from plane.celery import DATABASE_BACKEND_SCHEDULE, app

        beat = {**app.conf.beat_schedule, **DATABASE_BACKEND_SCHEDULE}
        output_dir = os.path.abspath(options["output_dir"])
        os.makedirs(output_dir, exist_ok=True)
        header = (
            "-- Copyright (c) 2023-present Plane Software, Inc. and contributors\n"
            "-- SPDX-License-Identifier: AGPL-3.0-only\n"
            "-- See the LICENSE file for details.\n"
            "--\n"
        )
        for filename, content in (
            ("002_plane_task_queue.sql", task_queue_sql(options["schema"], options["app_role"])),
            ("003_plane_task_schedule.sql", schedule_sql(beat, options["schema"])),
        ):
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(header + content)
            self.stdout.write(f"Wrote {path}")
