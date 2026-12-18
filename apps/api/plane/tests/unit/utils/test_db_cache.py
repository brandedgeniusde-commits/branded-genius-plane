# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Postgres cache and Redis-compatible client used when CACHE_BACKEND=database."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import caches
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from plane.utils.db_cache import MAX_KEY_LENGTH, glob_to_like
from plane.utils.db_redis import DatabaseRedis

DB_CACHES = {
    "default": {
        "BACKEND": "plane.utils.db_cache.PlaneDatabaseCache",
        "LOCATION": "plane_cache_test",
        "OPTIONS": {"MAX_ENTRIES": 10_000_000},
    }
}

INCREMENT_SCRIPT = (
    'local count = redis.call("INCR", KEYS[1]) '
    "if count == 1 then "
    '    redis.call("EXPIRE", KEYS[1], tonumber(ARGV[1])) '
    "end "
    "return count"
)


@pytest.fixture
def db_cache(db):
    with override_settings(CACHES=DB_CACHES, CACHE_BACKEND="database"):
        call_command("createcachetable", verbosity=0)
        cache = caches["default"]
        cache.clear()
        yield cache
        cache.clear()


@pytest.mark.unit
@pytest.mark.parametrize(
    "pattern, expected",
    [
        ("*abc*", "%abc%"),
        ("a?c", "a_c"),
        ("100%_done", "100\\%\\_done"),
        ("\\*literal\\?", "*literal?"),
        ("back\\\\slash", "back\\\\slash"),
    ],
)
def test_glob_to_like(pattern, expected):
    assert glob_to_like(pattern) == expected


@pytest.mark.unit
class TestPlaneDatabaseCache:
    def test_get_set_delete(self, db_cache):
        db_cache.set("k", {"a": 1}, 60)
        assert db_cache.get("k") == {"a": 1}
        db_cache.delete("k")
        assert db_cache.get("k") is None

    def test_incr_keeps_expiry(self, db_cache):
        db_cache.add("counter", 0, timeout=100)
        before = db_cache.ttl("counter")
        assert db_cache.incr("counter") == 1
        assert db_cache.incr("counter", 5) == 6
        assert db_cache.get("counter") == 6
        # Django's default incr would reset the expiry to the 300 s default timeout.
        assert db_cache.ttl("counter") <= before <= 100

    def test_incr_missing_key_raises(self, db_cache):
        with pytest.raises(ValueError):
            db_cache.incr("missing")

    def test_incr_with_ttl_sets_expiry_once(self, db_cache):
        assert db_cache.incr_with_ttl("window", 600) == 1
        first_ttl = db_cache.ttl("window")
        assert 590 <= first_ttl <= 600
        assert db_cache.incr_with_ttl("window", 5) == 2
        # Later increments do not move the window.
        assert db_cache.ttl("window") >= 590

    def test_incr_with_ttl_restarts_after_expiry(self, db_cache):
        db_cache.incr_with_ttl("window", 600)
        db_cache.incr_with_ttl("window", 600)
        expired = timezone.now() + timedelta(seconds=601)
        with patch("plane.utils.db_cache.timezone.now", return_value=expired):
            assert db_cache.incr_with_ttl("window", 600) == 1

    def test_ttl_values(self, db_cache):
        assert db_cache.ttl("nothing") == -2
        db_cache.set("forever", 1, timeout=None)
        assert db_cache.ttl("forever") == -1
        db_cache.set("short", 1, timeout=30)
        assert 25 <= db_cache.ttl("short") <= 30

    def test_delete_pattern_is_literal_outside_wildcards(self, db_cache):
        db_cache.set("/api/workspaces/acme/members/:u1", "acme")
        db_cache.set("/api/workspaces/acme/members/?page=2:u1", "acme2")
        db_cache.set("/api/workspaces/other/members/:u1", "other")
        db_cache.set("/api/workspaces/100%/members/:u1", "percent")

        deleted = db_cache.delete_pattern("*/api/workspaces/acme/members/*")

        assert deleted == 2
        assert db_cache.get("/api/workspaces/other/members/:u1") == "other"
        # A % in the key is not a SQL wildcard.
        assert db_cache.delete_pattern("*/api/workspaces/1%/members/*") == 0
        assert db_cache.get("/api/workspaces/100%/members/:u1") == "percent"

    def test_long_keys_are_hashed(self, db_cache):
        long_key = "/api/search/?q=" + "x" * 400
        other_long_key = "/api/search/?q=" + "x" * 399 + "y"
        db_cache.set(long_key, "a", 60)
        db_cache.set(other_long_key, "b", 60)
        assert len(db_cache.make_key(long_key)) <= MAX_KEY_LENGTH
        assert db_cache.get(long_key) == "a"
        assert db_cache.get(other_long_key) == "b"

    def test_delete_expired(self, db_cache):
        db_cache.set("old", 1, timeout=1)
        db_cache.set("new", 1, timeout=600)
        later = timezone.now() + timedelta(seconds=5)
        with patch("plane.utils.db_cache.timezone.now", return_value=later):
            assert db_cache.delete_expired() == 1
        assert db_cache.get("new") == 1


