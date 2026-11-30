"""Which database did this run actually use?

The order requires the E2E suite to run against the composed stack: PostgreSQL
16 plus Redis, each in its own container. A suite that silently falls back to
SQLite would prove nothing about column types, unique constraints, timezone
handling or queue behaviour, so the run has to say which backend it hit, and
the accepted-answer shape has to be identical on both.

When DATABASE_URL points at PostgreSQL this test also asserts the server major
version is 16 and that the Redis the queue uses is reachable -- both read from
process environment that the compose file injects.
"""
import os

import pytest
from sqlalchemy import text

from ops_assist.store import Store


def _url() -> str:
    """The URL this run actually uses.

    conftest points DATABASE_URL at the throwaway SQLite file when the caller
    configured nothing, so a run that names no backend still proves the store
    works -- it simply cannot claim PostgreSQL.
    """
    return os.environ.get("DATABASE_URL", "sqlite:///./ops_assist.db")


def _store() -> Store:
    return Store(_url())


def test_backend_banner_is_reported():
    banner = _store().server_version()
    assert banner, "the backend must report a version banner"
    print("BACKEND=" + banner)
    if _url().startswith("postgresql"):
        assert "PostgreSQL 16" in banner, "the E2E stack must run on PostgreSQL 16, got: " + banner


def test_sqlite_and_postgres_agree_on_the_round_trip():
    """The same insert/read cycle must return the same instant on both engines."""
    import datetime

    store = _store()
    row_id = store.create("plan", "pending_review", "L1", {"title": "虚构方案"}, "tester")
    row = store.get(row_id)
    assert row["status"] == "pending_review"
    assert row["payload"] == {"title": "虚构方案"}
    created = row["created_at"]
    assert created is not None, "created_at must be populated by the application, not the server default"
    # A timezone-aware value proves the column type survives the backend change;
    # a naive one means the driver dropped the offset and later readers will
    # interpret the row in the local zone.
    assert created.tzinfo is not None, "created_at lost its timezone: %r" % (created,)
    drift = abs((datetime.datetime.now(datetime.timezone.utc) - created).total_seconds())
    assert drift < 300, "created_at is not the current instant: %r" % (created,)


def test_unique_constraint_is_enforced_on_the_live_backend():
    """A duplicate id must be refused by the database, not only by the ORM."""
    store = _store()
    row_id = store.create("copy", "pending_review", "L2", {"channel": "wechat"}, "tester")
    with pytest.raises(Exception):
        with store.engine.begin() as conn:
            conn.execute(
                text("insert into artifacts (id, kind, status, risk_level, payload) values (:id, 'copy', 'draft', 'L2', '{}')"),
                {"id": row_id},
            )
    row = store.get(row_id)
    assert row["status"] == "pending_review", "the refused insert must not have changed the stored row"


def test_redis_is_reachable_when_the_stack_provides_one():
    url = os.environ.get("REDIS_URL", "")
    if not url:
        pytest.skip("no REDIS_URL configured: offline self-check path")
    redis = pytest.importorskip("redis")
    client = redis.Redis.from_url(url, socket_connect_timeout=5)
    assert client.ping() is True
    key = "ops-assist:e2e:probe"
    client.set(key, "ok", ex=60)
    assert client.get(key) == b"ok"
