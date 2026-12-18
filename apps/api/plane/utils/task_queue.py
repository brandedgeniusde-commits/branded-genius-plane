# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Postgres task queue, used instead of RabbitMQ + a Celery worker when
TASK_QUEUE_BACKEND=database (serverless hosts such as Vercel).

Tasks are still declared with Celery (``@shared_task``, ``bind``, ``autoretry_for``,
``retry_backoff``, ``max_retries``); only the transport changes:

- ``Task.apply_async``/``delay`` insert a ``task_queue`` row instead of publishing a message.
- ``run_pending`` claims rows with ``SELECT ... FOR UPDATE SKIP LOCKED`` and a lease, and runs
  each task with Celery's request context, so ``self.request.retries`` and ``self.retry()``
  behave as on a worker: a retry inserts a new row ``countdown`` seconds in the future.
- A runner that dies mid-task (function timeout) leaves its lease to expire; the job is
  claimed again up to TASK_QUEUE_MAX_ATTEMPTS times, then marked failed. Delivery is
  therefore at-least-once, like Celery with late acknowledgement.

Celery's worker-enforced ``time_limit`` does not apply; the host's function timeout does.
"""

# Python imports
import importlib
import logging
import os
import socket
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone

# Third party imports
from celery import Task
from celery.exceptions import Ignore, Reject, Retry
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from kombu.utils.json import dumps as kombu_dumps, loads as kombu_loads

logger = logging.getLogger("plane.worker")


def database_queue_enabled():
    return getattr(settings, "TASK_QUEUE_BACKEND", "celery") == "database"


def _eta_from_options(options):
    eta = options.get("eta")
    if eta is not None:
        if isinstance(eta, str):
            eta = datetime.fromisoformat(eta)
        if timezone.is_naive(eta):
            eta = eta.replace(tzinfo=dt_timezone.utc)
        return eta
    countdown = options.get("countdown")
    if countdown:
        return timezone.now() + timedelta(seconds=float(countdown))
    return timezone.now()


def encode_payload(args, kwargs):
    return kombu_dumps({"args": list(args or ()), "kwargs": dict(kwargs or {})})


def decode_payload(payload):
    data = kombu_loads(payload)
    return list(data.get("args") or []), dict(data.get("kwargs") or {})


def enqueue(name, args=None, kwargs=None, task_id=None, retries=0, run_at=None):
    from plane.db.models import TaskQueueJob

    return TaskQueueJob.objects.create(
        task_id=task_id or uuid.uuid4(),
        name=name,
        payload=encode_payload(args, kwargs),
        retries=retries or 0,
        run_at=run_at or timezone.now(),
    )


class PlaneTask(Task):
    """Celery task base class: publishes to Postgres when TASK_QUEUE_BACKEND=database."""

    def apply_async(
        self, args=None, kwargs=None, task_id=None, producer=None, link=None, link_error=None, shadow=None, **options
    ):
        if not database_queue_enabled() or self.app.conf.task_always_eager:
            return super().apply_async(
                args=args,
                kwargs=kwargs,
                task_id=task_id,
                producer=producer,
                link=link,
                link_error=link_error,
                shadow=shadow,
                **options,
            )
        if link or link_error:
            raise NotImplementedError("Task callbacks are not supported by the database task queue")

        task_id = task_id or str(uuid.uuid4())
        enqueue(
            self.name,
            args=args,
            kwargs=kwargs,
            task_id=task_id,
            retries=options.get("retries") or 0,
            run_at=_eta_from_options(options),
        )
        return self.AsyncResult(task_id)


def _worker_id():
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


def _claim_next(worker_id):
    """Lock and lease the next due job, or return None. Jobs past their attempt budget are failed."""
    from plane.db.models import TaskQueueJob

    now = timezone.now()
    lease = timedelta(seconds=settings.TASK_QUEUE_LEASE_SECONDS)
    while True:
        with transaction.atomic():
            job = (
                TaskQueueJob.objects.select_for_update(skip_locked=True)
                .filter(
                    Q(status=TaskQueueJob.STATUS_QUEUED, run_at__lte=now)
                    | Q(status=TaskQueueJob.STATUS_RUNNING, locked_until__lt=now)
                )
                .order_by("run_at", "id")
                .first()
            )
            if job is None:
                return None
            if job.status == TaskQueueJob.STATUS_RUNNING and job.attempts >= settings.TASK_QUEUE_MAX_ATTEMPTS:
                job.status = TaskQueueJob.STATUS_FAILED
                job.finished_at = now
                job.locked_until = None
                job.last_error = (
                    f"Lease expired {job.attempts} time(s) without the task finishing "
                    "(runner timed out or crashed); giving up."
                )
                job.save(update_fields=["status", "finished_at", "locked_until", "last_error"])
                logger.error("Task %s (%s) failed: %s", job.name, job.task_id, job.last_error)
                continue
            job.status = TaskQueueJob.STATUS_RUNNING
            job.attempts += 1
            job.locked_by = worker_id
            job.locked_until = now + lease
            job.started_at = now
            job.save(update_fields=["status", "attempts", "locked_by", "locked_until", "started_at"])
            return job


def _finish(job, worker_id, status, error=""):
    from plane.db.models import TaskQueueJob

    # Only the runner holding the lease may finish the job.
    return TaskQueueJob.objects.filter(pk=job.pk, locked_by=worker_id, status=TaskQueueJob.STATUS_RUNNING).update(
        status=status, finished_at=timezone.now(), locked_until=None, last_error=error
    )


def _get_task(app, name):
    """
    Return the registered task, importing task modules first if needed: a web process only
    imports the task modules its views use, unlike a Celery worker, so a scheduled task such
    as a cleanup job may not be registered yet.
    """
    if name not in app.tasks:
        app.loader.import_default_modules()
    if name not in app.tasks and "." in name:
        try:
            importlib.import_module(name.rsplit(".", 1)[0])
        except ImportError:
            pass
    return app.tasks.get(name)


def execute_job(job, worker_id):
    """Run one claimed job with Celery's request context; returns the final status."""
    from celery import current_app
    from celery._state import _task_stack

    from plane.db.models import TaskQueueJob

    task = _get_task(current_app, job.name)
    if task is None:
        error = f"Unknown task {job.name!r}"
        logger.error(error)
        _finish(job, worker_id, TaskQueueJob.STATUS_FAILED, error)
        return TaskQueueJob.STATUS_FAILED

    args, kwargs = decode_payload(job.payload)
    request = dict(
        id=str(job.task_id),
        task=job.name,
        args=args,
        kwargs=kwargs,
        retries=job.retries,
        is_eager=False,
        delivery_info={"exchange": "", "routing_key": "celery", "priority": None, "redelivered": job.attempts > 1},
        hostname=worker_id,
        called_directly=False,
        timelimit=(None, None),
    )
    _task_stack.push(task)
    task.push_request(**request)
    try:
        task.run(*args, **kwargs)
    except Retry:
        # task.retry() already queued the next attempt as a new row.
        _finish(job, worker_id, TaskQueueJob.STATUS_RETRIED)
        return TaskQueueJob.STATUS_RETRIED
    except (Ignore, Reject) as exc:
        _finish(job, worker_id, TaskQueueJob.STATUS_FAILED, f"{type(exc).__name__}: {exc}")
        return TaskQueueJob.STATUS_FAILED
    except Exception:
        error = traceback.format_exc()
        logger.error("Task %s (%s) raised an exception", job.name, job.task_id, exc_info=True)
        _finish(job, worker_id, TaskQueueJob.STATUS_FAILED, error[-10000:])
        return TaskQueueJob.STATUS_FAILED
    finally:
        task.pop_request()
        _task_stack.pop()
    _finish(job, worker_id, TaskQueueJob.STATUS_SUCCEEDED)
    return TaskQueueJob.STATUS_SUCCEEDED


