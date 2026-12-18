# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Read-only check of the database after migrations. Run it as the runtime role (plane_app).

- Every table of Plane's models, plus django_migrations and the cache table, exists in the
  configured schema (DB_SCHEMA), and no table of Plane's is anywhere else.
- No migration is pending.
- The runtime role can read and write every table and use every sequence.
- Supabase's `anon` and `authenticated` roles have no access to the schema or its tables.

Changes nothing: everything runs in a read-only transaction. Exits 1 if a check fails.
"""

from django.apps import apps
from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor

API_ROLES = ("anon", "authenticated")
TABLE_KINDS = ("r", "p")


def expected_tables():
    tables = {
        model._meta.db_table
        for model in apps.get_models(include_auto_created=True)
        if model._meta.managed and not model._meta.proxy
    }
    tables.add("django_migrations")
    for cache in settings.CACHES.values():
        if cache["BACKEND"].endswith("DatabaseCache"):
            tables.add(cache["LOCATION"])
    return tables


class Command(BaseCommand):
    help = "Read-only check that Plane's tables are complete, in the right schema and not exposed"

    def add_arguments(self, parser):
        parser.add_argument("--expect-tables", type=int, help="Also require exactly this many tables in the schema")

    def handle(self, *args, **options):
        schema = getattr(settings, "DATABASE_SCHEMA", None) or "public"
        failures = []

        def report(ok, message, fatal=True):
            label = "PASS" if ok else ("FAIL" if fatal else "WARN")
            self.stdout.write(f"  [{label}] {message}")
            if not ok and fatal:
                failures.append(message)

        expected = expected_tables()
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("select current_user, current_schema(), current_setting('server_version')")
            user, current_schema, version = cursor.fetchone()
            self.stdout.write(f"Connected as {user}, current_schema() = {current_schema}, PostgreSQL {version}")
            report(current_schema == schema, f"current_schema() is '{schema}'")

            cursor.execute(
                "select c.relname, pg_get_userbyid(c.relowner) from pg_class c "
                "join pg_namespace n on n.oid = c.relnamespace where n.nspname = %s and c.relkind = any(%s)",
                [schema, list(TABLE_KINDS)],
            )
            present = dict(cursor.fetchall())
            owners = sorted(set(present.values()))
            self.stdout.write(f"  tables in {schema}: {len(present)} (owner: {', '.join(owners) or '-'})")
            missing = sorted(expected - set(present))
            report(not missing, f"all {len(expected)} tables of Plane's models are in {schema}")
            for name in missing[:20]:
                self.stdout.write(f"      missing: {name}")
            extra = sorted(set(present) - expected)
            if extra:
                self.stdout.write(f"  other tables in {schema}: {', '.join(extra)}")
            if options["expect_tables"] is not None:
                report(
                    len(present) == options["expect_tables"],
                    f"{options['expect_tables']} tables expected in {schema}, found {len(present)}",
                )

            cursor.execute(
                "select n.nspname, c.relname, pg_get_userbyid(c.relowner) from pg_class c "
                "join pg_namespace n on n.oid = c.relnamespace "
                "where c.relname = any(%s) and c.relkind = any(%s) and n.nspname <> %s "
                "and n.nspname not in ('pg_catalog', 'information_schema')",
                [sorted(expected), list(TABLE_KINDS), schema],
            )
            elsewhere = cursor.fetchall()
            ours = [f"{s}.{t}" for s, t, owner in elsewhere if owner in owners]
            others = [f"{s}.{t} (owner {owner})" for s, t, owner in elsewhere if owner not in owners]
            report(not ours, f"no table of Plane's was created outside {schema}")
            for name in ours:
                self.stdout.write(f"      outside: {name}")
            if others:
                report(False, f"tables with Plane's names owned by other roles: {', '.join(others)}", fatal=False)

            cursor.execute(
                "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                "where n.nspname = %s and c.relkind = any(%s) and not ("
                "has_table_privilege(c.oid, 'SELECT') and has_table_privilege(c.oid, 'INSERT') "
                "and has_table_privilege(c.oid, 'UPDATE') and has_table_privilege(c.oid, 'DELETE'))",
                [schema, list(TABLE_KINDS)],
            )
            denied = [row[0] for row in cursor.fetchall()]
            report(not denied, f"{user} can read and write every table in {schema}")
            for name in denied[:20]:
                self.stdout.write(f"      no read/write: {name}")
            cursor.execute(
                "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                "where n.nspname = %s and c.relkind = 'S' "
                # CASE keeps the planner from calling the function on non-sequences.
                "and case when c.relkind = 'S' then not has_sequence_privilege(c.oid, 'USAGE') else false end",
                [schema],
            )
            denied = [row[0] for row in cursor.fetchall()]
            report(not denied, f"{user} can use every sequence in {schema}")

            for role in API_ROLES:
                cursor.execute("select 1 from pg_roles where rolname = %s", [role])
                if not cursor.fetchone():
                    continue
                cursor.execute(
                    "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                    "where n.nspname = %s and c.relkind in ('r', 'p', 'v', 'm', 'S') and ("
                    "has_table_privilege(%s, c.oid, 'SELECT') or has_table_privilege(%s, c.oid, 'INSERT') "
                    "or has_table_privilege(%s, c.oid, 'UPDATE') or has_table_privilege(%s, c.oid, 'DELETE'))",
                    [schema, role, role, role, role],
                )
                exposed = cursor.fetchone()[0]
                cursor.execute("select has_schema_privilege(%s, %s, 'USAGE')", [role, schema])
                usage = cursor.fetchone()[0]
                report(not usage and not exposed, f"Supabase role {role} has no access to {schema} ({exposed} grants)")

            executor = MigrationExecutor(connection)
            pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
            report(not pending, f"no pending migrations ({len(executor.loader.applied_migrations)} applied)")
            for migration, _ in pending[:20]:
                self.stdout.write(f"      pending: {migration.app_label}.{migration.name}")

        if failures:
            raise CommandError(f"{len(failures)} check(s) failed")
        self.stdout.write(self.style.SUCCESS("All checks passed."))
