# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.core.management import BaseCommand

from plane.utils.task_queue import run_pending


class Command(BaseCommand):
    help = "Run due jobs from the Postgres task queue (TASK_QUEUE_BACKEND=database)"

    def add_arguments(self, parser):
        parser.add_argument("--seconds", type=float, default=None, help="Stop claiming jobs after this many seconds")
        parser.add_argument("--max-jobs", type=int, default=None, help="Stop after this many jobs")
        parser.add_argument("--loop", action="store_true", help="Keep polling every --interval seconds")
        parser.add_argument("--interval", type=float, default=5.0, help="Polling interval with --loop")

    def handle(self, *args, **options):
        import time

        while True:
            result = run_pending(max_seconds=options["seconds"], max_jobs=options["max_jobs"])
            if result["ran"] or not options["loop"]:
                self.stdout.write(str(result))
            if not options["loop"]:
                return
            if not result["ran"]:
                time.sleep(options["interval"])
