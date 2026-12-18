# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Postgres task queue used when TASK_QUEUE_BACKEND=database."""

import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from celery import shared_task
from django.test import override_settings
from django.utils import timezone

from plane.db.models import TaskQueueJob
from plane.utils.task_queue import decode_payload, run_pending

CALLS = []


@shared_task(name="plane.tests.task_queue.record")
def record(value, *, label=None):
    CALLS.append((value, label))
    return value


@shared_task(name="plane.tests.task_queue.record_request", bind=True)
def record_request(self):
    CALLS.append((self.request.id, self.request.retries))


@shared_task(name="plane.tests.task_queue.boom")
def boom():
    raise RuntimeError("boom")


class Flaky(Exception):
    pass


@shared_task(
    name="plane.tests.task_queue.flaky",
    bind=True,
    autoretry_for=(Flaky,),
    retry_backoff=600,
    max_retries=2,
    retry_jitter=False,
)
def flaky(self):
    CALLS.append(("flaky", self.request.retries))
    raise Flaky("try again")


@shared_task(name="plane.tests.task_queue.enqueue_child")
def enqueue_child():
    record.delay("child")


database_queue = override_settings(
    TASK_QUEUE_BACKEND="database",
    TASK_QUEUE_RUN_SECONDS=30,
    TASK_QUEUE_LEASE_SECONDS=900,
    TASK_QUEUE_MAX_ATTEMPTS=3,
    TASK_QUEUE_RETENTION_DAYS=7,
)


@pytest.fixture
def database_queue_settings():
    with database_queue:
        yield


@pytest.fixture(autouse=True)
def reset_calls():
    CALLS.clear()
    yield
    CALLS.clear()


