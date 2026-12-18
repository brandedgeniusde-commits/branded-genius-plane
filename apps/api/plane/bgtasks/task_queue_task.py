# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from celery import shared_task
from django.core.cache import cache

# Module imports
from plane.utils.task_queue import delete_finished_jobs


@shared_task
def delete_expired_cache_entries():
    """Remove expired rows of the Postgres cache (CACHE_BACKEND=database); no-op on Redis."""
    delete_expired = getattr(cache, "delete_expired", None)
    return delete_expired() if delete_expired else 0


@shared_task
def delete_finished_task_queue_jobs():
    """Remove finished rows of the Postgres task queue (TASK_QUEUE_BACKEND=database)."""
    return delete_finished_jobs()
