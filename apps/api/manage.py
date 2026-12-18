#!/usr/bin/env python
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os
import sys

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")

    # Schema changes run as the migration role when one is configured (MIGRATION_DATABASE_URL
    # or MIGRATION_DB_*); everything else, the web app included, uses the application role.
    from plane.utils.database_url import MIGRATION_COMMANDS, use_migration_database

    if len(sys.argv) > 1 and sys.argv[1] in MIGRATION_COMMANDS and use_migration_database(os.environ):
        from django.conf import settings
        from django.utils.functional import empty

        if settings._wrapped is not empty:
            # Settings were loaded during the import above, with the application role.
            sys.exit(f"{sys.argv[1]}: Django settings were loaded too early; refusing to run as the wrong role")
        sys.stderr.write(f"{sys.argv[1]}: using the migration database role\n")

    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)