def _make_due(**filters):
    TaskQueueJob.objects.filter(**filters).update(run_at=timezone.now() - timedelta(seconds=1))


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.usefixtures("database_queue_settings")
class TestEnqueue:
    def test_delay_inserts_a_row_and_runs_nothing(self):
        task_uuid = uuid.uuid4()
        result = record.delay(task_uuid, label="x")

        job = TaskQueueJob.objects.get()
        assert job.name == "plane.tests.task_queue.record"
        assert str(job.task_id) == result.id
        assert job.status == TaskQueueJob.STATUS_QUEUED
        assert CALLS == []
        # Arguments keep their types, as with Celery's JSON serializer.
        assert decode_payload(job.payload) == ([task_uuid], {"label": "x"})

    def test_countdown_sets_run_at(self):
        record.apply_async(args=[1], countdown=120)
        job = TaskQueueJob.objects.get()
        assert job.run_at > timezone.now() + timedelta(seconds=100)
        assert run_pending()["ran"] == 0

    def test_celery_backend_does_not_touch_the_table(self):
        with override_settings(TASK_QUEUE_BACKEND="celery"), patch("celery.app.task.Task.apply_async") as publish:
            record.delay(1)
        publish.assert_called_once()
        assert not TaskQueueJob.objects.exists()

    def test_eager_mode_still_runs_inline(self):
        from plane.celery import app

        original = app.conf.task_always_eager
        app.conf.task_always_eager = True
        try:
            record.delay(7)
        finally:
            app.conf.task_always_eager = original
        assert CALLS == [(7, None)]
        assert not TaskQueueJob.objects.exists()


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.usefixtures("database_queue_settings")
class TestRunPending:
    def test_runs_jobs_in_order(self):
        record.delay(1)
        record.delay(2, label="b")

        result = run_pending()

        assert result["ran"] == 2
        assert CALLS == [(1, None), (2, "b")]
        assert set(TaskQueueJob.objects.values_list("status", flat=True)) == {TaskQueueJob.STATUS_SUCCEEDED}

    def test_request_context_matches_the_job(self):
        result = record_request.delay()
        run_pending()
        assert CALLS == [(result.id, 0)]

    def test_failure_is_recorded(self):
        boom.delay()
        result = run_pending()
        job = TaskQueueJob.objects.get()
        assert result["statuses"] == {TaskQueueJob.STATUS_FAILED: 1}
        assert job.status == TaskQueueJob.STATUS_FAILED
        assert "RuntimeError: boom" in job.last_error
        assert job.finished_at is not None

    def test_unknown_task_fails(self):
        TaskQueueJob.objects.create(name="plane.tests.task_queue.does_not_exist")
        run_pending()
        assert TaskQueueJob.objects.get().status == TaskQueueJob.STATUS_FAILED

    def test_task_modules_are_imported_on_demand(self):
        """A web process has not imported every task module, unlike a Celery worker."""
        from celery import current_app

        name = "plane.bgtasks.task_queue_task.delete_finished_task_queue_jobs"
        registered = current_app.tasks.pop(name, None)
        try:
            with patch.object(
                current_app.loader,
                "import_default_modules",
                side_effect=lambda: current_app.tasks.register(registered) if registered else None,
            ) as import_modules:
                TaskQueueJob.objects.create(name=name)
                run_pending()
            import_modules.assert_called()
            assert TaskQueueJob.objects.get().status == TaskQueueJob.STATUS_SUCCEEDED
        finally:
            if registered is not None and name not in current_app.tasks:
                current_app.tasks.register(registered)

    def test_autoretry_requeues_with_backoff_until_max_retries(self):
        flaky.delay()

        run_pending()
        first, retry = TaskQueueJob.objects.order_by("id")
        assert first.status == TaskQueueJob.STATUS_RETRIED
        assert retry.status == TaskQueueJob.STATUS_QUEUED
        assert retry.retries == 1
        assert retry.task_id == first.task_id
        # retry_backoff=600 without jitter: first retry after 600 s.
        assert retry.run_at > timezone.now() + timedelta(seconds=500)

        _make_due(status=TaskQueueJob.STATUS_QUEUED)
        run_pending()
        _make_due(status=TaskQueueJob.STATUS_QUEUED)
        run_pending()

        statuses = list(TaskQueueJob.objects.order_by("id").values_list("retries", "status"))
        assert statuses == [
            (0, TaskQueueJob.STATUS_RETRIED),
            (1, TaskQueueJob.STATUS_RETRIED),
            (2, TaskQueueJob.STATUS_FAILED),
        ]
        assert CALLS == [("flaky", 0), ("flaky", 1), ("flaky", 2)]

    def test_tasks_can_queue_tasks(self):
        enqueue_child.delay()
        run_pending()
        run_pending()
        assert CALLS == [("child", None)]

    def test_expired_lease_is_reclaimed_then_failed(self):
        record.delay(1)
        job = TaskQueueJob.objects.get()
        # A runner claimed it and died: the job is running with an expired lease.
        TaskQueueJob.objects.filter(pk=job.pk).update(
            status=TaskQueueJob.STATUS_RUNNING,
            attempts=1,
            locked_by="dead-runner",
            locked_until=timezone.now() - timedelta(seconds=1),
        )
        run_pending()
        job.refresh_from_db()
        assert job.status == TaskQueueJob.STATUS_SUCCEEDED
        assert job.attempts == 2
        assert CALLS == [(1, None)]

        record.delay(2)
        stuck = TaskQueueJob.objects.latest("id")
        TaskQueueJob.objects.filter(pk=stuck.pk).update(
            status=TaskQueueJob.STATUS_RUNNING,
            attempts=3,
            locked_by="dead-runner",
            locked_until=timezone.now() - timedelta(seconds=1),
        )
        run_pending()
        stuck.refresh_from_db()
        assert stuck.status == TaskQueueJob.STATUS_FAILED
        assert "Lease expired" in stuck.last_error

    def test_live_lease_is_not_taken(self):
        record.delay(1)
        TaskQueueJob.objects.update(
            status=TaskQueueJob.STATUS_RUNNING,
            attempts=1,
            locked_by="other-runner",
            locked_until=timezone.now() + timedelta(minutes=5),
        )
        assert run_pending()["ran"] == 0
        assert CALLS == []

    def test_max_jobs(self):
        for value in range(3):
            record.delay(value)
        assert run_pending(max_jobs=2)["ran"] == 2
        assert TaskQueueJob.objects.filter(status=TaskQueueJob.STATUS_QUEUED).count() == 1

    def test_sql_inserted_rows_use_database_defaults(self):
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute("insert into task_queue (name) values ('plane.tests.task_queue.record_request')")
        job = TaskQueueJob.objects.get()
        assert job.status == TaskQueueJob.STATUS_QUEUED
        assert job.task_id is not None
        run_pending()
        assert CALLS == [(str(job.task_id), 0)]

    def test_delete_finished_jobs(self):
        from plane.utils.task_queue import delete_finished_jobs

        record.delay(1)
        boom.delay()
        run_pending()
        old = timezone.now() - timedelta(days=8)
        TaskQueueJob.objects.update(finished_at=old)
        # Succeeded rows go after 7 days, failed rows after 14.
        assert delete_finished_jobs() == 1
        assert TaskQueueJob.objects.get().status == TaskQueueJob.STATUS_FAILED


