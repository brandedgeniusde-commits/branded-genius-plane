# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Close Supabase's Data API (PostgREST) on Plane's tables.

Supabase's `anon` and `authenticated` roles use keys meant to be public. Plane does not
use the Data API and enforces its own permissions in Django, so those roles get no access
to Plane's objects. Only objects owned by the role running this command (the role that ran
the migrations) are touched: other tables in the same database, such as a website's tables
in `public`, keep their grants and policies.

- Revokes every privilege of `anon` and `authenticated` on the tables, sequences and
  functions this role owns in the schema, and on objects it creates there later.
- In a dedicated schema (DB_SCHEMA, e.g. `plane`), also revokes their USAGE and CREATE on
  the schema itself. Such a schema is not exposed by the Data API unless added in the
  dashboard; this keeps it closed even then.
- In `public`, enables row-level security with no policies (deny-all) on this role's
  tables. Not done in a dedicated schema: there the application usually connects as a
  different role than the owner (plane_app vs plane_migrator), and deny-all RLS would lock
  it out. `--rls` / `--no-rls` override the default.

Safe to run repeatedly; run it after every migration. Does nothing on a database without
the Supabase roles.
"""

from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.db import connection

from plane.utils.database_url import SCHEMA_NAME

API_ROLES = ("anon", "authenticated")


class Command(BaseCommand):
    help = "Revoke Supabase Data API access to Plane's tables"

    def add_arguments(self, parser):
        parser.add_argument("--schema", help="Schema to lock down (default: DB_SCHEMA, else public)")
        rls = parser.add_mutually_exclusive_group()
        rls.add_argument("--rls", dest="rls", action="store_true", default=None, help="Enable deny-all RLS")
        rls.add_argument("--no-rls", dest="rls", action="store_false", help="Leave row-level security as is")
        # Older flag, same as --no-rls.
        parser.add_argument("--skip-rls", action="store_true", help="Same as --no-rls")

    def handle(self, *args, **options):
        schema = options["schema"] or getattr(settings, "DATABASE_SCHEMA", None) or "public"
        if not SCHEMA_NAME.match(schema):
            raise CommandError(f"Invalid schema name: {schema!r}")
        dedicated = schema != "public"
        enable_rls = options["rls"] if options["rls"] is not None else not dedicated
        if options["skip_rls"]:
            enable_rls = False

        quote = connection.ops.quote_name
        with connection.cursor() as cursor:
            cursor.execute("SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", [list(API_ROLES)])
            roles = [row[0] for row in cursor.fetchall()]
            if not roles:
                self.stdout.write("No Supabase API roles (anon, authenticated) found; nothing to do.")
                return
            cursor.execute("SELECT 1 FROM pg_namespace WHERE nspname = %s", [schema])
            if cursor.fetchone() is None:
                raise CommandError(f"Schema {schema!r} does not exist")

            grantees = ", ".join(quote(role) for role in roles)
            quoted_schema = quote(schema)

            # Tables (incl. views and partitioned tables) and sequences owned by this role.
            cursor.execute(
                """
                SELECT c.relname, c.relkind, c.relrowsecurity
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = %s
                  AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
                  AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
                """,
                [schema],
            )
            relations = cursor.fetchall()
            for name, kind, _rls in relations:
                object_type = "SEQUENCE" if kind == "S" else "TABLE"
                cursor.execute(f"REVOKE ALL ON {object_type} {quoted_schema}.{quote(name)} FROM {grantees}")

            cursor.execute(
                """
                SELECT p.oid::regprocedure::text
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = %s
                  AND p.proowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
                """,
                [schema],
            )
            functions = [row[0] for row in cursor.fetchall()]
            for signature in functions:
                # regprocedure text is already schema-qualified and quoted where needed.
                cursor.execute(f"REVOKE ALL ON FUNCTION {signature} FROM {grantees}")

            # Objects this role creates later in the schema.
            for object_kind in ("TABLES", "SEQUENCES", "FUNCTIONS"):
                cursor.execute(
                    f"ALTER DEFAULT PRIVILEGES IN SCHEMA {quoted_schema} REVOKE ALL ON {object_kind} FROM {grantees}"
                )

            if dedicated:
                cursor.execute(f"REVOKE ALL ON SCHEMA {quoted_schema} FROM {grantees}")

            self.stdout.write(
                f"Revoked {', '.join(roles)} privileges on {len(relations)} relation(s) and "
                f"{len(functions)} function(s) owned by this role in schema {schema}"
                + (", and on the schema itself." if dedicated else ".")
            )

            if not enable_rls:
                return
            tables = [name for name, kind, rls in relations if kind in ("r", "p") and not rls]
            for table in tables:
                cursor.execute(f"ALTER TABLE {quoted_schema}.{quote(table)} ENABLE ROW LEVEL SECURITY")
            self.stdout.write(f"Enabled row-level security on {len(tables)} table(s) in schema {schema}.")
