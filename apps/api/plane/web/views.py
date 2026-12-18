# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import hmac
import logging
import os

# Django imports
from django.conf import settings
from django.db import DatabaseError, connection, transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

# Module imports
from plane.utils.task_queue import run_pending

logger = logging.getLogger("plane.task_queue")


def health_check(request):
    return JsonResponse({"status": "OK"})


def robots_txt(request):
    return HttpResponse("User-agent: *\nDisallow: /", content_type="text/plain")


def _task_runner_secrets():
    """Secrets accepted by the task runner: TASK_QUEUE_SECRET, and Vercel's CRON_SECRET if set."""
    return [secret for secret in (settings.TASK_QUEUE_SECRET, os.environ.get("CRON_SECRET", "")) if secret]


@csrf_exempt
@require_http_methods(["GET", "POST"])
def run_task_queue(request):
    """
    Run due background tasks from the Postgres task queue (TASK_QUEUE_BACKEND=database).

    Accepts ``Authorization: Bearer <token>`` where the token is either
    - a one-time token issued by the database for this call (Supabase pg_cron/pg_net, see
      supabase/sql/002): checked and consumed by ``plane_consume_runner_token``, or
    - TASK_QUEUE_SECRET or Vercel's CRON_SECRET (manual calls, Vercel Cron).
    Returns 404 unless TASK_QUEUE_BACKEND=database, so the endpoint does not exist on
    deployments that do not use it. Tokens are never logged.
    """
    if settings.TASK_QUEUE_BACKEND != "database":
        raise Http404()

    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token or not _runner_token_valid(token):
        logger.warning("Task runner call refused: missing or invalid token")
        return JsonResponse({"error": "Unauthorized"}, status=401)

    result = run_pending()
    failed = result["statuses"].get("failed", 0)
    if failed:
        logger.warning("Task runner: %s of %s tasks failed", failed, result["ran"])
    return JsonResponse(result)


def _runner_token_valid(token):
    if any(hmac.compare_digest(token.encode(), secret.encode()) for secret in _task_runner_secrets()):
        return True
    if len(token) != 64:
        return False
    schema = getattr(settings, "DATABASE_SCHEMA", None) or "public"
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(f"select {schema}.plane_consume_runner_token(%s)", [token])
            return bool(cursor.fetchone()[0])
    except DatabaseError:
        # supabase/sql/002 not installed (or no access): only the static secrets work.
        logger.warning("Task runner: one-time tokens unavailable (plane_consume_runner_token missing?)")
        return False