@pytest.mark.unit
@pytest.mark.django_db
class TestRunnerEndpoint:
    URL = "/api/internal/tasks/run/"

    def test_disabled_without_database_queue(self, client):
        with override_settings(TASK_QUEUE_BACKEND="celery", TASK_QUEUE_SECRET="s3cret"):
            assert client.post(self.URL).status_code == 404

    def test_without_static_secret_refuses_unknown_tokens(self, client, monkeypatch):
        # Supabase calls with one-time tokens, so the endpoint exists without a static secret;
        # an empty secret must never match an empty or unknown token.
        monkeypatch.delenv("CRON_SECRET", raising=False)
        with database_queue, override_settings(TASK_QUEUE_SECRET=""):
            assert client.post(self.URL, HTTP_AUTHORIZATION="Bearer ").status_code == 401
            assert client.post(self.URL, HTTP_AUTHORIZATION="Bearer " + "a" * 64).status_code == 401

    def test_one_time_token_is_accepted_once(self, client, monkeypatch):
        from django.db import connection

        from plane.utils.supabase_sql import runner_token_sql

        monkeypatch.delenv("CRON_SECRET", raising=False)
        token, expired = "b" * 64, "c" * 64
        with connection.cursor() as cursor:
            cursor.execute(runner_token_sql("public"))
            cursor.execute(
                "insert into public.task_runner_token values "
                "(sha256(convert_to(%s, 'UTF8')), now() + interval '10 minutes'), "
                "(sha256(convert_to(%s, 'UTF8')), now() - interval '1 second')",
                [token, expired],
            )
        with database_queue, override_settings(TASK_QUEUE_SECRET="", DATABASE_SCHEMA="public"):
            record.delay(7)
            assert client.post(self.URL, HTTP_AUTHORIZATION=f"Bearer {token}").status_code == 200
            assert client.post(self.URL, HTTP_AUTHORIZATION=f"Bearer {token}").status_code == 401
            assert client.post(self.URL, HTTP_AUTHORIZATION=f"Bearer {expired}").status_code == 401
        assert CALLS == [(7, None)]

    def test_missing_token_function_only_refuses(self, client, monkeypatch):
        monkeypatch.delenv("CRON_SECRET", raising=False)
        with database_queue, override_settings(TASK_QUEUE_SECRET="s3cret", DATABASE_SCHEMA="public"):
            assert client.post(self.URL, HTTP_AUTHORIZATION="Bearer " + "d" * 64).status_code == 401
            # The failed lookup must not break the request's transaction for later queries.
            assert client.post(self.URL, HTTP_AUTHORIZATION="Bearer s3cret").status_code == 200

    def test_rejects_wrong_secret(self, client):
        with database_queue, override_settings(TASK_QUEUE_SECRET="s3cret"):
            assert client.post(self.URL).status_code == 401
            assert client.post(self.URL, HTTP_AUTHORIZATION="Bearer wrong").status_code == 401
            assert client.post(self.URL, HTTP_AUTHORIZATION="Basic s3cret").status_code == 401

    def test_runs_jobs(self, client):
        with database_queue, override_settings(TASK_QUEUE_SECRET="s3cret"):
            record.delay(5)
            response = client.post(self.URL, HTTP_AUTHORIZATION="Bearer s3cret")
        assert response.status_code == 200
        assert response.json()["ran"] == 1
        assert CALLS == [(5, None)]

    def test_accepts_vercel_cron_secret_on_get(self, client, monkeypatch):
        monkeypatch.setenv("CRON_SECRET", "cron-secret")
        with database_queue, override_settings(TASK_QUEUE_SECRET=""):
            response = client.get(self.URL, HTTP_AUTHORIZATION="Bearer cron-secret")
        assert response.status_code == 200