def run_pending(max_seconds=None, max_jobs=None):
    """Run due jobs until none are left, ``max_seconds`` have passed or ``max_jobs`` ran."""
    max_seconds = settings.TASK_QUEUE_RUN_SECONDS if max_seconds is None else max_seconds
    worker_id = _worker_id()
    started = time.monotonic()
    counts = {}
    ran = 0
    while time.monotonic() - started < max_seconds and (max_jobs is None or ran < max_jobs):
        job = _claim_next(worker_id)
        if job is None:
            break
        status = execute_job(job, worker_id)
        counts[status] = counts.get(status, 0) + 1
        ran += 1
    return {"ran": ran, "statuses": counts, "seconds": round(time.monotonic() - started, 3)}


def delete_finished_jobs(older_than_days=None):
    """Delete finished rows older than TASK_QUEUE_RETENTION_DAYS; failed rows are kept twice as long."""
    from plane.db.models import TaskQueueJob

    days = settings.TASK_QUEUE_RETENTION_DAYS if older_than_days is None else older_than_days
    now = timezone.now()
    done, _ = TaskQueueJob.objects.filter(
        status__in=[TaskQueueJob.STATUS_SUCCEEDED, TaskQueueJob.STATUS_RETRIED],
        finished_at__lt=now - timedelta(days=days),
    ).delete()
    failed, _ = TaskQueueJob.objects.filter(
        status=TaskQueueJob.STATUS_FAILED, finished_at__lt=now - timedelta(days=days * 2)
    ).delete()
    return done + failed
