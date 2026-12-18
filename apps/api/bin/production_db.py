# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Prepare, apply and verify Plane's migrations on the production database from this machine.

    cd apps/api
    uv run python bin/production_db.py plan      # read-only: checks, baseline, migration plan
    uv run python bin/production_db.py migrate   # asks for confirmation, then applies
    uv run python bin/production_db.py verify    # read-only: tables, grants, other schemas
    uv run python bin/production_db.py storage   # upload, read, delete one test file
    uv run python bin/production_db.py health    # task queue and runner health (read-only)

Settings come from apps/api/.env.production (--env-file for another file); variables of
the same names already set in the shell are ignored, so a stray DATABASE_URL cannot
redirect the run. Each step is a separate `manage.py` process: manage.py itself switches
to the migration role (MIGRATION_DB_*) for migrate, createcachetable and
supabase_lockdown, supabase_admin_access; everything else runs as the runtime role (DB_*).

`plan` also records a fingerprint of the `public` and `storage` schemas (tables, owners,
grants, RLS, policies, buckets) in .production-db-baseline.json; `verify` compares the
database against it, so you can see that nothing outside the Plane schema changed. Both
files are written next to the env file.
Prints no passwords or connection strings.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys

API_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, API_DIR)

from plane.utils.database_url import migration_database_url  # noqa: E402
from plane.utils.env_file import read_env_file  # noqa: E402

BASELINE_FILE = PLAN_FILE = None  # set next to the env file in main()
WATCHED_SCHEMAS = ("public", "storage")
# Variables that pick the database: only the env file may set them.
DATABASE_VARIABLES = (
    "DATABASE_URL",
    "MIGRATION_DATABASE_URL",
    "DATABASE_MIGRATION_URL",
    "DATABASE_POOL_MODE",
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_SCHEMA",
    "DB_SSLMODE",
    "DB_USER",
    "DB_PASSWORD",
    "MIGRATION_DB_USER",
    "MIGRATION_DB_PASSWORD",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
)


def child_environment(env_file):
    values = read_env_file(env_file)
    if not values:
        sys.exit(f"{env_file} is missing or empty")
    environ = {k: v for k, v in os.environ.items() if k not in DATABASE_VARIABLES}
    environ.update(values)
    environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")
    environ["PLANE_LOG_TO_FILE"] = "0"
    environ["PYTHONUNBUFFERED"] = "1"
    return environ


def run(environ, *args, capture=False):
    command = [sys.executable, *args]
    print(f"\n$ {' '.join(args)}", flush=True)
    if capture:
        result = subprocess.run(command, cwd=API_DIR, env=environ, capture_output=True, text=True)
    else:
        result = subprocess.run(command, cwd=API_DIR, env=environ)
    return result


def must(result, step):
    if result.returncode != 0:
        if getattr(result, "stderr", None):
            print(result.stderr[-3000:])
        sys.exit(f"\nStopped: {step} failed (exit {result.returncode}). Nothing after it was run.")


def fingerprint(environ):
    """Catalog fingerprint of the schemas Plane must not touch (read-only)."""
    import psycopg

    url = migration_database_url(environ)
    if not url:
        sys.exit("No migration role configured (MIGRATION_DB_USER / MIGRATION_DB_PASSWORD)")
    with psycopg.connect(url, connect_timeout=15, prepare_threshold=None) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                "select n.nspname, c.relname, c.relkind::text, pg_get_userbyid(c.relowner), "
                "coalesce(c.relacl::text, ''), c.relrowsecurity, c.relforcerowsecurity "
                "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                "where n.nspname = any(%s) and c.relkind in ('r', 'p', 'v', 'm', 'f') order by 1, 2",
                [list(WATCHED_SCHEMAS)],
            )
            relations = [list(row) for row in cursor.fetchall()]
            cursor.execute(
                "select schemaname, tablename, policyname, cmd, roles::text, coalesce(qual, ''), "
                "coalesce(with_check, '') from pg_policies where schemaname = any(%s) order by 1, 2, 3",
                [list(WATCHED_SCHEMAS)],
            )
            policies = [list(row) for row in cursor.fetchall()]
            buckets = None
            cursor.execute("savepoint buckets")
            try:
                cursor.execute(
                    "select id, public, coalesce(file_size_limit::text, ''), "
                    "coalesce(allowed_mime_types::text, '') from storage.buckets order by id"
                )
                buckets = [list(row) for row in cursor.fetchall()]
            except psycopg.Error:
                cursor.execute("rollback to savepoint buckets")
    data = {"relations": relations, "policies": policies, "buckets": buckets}
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return {"sha256": digest, **data}


def summarize(snapshot):
    tables = [r for r in snapshot["relations"] if r[0] == "public"]
    buckets = snapshot["buckets"]
    bucket_text = ", ".join(b[0] for b in buckets) if buckets is not None else "not readable by this role"
    return f"{len(tables)} relations in public, {len(snapshot['policies'])} policies, buckets: {bucket_text}"


