# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os
import subprocess
import sys

import dj_database_url
import pytest

from plane.utils.database_url import (
    build_url,
    database_schema,
    migration_database_url,
    runtime_database_url,
    use_migration_database,
)
from plane.utils.env_file import read_env_file, update_env_file
from plane.utils.supabase_sql import schedule_sql, task_queue_sql

AWKWARD_PASSWORD = "p@ss:w/rd#?%&= 'x\"y\\z"

PARTS = {
    "DB_HOST": "aws-1-ap-southeast-2.pooler.supabase.com",
    "DB_PORT": "5432",
    "DB_NAME": "postgres",
    "DB_SSLMODE": "require",
    "DB_USER": "plane_app.ref",
    "DB_PASSWORD": AWKWARD_PASSWORD,
}


@pytest.mark.unit
class TestDatabaseUrl:
    def test_password_is_encoded_and_decodes_back(self):
        url = runtime_database_url(PARTS)
        assert AWKWARD_PASSWORD not in url
        parsed = dj_database_url.parse(url)
        assert parsed["PASSWORD"] == AWKWARD_PASSWORD
        assert parsed["USER"] == "plane_app.ref"
        assert parsed["HOST"] == PARTS["DB_HOST"]
        assert parsed["PORT"] == 5432
        assert parsed["NAME"] == "postgres"
        assert parsed["OPTIONS"]["sslmode"] == "require"

    def test_database_url_wins_over_parts(self):
        assert runtime_database_url({**PARTS, "DATABASE_URL": "postgresql://a:b@h/d"}) == "postgresql://a:b@h/d"

    def test_nothing_configured(self):
        assert runtime_database_url({}) is None
        assert migration_database_url({}) is None
        assert build_url("", "x", "host") is None

    def test_migration_role_shares_host_settings(self):
        environ = {**PARTS, "MIGRATION_DB_USER": "plane_migrator.ref", "MIGRATION_DB_PASSWORD": "m:p@ss"}
        parsed = dj_database_url.parse(migration_database_url(environ))
        assert parsed["USER"] == "plane_migrator.ref"
        assert parsed["PASSWORD"] == "m:p@ss"
        assert parsed["HOST"] == PARTS["DB_HOST"]
        assert parsed["OPTIONS"]["sslmode"] == "require"

    def test_migration_url_precedence(self):
        environ = {**PARTS, "MIGRATION_DB_USER": "m", "DATABASE_MIGRATION_URL": "postgresql://old@h/d"}
        assert migration_database_url(environ) == "postgresql://old@h/d"
        environ["MIGRATION_DATABASE_URL"] = "postgresql://new@h/d"
        assert migration_database_url(environ) == "postgresql://new@h/d"

    def test_use_migration_database_switches_only_when_configured(self):
        environ = dict(PARTS)
        assert use_migration_database(environ) is False
        assert "DATABASE_URL" not in environ
        environ.update(MIGRATION_DB_USER="m", MIGRATION_DB_PASSWORD="pw")
        assert use_migration_database(environ) is True
        assert dj_database_url.parse(environ["DATABASE_URL"])["USER"] == "m"
        assert environ["DATABASE_POOL_MODE"] == "session"

    @pytest.mark.parametrize("schema", ["plane", "plane_2", "_x"])
    def test_valid_schema(self, schema):
        assert database_schema({"DB_SCHEMA": schema}) == schema

    @pytest.mark.parametrize("schema", ["Plane", "plane;drop", 'a"b', "1abc", "a-b"])
    def test_invalid_schema(self, schema):
        with pytest.raises(ValueError):
            database_schema({"DB_SCHEMA": schema})

    def test_importing_plane_does_not_load_settings(self):
        # manage.py imports plane.utils.database_url and switches to the migration role
        # before Django reads its settings; loading them during that import would silently
        # keep the application role.
        code = (
            "import plane.utils.database_url\n"
            "from django.conf import settings\n"
            "from django.utils.functional import empty\n"
            "raise SystemExit(0 if settings._wrapped is empty else 1)\n"
        )
        api_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))))
        environ = {**os.environ, "TASK_QUEUE_BACKEND": "database", "CACHE_BACKEND": "database"}
        environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")
        assert subprocess.run([sys.executable, "-c", code], cwd=api_dir, env=environ).returncode == 0

    def test_runtime_role_strips_the_pooler_project_ref(self):
        from plane.utils.database_url import runtime_role

        assert runtime_role({**PARTS, "DB_USER": "plane_app.wrdwiaknqvpqrdtzkqun"}) == "plane_app"
        assert runtime_role({"DATABASE_URL": "postgresql://plane.app@localhost/db"}) == "plane.app"
        assert runtime_role({}) is None

    def test_no_schema(self):
        assert database_schema({}) is None
        assert database_schema({"DB_SCHEMA": "  "}) is None


@pytest.mark.unit
class TestSearchPathSetting:
    def test_session_mode_sets_search_path(self):
        from plane.settings.common import configure_database_connection

        database = configure_database_connection({}, {"DB_SCHEMA": "plane", "DATABASE_POOL_MODE": "session"})
        assert database["PLANE_SEARCH_PATH"] == "plane"

    def test_transaction_mode_relies_on_role_default(self):
        from plane.settings.common import configure_database_connection

        database = configure_database_connection({}, {"DB_SCHEMA": "plane", "DATABASE_POOL_MODE": "transaction"})
        assert "PLANE_SEARCH_PATH" not in database


@pytest.mark.unit
class TestEnvFile:
    def test_round_trip_keeps_other_lines(self, tmp_path):
        path = tmp_path / ".env.production"
        path.write_text("# comment\nA=1\nB='two words'\n\n# section\nC=\n", encoding="utf-8")
        update_env_file(str(path), {"C": AWKWARD_PASSWORD, "D": "new", "A": "1b"})
        text = path.read_text(encoding="utf-8")
        assert text.startswith("# comment\nA=1b\nB='two words'\n\n# section\n")
        values = read_env_file(str(path))
        assert values == {"A": "1b", "B": "two words", "C": AWKWARD_PASSWORD, "D": "new"}

    def test_missing_file(self, tmp_path):
        assert read_env_file(str(tmp_path / "missing")) == {}

    def test_commented_assignments_are_ignored(self, tmp_path):
        path = tmp_path / "e"
        path.write_text("# LIVE_BASE_URL=https://x\nX=1 # note\n", encoding="utf-8")
        assert read_env_file(str(path)) == {"X": "1"}


@pytest.mark.unit
class TestSchemaScopedSql:
    def test_task_queue_sql_uses_schema(self):
        sql = task_queue_sql("plane")
        assert "plane.task_queue" in sql
        assert "public." not in sql
        # "public" as the role every user belongs to is still revoked from the functions.
        assert "revoke all on function plane.plane_task_queue_has_due_work()" in sql
        assert "plane.plane_task_runner_cleanup() from public;" in sql

    def test_schedule_sql_uses_schema(self):
        from celery.schedules import crontab

        sql = schedule_sql({"job": {"task": "plane.x", "schedule": crontab(minute=0)}}, "plane")
        assert "insert into plane.task_queue" in sql

    def test_rejects_unsafe_schema(self):
        with pytest.raises(ValueError):
            task_queue_sql("plane; drop table x")