@pytest.mark.unit
class TestDatabaseRedis:
    def test_redis_instance_returns_database_client(self, db_cache):
        from plane.settings.redis import redis_instance

        assert isinstance(redis_instance(), DatabaseRedis)

    def test_context_manager_like_redis(self, db_cache):
        with DatabaseRedis() as client:
            assert client.set("ctx", "1", ex=60) is True
        assert DatabaseRedis().get("ctx") == b"1"

    def test_get_returns_bytes_like_redis(self, db_cache):
        client = DatabaseRedis()
        assert client.get("k") is None
        assert client.set("k", "value", ex=60) is True
        assert client.get("k") == b"value"

    def test_set_nx(self, db_cache):
        client = DatabaseRedis()
        assert client.set("lock", "true", nx=True, ex=300) is True
        assert client.set("lock", "true", nx=True, ex=300) is None

    def test_exists_delete_ttl(self, db_cache):
        client = DatabaseRedis()
        client.set("a", "1", ex=100)
        client.set("b", "1", ex=100)
        assert client.exists("a") == 1
        assert 95 <= client.ttl("a") <= 100
        assert client.delete("a", "b", "c") == 2
        assert client.exists("a") == 0
        assert client.ttl("a") == -2

    def test_keys_do_not_collide_with_django_cache_keys(self, db_cache):
        DatabaseRedis().set("shared", "redis", ex=60)
        db_cache.set("shared", "django", 60)
        assert DatabaseRedis().get("shared") == b"redis"
        assert db_cache.get("shared") == "django"

    def test_increment_script(self, db_cache):
        client = DatabaseRedis()
        assert client.eval(INCREMENT_SCRIPT, 1, "magic_a:issued", 600) == 1
        assert client.eval(INCREMENT_SCRIPT, 1, "magic_a:issued", 600) == 2
        assert 590 <= client.ttl("magic_a:issued") <= 600

    def test_increment_counts_on_from_a_set_value(self, db_cache):
        """Like Redis, INCR continues from an integer written with SET and keeps its expiry."""
        client = DatabaseRedis()
        client.set("attempts", 5, ex=100)
        assert client.eval(INCREMENT_SCRIPT, 1, "attempts", 600) == 6
        assert client.get("attempts") == b"6"
        assert 95 <= client.ttl("attempts") <= 100

    def test_increment_refuses_non_integer_values(self, db_cache):
        client = DatabaseRedis()
        client.set("word", "abc", ex=100)
        with pytest.raises(ValueError):
            client.eval(INCREMENT_SCRIPT, 1, "word", 600)

    def test_expire(self, db_cache):
        client = DatabaseRedis()
        assert client.expire("missing", 60) is False
        client.set("k", "v", ex=600)
        assert client.expire("k", 60) is True
        assert 55 <= client.ttl("k") <= 60
        assert client.get("k") == b"v"
        assert client.expire("k", 0) is True
        assert client.exists("k") == 0

    def test_magic_code_script_is_supported(self, db_cache):
        from plane.authentication.provider.credentials.magic_code import MagicCodeProvider

        assert DatabaseRedis().eval(MagicCodeProvider._INCREMENT_COUNTER_SCRIPT, 1, "k", 10) == 1

    def test_unknown_script_is_refused(self, db_cache):
        with pytest.raises(NotImplementedError):
            DatabaseRedis().eval("return 1", 0)


@pytest.mark.unit
class TestDatabaseRedisConcurrency:
    @pytest.mark.django_db(transaction=True)
    def test_concurrent_increments_are_not_lost(self):
        import threading

        from django.db import connections

        with override_settings(CACHES=DB_CACHES, CACHE_BACKEND="database"):
            call_command("createcachetable", verbosity=0)
            caches["default"].clear()
            results = []
            errors = []

            def worker():
                try:
                    for _ in range(10):
                        results.append(caches["default"].incr_with_ttl("concurrent", 600))
                except Exception as exc:  # pragma: no cover - surfaced by the assertion below
                    errors.append(exc)
                finally:
                    connections.close_all()

            threads = [threading.Thread(target=worker) for _ in range(5)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            assert not errors
            assert sorted(results) == list(range(1, 51))
            caches["default"].clear()