def compare(before, after):
    if before["sha256"] == after["sha256"]:
        print("  [PASS] public and storage schemas unchanged since the baseline")
        return True
    print("  [FAIL] public/storage changed since the baseline:")
    for key in ("relations", "policies", "buckets"):
        old = {json.dumps(x) for x in before.get(key) or []}
        new = {json.dumps(x) for x in after.get(key) or []}
        for row in sorted(old - new):
            print(f"      - {key}: {row}")
        for row in sorted(new - old):
            print(f"      + {key}: {row}")
    return False


def baseline(environ, refresh):
    if os.path.exists(BASELINE_FILE) and not refresh:
        with open(BASELINE_FILE, encoding="utf-8") as handle:
            saved = json.load(handle)
        print(f"\nBaseline of public/storage ({os.path.basename(BASELINE_FILE)}): {summarize(saved)}")
        return compare(saved, fingerprint(environ))
    snapshot = fingerprint(environ)
    with open(BASELINE_FILE, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=1)
    print(f"\nRecorded baseline of public/storage: {summarize(snapshot)}")
    return True


def plan(environ, env_file, refresh_baseline=False):
    must(run(environ, "bin/check_database.py", "--env-file", env_file), "connection check")
    if not baseline(environ, refresh_baseline):
        sys.exit("\nStopped: something outside the Plane schema changed since the baseline.")
    result = run(environ, "manage.py", "migrate", "--plan", capture=True)
    must(result, "migration plan")
    lines = [line for line in result.stdout.splitlines() if not line.startswith("{")]
    with open(PLAN_FILE, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    migrations = [line.strip() for line in lines if line and not line.startswith(" ") and "." in line]
    per_app = {}
    for name in migrations:
        app = name.split(".", 1)[0]
        per_app[app] = per_app.get(app, 0) + 1
    operations = sum(1 for line in lines if line.startswith("    "))
    if not migrations:
        print("  No pending migrations.")
    else:
        apps = ", ".join(f"{app} {count}" for app, count in sorted(per_app.items()))
        print(f"  {len(migrations)} pending migrations ({apps}), {operations} operations")
        print(f"  Full plan: {PLAN_FILE}")
    return len(migrations)


def verify(environ, env_file):
    ok = run(environ, "manage.py", "verify_plane_schema").returncode == 0
    ok = baseline(environ, False) and ok
    ok = run(environ, "bin/check_database.py", "--env-file", env_file).returncode == 0 and ok
    print("\nVerification passed." if ok else "\nVerification FAILED (see above).")
    return ok


def migrate(environ, env_file):
    pending = plan(environ, env_file)
    if not pending:
        print("\nNothing to migrate.")
        return verify(environ, env_file)
    user = environ.get("MIGRATION_DB_USER", "")
    target = user.split(".", 1)[1] if "." in user else environ.get("DB_HOST", "")
    print(f"\nAbout to apply {pending} migrations as {user or 'the migration role'} to {environ.get('DB_HOST')}.")
    print("Forward migrations only: nothing is dropped. Tables are created in schema", environ.get("DB_SCHEMA"))
    if input(f"Type {target} to continue: ").strip() != target:
        sys.exit("Not confirmed; nothing was changed.")
    must(run(environ, "manage.py", "migrate", "--noinput"), "migrate")
    must(run(environ, "manage.py", "createcachetable"), "createcachetable")
    must(run(environ, "manage.py", "supabase_lockdown"), "supabase_lockdown")
    must(run(environ, "manage.py", "supabase_admin_access"), "supabase_admin_access")
    must(run(environ, "manage.py", "migrate", "--check"), "pending-migration check")
    return verify(environ, env_file)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("plan", "migrate", "verify", "storage", "health"))
    parser.add_argument("--env-file", default=os.path.join(API_DIR, ".env.production"))
    parser.add_argument("--refresh-baseline", action="store_true", help="plan: record a new baseline")
    options = parser.parse_args()
    global BASELINE_FILE, PLAN_FILE
    folder = os.path.dirname(os.path.abspath(options.env_file))
    BASELINE_FILE = os.path.join(folder, ".production-db-baseline.json")
    PLAN_FILE = os.path.join(folder, ".production-migration-plan.txt")
    environ = child_environment(options.env_file)
    if options.action == "plan":
        plan(environ, options.env_file, options.refresh_baseline)
    elif options.action == "migrate":
        sys.exit(0 if migrate(environ, options.env_file) else 1)
    elif options.action == "health":
        sys.exit(run(environ, "manage.py", "task_queue_health").returncode)
    elif options.action == "verify":
        sys.exit(0 if verify(environ, options.env_file) else 1)
    else:
        origin = environ.get("WEB_URL", "")
        args = ["manage.py", "check_storage"] + (["--origin", origin] if origin else [])
        sys.exit(run(environ, *args).returncode)


if __name__ == "__main__":
    main()
