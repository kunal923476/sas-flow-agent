"""
Async SQLite audit store.

Every diagram generation request is written to an append-only
audit log so regulators and internal auditors can:
  • Reproduce any diagram from its input_hash
  • Track which model version was used
  • Verify token consumption and cache efficiency
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)

_DDL = """
CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at      TEXT    NOT NULL,
    job_name        TEXT    NOT NULL,
    mode            TEXT    NOT NULL,
    model_used      TEXT    NOT NULL,
    input_hash      TEXT    NOT NULL,
    validation_passed INTEGER NOT NULL DEFAULT 1,
    input_tokens    INTEGER NOT NULL DEFAULT 0,
    output_tokens   INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens  INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    metadata_json   TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_input_hash ON audit_log(input_hash);
CREATE INDEX IF NOT EXISTS idx_audit_job_name   ON audit_log(job_name);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_log(created_at);
"""


class AuditStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._session_factory = sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )

    @classmethod
    async def create(cls) -> "AuditStore":
        settings = get_settings()
        engine = create_async_engine(settings.audit_db_url, echo=False)
        store = cls(engine)
        await store._init_schema()
        return store

    async def _init_schema(self) -> None:
        async with self._engine.begin() as conn:
            for stmt in _DDL.strip().split(";"):
                stmt = stmt.strip()
                if stmt:
                    await conn.execute(text(stmt))

    async def record(
        self,
        *,
        job_name: str,
        mode: str,
        model_used: str,
        input_hash: str,
        validation_passed: bool,
        input_tokens: int,
        output_tokens: int,
        cache_read_tokens: int,
        cache_write_tokens: int,
        metadata: dict,
    ) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        async with self._session_factory() as session:
            async with session.begin():
                await session.execute(
                    text(
                        "INSERT INTO audit_log "
                        "(created_at, job_name, mode, model_used, input_hash, "
                        " validation_passed, input_tokens, output_tokens, "
                        " cache_read_tokens, cache_write_tokens, metadata_json) "
                        "VALUES (:created_at, :job_name, :mode, :model_used, :input_hash, "
                        " :validation_passed, :input_tokens, :output_tokens, "
                        " :cache_read_tokens, :cache_write_tokens, :metadata_json)"
                    ),
                    {
                        "created_at": ts,
                        "job_name": job_name,
                        "mode": mode,
                        "model_used": model_used,
                        "input_hash": input_hash,
                        "validation_passed": int(validation_passed),
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "cache_read_tokens": cache_read_tokens,
                        "cache_write_tokens": cache_write_tokens,
                        "metadata_json": json.dumps(metadata),
                    },
                )
        logger.debug("Audit record written: %s / %s", job_name, input_hash[:12])

    async def close(self) -> None:
        await self._engine.dispose()
