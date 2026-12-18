# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Redis-compatible client stored in Postgres, returned by ``redis_instance()`` when
CACHE_BACKEND=database.

It covers exactly the commands Plane issues on a raw Redis client (``get``, ``set`` with
``ex``/``nx``, ``delete``, ``exists``, ``ttl``, ``expire`` and the INCR+EXPIRE counter script)
with the same return types as redis-py, so callers do not change. Keys live in the cache table
under their own version namespace, apart from Django cache keys. Any other command raises
NotImplementedError instead of silently doing something different.
"""

import re

from django.core.cache import caches

KEY_VERSION = "redis"

# Redis' INCR plus EXPIRE on the first increment, as used by the sign-in code counters.
_INCREMENT_WITH_EXPIRE = re.sub(
    r"\s+",
    " ",
    'local count = redis.call("INCR", KEYS[1]) '
    "if count == 1 then "
    '    redis.call("EXPIRE", KEYS[1], tonumber(ARGV[1])) '
    "end "
    "return count",
).strip()


def _normalize_script(script):
    return re.sub(r"\s+", " ", script).strip()


def _as_bytes(value):
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode()
    if isinstance(value, (int, float)):
        return str(value).encode()
    raise TypeError(f"Unsupported value type for the database Redis client: {type(value).__name__}")


class DatabaseRedis:
    def __init__(self, cache_alias="default"):
        self.cache = caches[cache_alias]
        if not hasattr(self.cache, "incr_with_ttl"):
            raise RuntimeError("CACHE_BACKEND=database requires plane.utils.db_cache.PlaneDatabaseCache")

    # redis.Redis can be used as a context manager and closed; keep that interface.
    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()

    def get(self, key):
        value = self.cache.get(key, version=KEY_VERSION)
        # Counters are stored as ints; redis-py returns every value as bytes.
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value).encode()
        return value

    def set(self, key, value, ex=None, nx=False):
        value = _as_bytes(value)
        if nx:
            return True if self.cache.add(key, value, timeout=ex, version=KEY_VERSION) else None
        self.cache.set(key, value, timeout=ex, version=KEY_VERSION)
        return True

    def delete(self, *keys):
        existing = sum(1 for key in keys if self.cache.has_key(key, version=KEY_VERSION))
        self.cache.delete_many(list(keys), version=KEY_VERSION)
        return existing

    def exists(self, *keys):
        return sum(1 for key in keys if self.cache.has_key(key, version=KEY_VERSION))

    def ttl(self, key):
        return self.cache.ttl(key, version=KEY_VERSION)

    def expire(self, key, seconds):
        seconds = int(seconds)
        if seconds <= 0:
            # Redis deletes a key given a non-positive expiry.
            return self.delete(key) == 1
        return bool(self.cache.touch(key, timeout=seconds, version=KEY_VERSION))

    def eval(self, script, numkeys, *keys_and_args):
        if _normalize_script(script) == _INCREMENT_WITH_EXPIRE and numkeys == 1:
            key, ttl_seconds = keys_and_args[0], keys_and_args[1]
            return self.cache.incr_with_ttl(key, int(ttl_seconds), version=KEY_VERSION)
        raise NotImplementedError("This Lua script is not supported by the database Redis client")
