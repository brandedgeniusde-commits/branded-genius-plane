# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Postgres-backed cache for deployments without Redis (CACHE_BACKEND=database).

Django's DatabaseCache plus what Plane relies on from django-redis:

- ``incr`` is atomic (row lock) and keeps the key's expiry, like Redis INCR. Django's
  default ``incr`` is a get-then-set that resets the expiry to the default timeout.
- ``incr_with_ttl`` is Redis' ``INCR`` + ``EXPIRE on first increment`` in one step, used
  for fixed-window counters (sign-in codes, email-change codes).
- ``ttl`` returns the seconds left, with Redis' -1 (no expiry) and -2 (missing) values.
- ``delete_pattern`` takes django-redis glob patterns (``*``, ``?``, backslash escapes).
- Keys longer than the 255-character column are shortened with a hash suffix.

Create the table once with ``python manage.py createcachetable``.
"""

import base64
import hashlib
import pickle
from datetime import datetime, timedelta, timezone as dt_timezone

from django.core.cache.backends.db import DatabaseCache
from django.db import connections, router, transaction
from django.utils import timezone

MAX_KEY_LENGTH = 250
_HASHED_PREFIX_LENGTH = MAX_KEY_LENGTH - 41  # room for "#" + 40 hex characters


def glob_to_like(pattern):
    """Translate a Redis glob (``*``, ``?``, ``\\x`` escapes) to a SQL LIKE pattern using ``\\`` as escape."""
    out = []
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == "\\" and i + 1 < len(pattern):
            literal = pattern[i + 1]
            out.append("\\" + literal if literal in "%_\\" else literal)
            i += 2
            continue
        if char == "*":
            out.append("%")
        elif char == "?":
            out.append("_")
        elif char in "%_\\":
            out.append("\\" + char)
        else:
            out.append(char)
        i += 1
    return "".join(out)


def _redis_integer(value):
    """Read a stored counter like Redis INCR does: an int, or bytes/str holding an integer."""
    if isinstance(value, bool):
        raise ValueError("value is not an integer or out of range")
    if isinstance(value, int):
        return value
    if isinstance(value, (bytes, str)):
        try:
            return int(value)
        except ValueError:
            raise ValueError("value is not an integer or out of range") from None
    raise ValueError("value is not an integer or out of range")


class PlaneDatabaseCache(DatabaseCache):
    def make_key(self, key, version=None):
        full_key = super().make_key(key, version=version)
        if len(full_key) <= MAX_KEY_LENGTH:
            return full_key
        digest = hashlib.sha1(full_key.encode()).hexdigest()
        return f"{full_key[:_HASHED_PREFIX_LENGTH]}#{digest}"

    def _db_and_table(self, write=True):
        db = router.db_for_write(self.cache_model_class) if write else router.db_for_read(self.cache_model_class)
        connection = connections[db]
        return db, connection, connection.ops.quote_name(self._table)

    @staticmethod
    def _decode(connection, raw):
        raw = connection.ops.process_clob(raw)
        return pickle.loads(base64.b64decode(raw.encode()))

    def _encode(self, value):
        return base64.b64encode(pickle.dumps(value, self.pickle_protocol)).decode("latin1")

    @staticmethod
    def _as_aware(connection, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if timezone.is_naive(value):
            value = value.replace(tzinfo=dt_timezone.utc)
        return value

    def _locked_row(self, cursor, connection, table, key):
        cursor.execute(
            f"SELECT value, expires FROM {table} WHERE cache_key = %s FOR UPDATE",  # noqa: S608 (quoted table name)
            [key],
        )
        row = cursor.fetchone()
        if row is None:
            return None, None
        expires = self._as_aware(connection, row[1])
        if expires < timezone.now():
            return None, expires
        return self._decode(connection, row[0]), expires

    def incr(self, key, delta=1, version=None):
        key = self.make_and_validate_key(key, version=version)
        db, connection, table = self._db_and_table()
        with transaction.atomic(using=db), connection.cursor() as cursor:
            value, expires = self._locked_row(cursor, connection, table, key)
            if value is None:
                raise ValueError("Key '%s' not found" % key)
            new_value = value + delta
            cursor.execute(
                f"UPDATE {table} SET value = %s WHERE cache_key = %s",  # noqa: S608
                [self._encode(new_value), key],
            )
        return new_value

    def incr_with_ttl(self, key, ttl_seconds, version=None):
        """Increment ``key`` (starting from 0); a new or expired key expires ``ttl_seconds`` from now."""
        key = self.make_and_validate_key(key, version=version)
        db, connection, table = self._db_and_table()
        now = timezone.now()
        new_expires = connection.ops.adapt_datetimefield_value(now + timedelta(seconds=max(int(ttl_seconds), 1)))
        with transaction.atomic(using=db), connection.cursor() as cursor:
            # Create the row if missing, then lock it: concurrent callers serialize on the row.
            cursor.execute(
                f"INSERT INTO {table} (cache_key, value, expires) VALUES (%s, %s, %s) "  # noqa: S608
                "ON CONFLICT (cache_key) DO NOTHING",
                [key, self._encode(0), new_expires],
            )
            value, _expires = self._locked_row(cursor, connection, table, key)
            if value is None:
                new_value = 1
                cursor.execute(
                    f"UPDATE {table} SET value = %s, expires = %s WHERE cache_key = %s",  # noqa: S608
                    [self._encode(new_value), new_expires, key],
                )
            else:
                new_value = _redis_integer(value) + 1
                cursor.execute(
                    f"UPDATE {table} SET value = %s WHERE cache_key = %s",  # noqa: S608
                    [self._encode(new_value), key],
                )
        return new_value

    def ttl(self, key, version=None):
        key = self.make_and_validate_key(key, version=version)
        _db, connection, table = self._db_and_table(write=False)
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT expires FROM {table} WHERE cache_key = %s", [key])  # noqa: S608
            row = cursor.fetchone()
        if row is None:
            return -2
        expires = self._as_aware(connection, row[0])
        if expires.year >= 9999:  # timeout=None is stored as datetime.max
            return -1
        remaining = (expires - timezone.now()).total_seconds()
        return -2 if remaining <= 0 else int(remaining)

    def delete_pattern(self, pattern, version=None):
        """Delete every key matching the django-redis glob ``pattern``; returns the number deleted."""
        like = glob_to_like(DatabaseCache.make_key(self, pattern, version=version))
        db, connection, table = self._db_and_table()
        with connection.cursor() as cursor:
            cursor.execute(f"DELETE FROM {table} WHERE cache_key LIKE %s ESCAPE '\\'", [like])  # noqa: S608
            return cursor.rowcount

    def delete_expired(self):
        """Remove expired rows; run on a schedule so the table stays small."""
        db, connection, table = self._db_and_table()
        with connection.cursor() as cursor:
            cursor.execute(
                f"DELETE FROM {table} WHERE expires < %s",  # noqa: S608
                [connection.ops.adapt_datetimefield_value(timezone.now())],
            )
            return cursor.rowcount
