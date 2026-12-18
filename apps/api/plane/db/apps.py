# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.apps import AppConfig
from django.db.backends.signals import connection_created


def set_search_path(sender, connection, **kwargs):
    """Put Plane's schema (DB_SCHEMA) first on the search path of each new connection."""
    schema = connection.settings_dict.get("PLANE_SEARCH_PATH")
    if not schema or connection.vendor != "postgresql":
        return
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('search_path', %s, false)", [schema])


class DbConfig(AppConfig):
    name = "plane.db"

    def ready(self):
        connection_created.connect(set_search_path, dispatch_uid="plane.db.set_search_path")
