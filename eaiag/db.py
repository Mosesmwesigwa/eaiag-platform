"""Engine and session helpers."""

from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

import json
import logging

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings
from .models import AuditLog, Base


@lru_cache(maxsize=4)
def get_engine(url: str | None = None) -> Engine:
    return create_engine(url or get_settings().database_url, future=True)


log = logging.getLogger(__name__)


def init_db(url: str | None = None) -> list[str]:
    """Create missing tables and add missing columns, so an older database keeps working."""
    engine = get_engine(url)
    Base.metadata.create_all(engine)
    return upgrade_db(engine)


def _default_sql(column) -> str | None:
    """The column's plain Python default as an SQL literal, or None when it has none we can write."""
    default = column.default
    if default is None or default.is_sequence:
        return None
    value = default.arg
    if default.is_callable:  # e.g. default=list; skip time stamps and other changing values
        try:
            value = value(None)
        except Exception:  # noqa: BLE001 - any default we can't evaluate is simply left out
            return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    if isinstance(value, (list, dict)):
        return "'" + json.dumps(value).replace("'", "''") + "'"
    return None


def upgrade_db(engine: Engine) -> list[str]:
    """Add columns that newer versions of the models define but the database lacks.

    Free and simple: works on SQLite and PostgreSQL with ALTER TABLE ... ADD COLUMN. It only adds,
    never drops or changes, so it is safe to run every time. Back up the database before big upgrades.
    """
    added: list[str] = []
    existing = inspect(engine)
    tables = set(existing.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in tables:
                continue
            have = {c["name"] for c in existing.get_columns(table.name)}
            for column in table.columns:
                if column.name in have:
                    continue
                kind = column.type.compile(dialect=engine.dialect)
                default = _default_sql(column)
                sql = f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {kind}'
                if default is not None:
                    sql += f" DEFAULT {default}"
                conn.execute(text(sql))
                added.append(f"{table.name}.{column.name}")
    if added:
        log.warning("Database upgraded: added %s", ", ".join(added))
    return added


@contextmanager
def session_scope(url: str | None = None) -> Iterator[Session]:
    session = sessionmaker(get_engine(url), expire_on_commit=False)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def audit(session: Session, actor: str, action: str, detail: str = "") -> None:
    session.add(AuditLog(actor=actor, action=action, detail=detail))
