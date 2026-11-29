"""Thin SQLAlchemy 2 Core persistence layer (SQLite by default, PostgreSQL via env)."""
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
)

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
    Column("created_at", DateTime),
    Column("updated_at", DateTime),
    Column("deleted_at", DateTime),
    Column("payload", Text),
)


class Store:
    def __init__(self, url: str) -> None:
        self.engine = create_engine(url, future=True)
        metadata.create_all(self.engine)

    def create(self, kind, status, risk_level, payload, created_by, org_id=None, site_id=None):
        row_id = str(uuid.uuid4())
        now = datetime.datetime.utcnow()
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

    def update(self, row_id, **fields):
        fields["updated_at"] = datetime.datetime.utcnow()
        if "payload" in fields:
            fields["payload"] = json.dumps(fields["payload"], ensure_ascii=False)
        with self.engine.begin() as conn:
            conn.execute(artifacts.update().where(artifacts.c.id == row_id).values(**fields))

