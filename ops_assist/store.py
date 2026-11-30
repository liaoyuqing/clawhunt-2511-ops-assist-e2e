"""Thin SQLAlchemy 2 Core persistence layer (SQLite by default, PostgreSQL via DATABASE_URL).

Timestamps are stored as timezone-aware UTC values: the same row must read back
the same instant whether it lives in SQLite or in PostgreSQL 16.
"""
import datetime
import json
import uuid

from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    text,
)
from sqlalchemy.types import TypeDecorator

class UtcDateTime(TypeDecorator):
    """Always store UTC and always hand back a timezone-aware value.

    SQLAlchemy's DateTime(timezone=True) keeps the offset on PostgreSQL but
    SQLite drops it silently, so the same row would read back differently
    depending on the backend. This decorator pins both sides: naive values are
    assumed to be UTC on the way in, and a naive value read back is labelled
    UTC on the way out.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=datetime.timezone.utc)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=datetime.timezone.utc)
        return value


metadata = MetaData()

artifacts = Table(
    "artifacts",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("kind", String(32), nullable=False),
    Column("status", String(32), nullable=False),
    Column("risk_level", String(8), nullable=False),
    Column("org_id", String(36)),
    Column("site_id", String(36)),
    Column("created_by", String(64)),
    Column("created_at", UtcDateTime),
    Column("updated_at", UtcDateTime),
    Column("deleted_at", UtcDateTime),
    Column("payload", Text),
)


class Store:
    def __init__(self, url: str) -> None:
        self.engine = create_engine(url, future=True)
        metadata.create_all(self.engine)

    def create(self, kind, status, risk_level, payload, created_by, org_id=None, site_id=None):
        row_id = str(uuid.uuid4())
        now = datetime.datetime.now(datetime.timezone.utc)
        with self.engine.begin() as conn:
            conn.execute(
                artifacts.insert().values(
                    id=row_id,
                    kind=kind,
                    status=status,
                    risk_level=risk_level,
                    org_id=org_id,
                    site_id=site_id,
                    created_by=created_by,
                    created_at=now,
                    updated_at=now,
                    payload=json.dumps(payload, ensure_ascii=False),
                )
            )
        return row_id

    def get(self, row_id):
        with self.engine.connect() as conn:
            row = conn.execute(artifacts.select().where(artifacts.c.id == row_id)).first()
        if row is None:
            return None
        data = dict(row._mapping)
        data["payload"] = json.loads(data["payload"]) if data["payload"] else {}
        return data

    def server_version(self) -> str:
        """Backend banner, so a run can prove which database it really used.

        PostgreSQL answers with the full server banner; SQLite has no such
        function and is labelled with its own library version instead.
        """
        dialect = self.engine.dialect.name
        with self.engine.connect() as conn:
            if dialect == "postgresql":
                return str(conn.execute(text("select version()")).scalar())
            return "SQLite " + str(conn.execute(text("select sqlite_version()")).scalar())

    def update(self, row_id, **fields):
        fields["updated_at"] = datetime.datetime.now(datetime.timezone.utc)
        if "payload" in fields:
            fields["payload"] = json.dumps(fields["payload"], ensure_ascii=False)
        with self.engine.begin() as conn:
            conn.execute(artifacts.update().where(artifacts.c.id == row_id).values(**fields))

