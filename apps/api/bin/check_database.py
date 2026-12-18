# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Read-only check of Plane's two database connections. Changes nothing.

    cd apps/api
    uv run python bin/check_database.py                 # reads .env.production
    uv run python bin/check_database.py --env-file X    # another file
    uv run python bin/check_database.py --from-environment

For the application role (DB_*/DATABASE_URL) and the migration role (MIGRATION_DB_* /
MIGRATION_DATABASE_URL) it connects with a read-only session and reports current_user,
current_schema() and search_path, whether the schema is DB_SCHEMA, the role's rights on
that schema, and that the application role cannot read or change the tables listed in
PROTECTED_TABLES (default: public.blog_posts, public.cities, public.local_pages) nor
create objects in `public`. Also reports whether Supabase's anon/authenticated roles can
reach the schema. Prints no passwords or connection strings. Exits 1 if a check fails.
"""

import argparse
import os
import sys
from urllib.parse import urlsplit

API_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, API_DIR)

from plane.utils.database_url import migration_database_url, runtime_database_url  # noqa: E402
from plane.utils.env_file import read_env_file  # noqa: E402

DEFAULT_PROTECTED = "public.blog_posts,public.cities,public.local_pages"
WRITE_PRIVILEGES = ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")

failures = []


def report(ok, message, required=True):
    mark = "PASS" if ok else ("FAIL" if required else "WARN")
    print(f"  [{mark}] {message}")
    if required and not ok:
        failures.append(message)


def one(cursor, sql, params=None):
    cursor.execute(sql, params or [])
    return cursor.fetchone()[0]


def check_connection(label, url, schema, protected, is_app):
    import psycopg

    print(f"\n{label}")
    if not url:
        report(False, "no credentials configured")
        return
    if not urlsplit(url).password:
        # Never try a login without a password: failed logins can get this IP banned.
        report(False, "password not set (run bin/setup_credentials.py); not connecting")
        return
    try:
        # prepare_threshold=None: safe behind a transaction-mode pooler too.
        connection = psycopg.connect(url, connect_timeout=15, prepare_threshold=None, autocommit=False)
    except Exception as error:  # noqa: BLE001 - report any connection failure
        # psycopg error text never includes the password; strip the DSN details anyway.
        report(False, f"connection failed: {type(error).__name__}: {str(error).splitlines()[0][:200]}")
        return

    with connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            user = one(cursor, "select current_user")
            current_schema = one(cursor, "select current_schema()")
            search_path = one(cursor, "select current_setting('search_path')")
            print(f"  current_user      = {user}")
            print(f"  current_schema()  = {current_schema}")
            print(f"  search_path       = {search_path}")
            print(f"  server version    = {one(cursor, 'show server_version')}")
            report(one(cursor, "show transaction_read_only") == "on", "session is read-only for this check")
            if schema:
                report(current_schema == schema, f"current_schema() is {schema!r}")
                exists = one(cursor, "select exists(select 1 from pg_namespace where nspname = %s)", [schema])
                report(exists, f"schema {schema!r} exists")
                if exists:
                    report(
                        one(cursor, "select has_schema_privilege(%s, 'USAGE')", [schema]),
                        f"{user} has USAGE on {schema}",
                    )
                    can_create = one(cursor, "select has_schema_privilege(%s, 'CREATE')", [schema])
                    if is_app:
                        report(
                            not can_create, f"{user} cannot CREATE in {schema} (DDL is for the migration role)", False
                        )
                    else:
                        report(can_create, f"{user} can CREATE in {schema} (needed for migrations)")
                    tables = one(
                        cursor,
                        "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                        "where n.nspname = %s and c.relkind in ('r', 'p')",
                        [schema],
                    )
                    print(f"  tables in {schema}   = {tables}")
                    applied = one(cursor, "select to_regclass(%s) is not null", [f"{schema}.django_migrations"])
                    if applied:
                        count = one(cursor, f'select count(*) from "{schema}".django_migrations')  # noqa: S608
                        print(f"  applied migrations = {count}")
                    else:
                        print("  applied migrations = none (django_migrations does not exist yet)")

            if is_app:
                report(
                    not one(cursor, "select has_schema_privilege('public', 'CREATE')"),
                    f"{user} cannot CREATE in schema public",
                )
                for table in protected:
                    exists = one(cursor, "select to_regclass(%s) is not null", [table])
                    if not exists:
                        report(True, f"{table}: not present", False)
                        continue
                    readable = one(cursor, "select has_table_privilege(%s, 'SELECT')", [table])
                    writable = [
                        privilege
                        for privilege in WRITE_PRIVILEGES
                        if one(cursor, "select has_table_privilege(%s, %s)", [table, privilege])
                    ]
                    report(not readable, f"{user} cannot SELECT {table}")
                    granted = f" (has {', '.join(writable)})" if writable else ""
                    report(not writable, f"{user} cannot modify {table}{granted}")
                    # Prove it with a real statement that returns no rows.
                    cursor.execute("SAVEPOINT probe")
                    try:
                        cursor.execute(f"select 1 from {table} limit 0")  # noqa: S608 - names from config
                        denied = False
                    except psycopg.errors.InsufficientPrivilege:
                        denied = True
                    cursor.execute("ROLLBACK TO SAVEPOINT probe")
                    report(denied, f"reading {table} is refused by the server")

                if schema:
                    for api_role in ("anon", "authenticated"):
                        if one(cursor, "select exists(select 1 from pg_roles where rolname = %s)", [api_role]):
                            usage = one(cursor, "select has_schema_privilege(%s, %s, 'USAGE')", [api_role, schema])
                            report(not usage, f"Supabase role {api_role} has no USAGE on {schema}")

                audit_internals(cursor, user, schema)
        connection.rollback()


# Supabase-internal tables that may hold the task runner's request headers, Vault values or
# cron commands. With one-time runner tokens (supabase/sql/002) nothing reusable is stored
# there, but the runtime role still should not read them.
INTERNAL_TABLES = (
    ("net", "http_request_queue"),
    ("net", "_http_response"),
    ("vault", "decrypted_secrets"),
    ("vault", "secrets"),
    ("cron", "job"),
    ("cron", "job_run_details"),
)
RUNNER_TABLES = ("task_runner_token", "task_runner_call", "task_queue_kick")


def audit_internals(cursor, user, schema):
    """Report who can read pg_net / Vault / pg_cron tables and Plane's runner tables (read-only)."""
    roles = [user] + [
        role
        for role in ("anon", "authenticated")
        if one(cursor, "select exists(select 1 from pg_roles where rolname = %s)", [role])
    ]
    tables = list(INTERNAL_TABLES) + [(schema or "public", name) for name in RUNNER_TABLES]
    print("  readable by (pg_net / Vault / pg_cron / runner tables):")
    for namespace, name in tables:
        cursor.execute(
            "select c.oid from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = %s and c.relname = %s",
            [namespace, name],
        )
        row = cursor.fetchone()
        if row is None:
            print(f"    {namespace}.{name}: not installed")
            continue
        readers = [
            role
            for role in roles
            if one(cursor, "select has_schema_privilege(%s, %s, 'USAGE')", [role, namespace])
            and one(cursor, "select has_table_privilege(%s, %s::oid, 'SELECT')", [role, row[0]])
        ]
        print(f"    {namespace}.{name}: {', '.join(readers) if readers else 'none of ' + ', '.join(roles)}")
        if namespace == "net":
            # Supabase grants pg_net's tables to PUBLIC (owner supabase_admin; postgres cannot
            # revoke it). Plane only sends single-use, 10-minute runner tokens through them.
            continue
        if user in readers:
            report(False, f"{user} can read {namespace}.{name}")
    print("    note: net.* is readable by every role on Supabase; Plane's runner tokens are single-use")


def main():
    parser = argparse.ArgumentParser(description="Read-only check of Plane's database connections")
    parser.add_argument("--env-file", default=os.path.join(API_DIR, ".env.production"))
    parser.add_argument("--from-environment", action="store_true", help="Use the process environment instead")
    parser.add_argument("--skip-migration-role", action="store_true")
    args = parser.parse_args()

    if args.from_environment:
        environ = dict(os.environ)
    else:
        if not os.path.exists(args.env_file):
            sys.exit(f"{args.env_file} not found")
        environ = read_env_file(args.env_file)
        print(f"Reading {os.path.abspath(args.env_file)}")

    schema = (environ.get("DB_SCHEMA") or "").strip() or None
    protected = [t.strip() for t in (environ.get("PROTECTED_TABLES") or DEFAULT_PROTECTED).split(",") if t.strip()]

    check_connection("Application role (runtime)", runtime_database_url(environ), schema, protected, is_app=True)
    if not args.skip_migration_role:
        check_connection("Migration role", migration_database_url(environ), schema, protected, is_app=False)

    print()
    if failures:
        print(f"{len(failures)} check(s) failed.")
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
