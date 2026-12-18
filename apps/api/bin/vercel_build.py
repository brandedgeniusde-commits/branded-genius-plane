# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Build step for the API on Vercel (pyproject.toml [tool.vercel.scripts] build).

Does what bin/docker-entrypoint-api.sh does before starting the server, minus the server:
every step is idempotent and none deletes data. Vercel runs collectstatic itself.

Environment:
  PLANE_MIGRATE_ON_BUILD=1   apply Django migrations (forward only) and create the cache
                             table, as the migration role. Scope it per Vercel environment:
                             each environment must point at its own database. Leave it off
                             when migrations run elsewhere (the GitHub workflow): the build
                             then only checks that none are pending.
  MIGRATION_DATABASE_URL     the migration role's connection (or MIGRATION_DB_USER and
                             MIGRATION_DB_PASSWORD with the DB_* host); used only for the
                             steps above, never at runtime.
  PLANE_SUPABASE_SETUP=1     close the Supabase Data API and install the task queue cron jobs.
  MACHINE_SIGNATURE          instance signature for register_instance (default: random once).
"""

import os
import secrets
import sys

API_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def flag(name):
    return os.environ.get(name, "0").strip() == "1"


def main():
    sys.path.insert(0, API_DIR)
    os.chdir(API_DIR)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")

    from plane.utils.database_url import runtime_database_url, use_migration_database

    schema_changes = flag("PLANE_MIGRATE_ON_BUILD") or flag("PLANE_SUPABASE_SETUP")
    if schema_changes and use_migration_database(os.environ):
        from django.conf import settings as lazy_settings
        from django.utils.functional import empty

        if lazy_settings._wrapped is not empty:
            sys.exit("vercel_build: Django settings were loaded too early; refusing to run as the wrong role")
        print("vercel_build: using the migration database role")

    if not (runtime_database_url(os.environ) or os.environ.get("POSTGRES_HOST")):
        print("vercel_build: no database configured; skipping database steps")
        return

    import django
    from django.conf import settings
    from django.core.management import call_command

    django.setup()

    if flag("PLANE_MIGRATE_ON_BUILD"):
        call_command("migrate", interactive=False)
    else:
        try:
            call_command("migrate", check_unapplied=True, verbosity=0)
        except SystemExit:
            sys.exit(
                "vercel_build: the database has unapplied migrations. Apply them first "
                "(`python manage.py migrate`) or set PLANE_MIGRATE_ON_BUILD=1 for this environment."
            )

    if settings.CACHE_BACKEND == "database":
        # No-op when the table exists; creating it needs the migration role.
        call_command("createcachetable")

    call_command("register_instance", os.environ.get("MACHINE_SIGNATURE") or secrets.token_hex(32))
    call_command("configure_instance")

    if flag("PLANE_SUPABASE_SETUP"):
        call_command("supabase_setup")


if __name__ == "__main__":
    main()
