# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models
from django.db.models.functions import Now


class TaskQueueJob(models.Model):
    """
    A background task waiting to run, used instead of RabbitMQ when TASK_QUEUE_BACKEND=database.

    Rows are written by ``Task.apply_async``/``delay`` and by Supabase Cron, and run by
    plane.utils.task_queue. Columns have database defaults so a scheduler can insert
    rows with plain SQL (name and payload only).
    """

    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_RETRIED = "retried"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = (
        (STATUS_QUEUED, "Queued"),
        (STATUS_RUNNING, "Running"),
        (STATUS_SUCCEEDED, "Succeeded"),
        (STATUS_RETRIED, "Retried"),
        (STATUS_FAILED, "Failed"),
    )

    id = models.BigAutoField(primary_key=True)
    task_id = models.UUIDField(db_default=models.Func(function="gen_random_uuid"), db_index=True)
    name = models.CharField(max_length=255)
    # Celery's JSON wire format ({"args": [...], "kwargs": {...}}), so arguments keep their types.
    payload = models.TextField(db_default='{"args": [], "kwargs": {}}')
    retries = models.PositiveIntegerField(db_default=0)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, db_default=STATUS_QUEUED)
    run_at = models.DateTimeField(db_default=Now())
    attempts = models.PositiveIntegerField(db_default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    locked_by = models.CharField(max_length=255, blank=True, db_default="")
    last_error = models.TextField(blank=True, db_default="")
    created_at = models.DateTimeField(db_default=Now())
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "task_queue"
        verbose_name = "Task Queue Job"
        verbose_name_plural = "Task Queue Jobs"
        indexes = [
            models.Index(fields=["status", "run_at"], name="task_queue_status_run_at_idx"),
            models.Index(fields=["status", "locked_until"], name="task_queue_status_locked_idx"),
        ]

    def __str__(self):
        return f"{self.name} [{self.status}]"
