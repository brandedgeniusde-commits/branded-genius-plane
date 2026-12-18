# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Database connection strings from the environment, shared by the settings, manage.py and
the deployment scripts. It imports nothing from Django so it can run before setup.

Runtime connection (the application role), first match wins:
  DATABASE_URL
  DB_USER, DB_PASSWORD, DB_HOST, DB_PORT (5432), DB_NAME (postgres), DB_SSLMODE

Migration connection (the role that owns the schema), first match wins:
  MIGRATION_DATABASE_URL
  DATABASE_MIGRATION_URL (older name)
  MIGRATION_DB_USER, MIGRATION_DB_PASSWORD, with MIGRATION_DB_HOST/PORT/NAME/SSLMODE
  falling back to the DB_* values

Building URLs from parts keeps each password in one variable and URL-encodes it, so
passwords may contain any character.
"""

import re
from urllib.parse import quote

SCHEMA_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")

# Management commands that change the schema or install database objects. Only these run
# with the migration role; the web application never sees its credentials.
MIGRATION_COMMANDS = frozenset(
    {
        "migrate",
        "createcachetable",
        "supabase_setup",
        "supabase_lockdown",
        "supabase_admin_access",
    }
)


def _get(environ, name, default=""):
    return (environ.get(name) or default).strip()


def build_url(user, password, host, port="5432", name="postgres", sslmode=""):
    """A postgresql:// URL with user and password percent-encoded."""
    if not (user and host):
        return None
    credentials = quote(user, safe="")
    if password:
        credentials += ":" + quote(password, safe="")
    url = f"postgresql://{credentials}@{host}:{port or '5432'}/{quote(name or 'postgres', safe='')}"
    if sslmode:
        url += f"?sslmode={quote(sslmode, safe='')}"
    return url


def runtime_database_url(environ):
    url = _get(environ, "DATABASE_URL")
    if url:
        return url
    return build_url(
        _get(environ, "DB_USER"),
        environ.get("DB_PASSWORD") or "",
        _get(environ, "DB_HOST"),
        _get(environ, "DB_PORT", "5432"),
        _get(environ, "DB_NAME", "postgres"),
        _get(environ, "DB_SSLMODE"),
    )


def migration_database_url(environ):
    url = _get(environ, "MIGRATION_DATABASE_URL") or _get(environ, "DATABASE_MIGRATION_URL")
    if url:
        return url
    return build_url(
        _get(environ, "MIGRATION_DB_USER"),
        environ.get("MIGRATION_DB_PASSWORD") or "",
        _get(environ, "MIGRATION_DB_HOST") or _get(environ, "DB_HOST"),
        _get(environ, "MIGRATION_DB_PORT") or _get(environ, "DB_PORT", "5432"),
        _get(environ, "MIGRATION_DB_NAME") or _get(environ, "DB_NAME", "postgres"),
        _get(environ, "MIGRATION_DB_SSLMODE") or _get(environ, "DB_SSLMODE"),
    )


def database_schema(environ):
    """The schema Plane's tables live in (DB_SCHEMA), or None for the role's default."""
    schema = _get(environ, "DB_SCHEMA")
    if not schema:
        return None
    if not SCHEMA_NAME.match(schema):
        raise ValueError(f"DB_SCHEMA must be a lowercase identifier, not {schema!r}")
    return schema


def use_migration_database(environ):
    """
    Point DATABASE_URL at the migration role, if one is configured, for a process that is
    about to change the schema. Returns True when it switched.
    """
    url = migration_database_url(environ)
    if not url:
        return False
    environ["DATABASE_URL"] = url
    # Migrations hold one connection for the whole run: session semantics.
    environ["DATABASE_POOL_MODE"] = "session"
    return True


def runtime_role(environ):
    """
    The PostgreSQL role the application connects as. Supabase's pooler takes
    `<role>.<project-ref>` as the user name; the role itself is the part before the dot.
    """
    from urllib.parse import unquote, urlsplit

    url = runtime_database_url(environ)
    if not url:
        return None
    parts = urlsplit(url)
    user = unquote(parts.username or "")
    if "." in user and (parts.hostname or "").endswith(".pooler.supabase.com"):
        user = user.split(".", 1)[0]
    return user or None
