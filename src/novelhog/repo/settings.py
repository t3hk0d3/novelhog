"""Small key/value store (spec section 4, `settings`) and the setting overrides kept in it."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy import delete, select

from novelhog.repo import db
from novelhog.repo.context import RepoContext
from novelhog.repo.schema import settings as settings_table
from novelhog.repo.sql import dialect_insert

_OVERRIDE = "config."
"""Rows with this key prefix hold a setting saved on the web page, as `{"value": ...}`."""


class Settings:
    """Reads and writes settings rows."""

    def __init__(self, context: RepoContext) -> None:
        self._engine = context.engine
        self._clock = context.clock

    def get(self, key: str) -> dict[str, Any] | None:
        """Return the stored value, or None if the key is missing."""
        with db.read(self._engine) as conn:
            statement = select(settings_table.c.value).where(settings_table.c.key == key)
            return conn.execute(statement).scalar_one_or_none()

    def put_if_absent(self, key: str, value: dict[str, Any]) -> bool:
        """Store `value` unless the key exists; return whether this call stored it.

        The insert ignores a conflict, so concurrent callers cannot both succeed.
        """
        statement = (
            dialect_insert(self._engine, settings_table)
            .values(key=key, value=value, updated_at=self._clock())
            .on_conflict_do_nothing(index_elements=["key"])
            .returning(settings_table.c.key)
        )
        with db.write(self._engine) as conn:
            return conn.execute(statement).first() is not None

    def overrides(self) -> dict[str, object]:
        """Return the stored setting overrides by key, unvalidated; a malformed row is None."""
        statement = select(settings_table.c.key, settings_table.c.value).where(
            settings_table.c.key.startswith(_OVERRIDE, autoescape=True)
        )
        with db.read(self._engine) as conn:
            rows = conn.execute(statement).all()
        return {
            row.key.removeprefix(_OVERRIDE): row.value.get("value")
            if isinstance(row.value, dict)
            else None
            for row in rows
        }

    def update_overrides(self, changes: Mapping[str, object | None]) -> None:
        """Store each value under its key, or remove the override for None; all or nothing."""
        now = self._clock()
        with db.write(self._engine) as conn:
            for key, value in sorted(changes.items()):  # one order, so savers cannot deadlock
                name = _OVERRIDE + key
                if value is None:
                    conn.execute(delete(settings_table).where(settings_table.c.key == name))
                    continue
                insert = dialect_insert(self._engine, settings_table).values(
                    key=name, value={"value": value}, updated_at=now
                )
                conn.execute(
                    insert.on_conflict_do_update(
                        index_elements=["key"],
                        set_={
                            "value": insert.excluded.value,
                            "updated_at": insert.excluded.updated_at,
                        },
                    )
                )
