from collections.abc import Sequence
from contextlib import closing
from datetime import datetime, timezone
from uuid import UUID

from event_media_platform.application.ports import FunctionReader
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)


class FunctionProvisioningConflict(Exception):
    """Raised when an existing function has a different configuration."""


class SQLiteFunctionRepository(FunctionReader):
    """SQLite implementation of function lookup and provisioning."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    def exists(self, function_id: UUID) -> bool:
        if not isinstance(function_id, UUID):
            raise TypeError("function_id must be UUID")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM functions
                WHERE id = ?
                """,
                (str(function_id),),
            ).fetchone()

        return row is not None

    def list_enabled_tables(self, function_id: UUID) -> list[str]:
        """Return enabled table references belonging to a function.

        The query deliberately excludes disabled tables so application
        services cannot offer them as valid participation destinations.
        """
        if not isinstance(function_id, UUID):
            raise TypeError("function_id must be UUID")

        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                """
                SELECT table_reference
                FROM function_tables
                WHERE function_id = ?
                  AND enabled = 1
                ORDER BY table_reference
                """,
                (str(function_id),),
            ).fetchall()

        return [row["table_reference"] for row in rows]
    def provision(
        self,
        function_id: UUID,
        show_script_id: str,
        scheduled_at: datetime,
        table_references: Sequence[str],
    ) -> None:
        if not isinstance(function_id, UUID):
            raise TypeError("function_id must be UUID")

        if not isinstance(show_script_id, str):
            raise TypeError("show_script_id must be str")

        if not show_script_id.strip():
            raise ValueError("show_script_id must not be empty")

        if not isinstance(scheduled_at, datetime):
            raise TypeError("scheduled_at must be datetime")

        if (
            scheduled_at.tzinfo is None
            or scheduled_at.utcoffset() is None
        ):
            raise ValueError("scheduled_at must be timezone-aware")

        if (
            isinstance(table_references, (str, bytes))
            or not isinstance(table_references, Sequence)
        ):
            raise TypeError("table_references must be a sequence of strings")

        if not table_references:
            raise ValueError("At least one table reference is required")

        for reference in table_references:
            if not isinstance(reference, str):
                raise TypeError("Every table reference must be str")

            if not reference.strip():
                raise ValueError("Table references must not be empty")

        if len(set(table_references)) != len(table_references):
            raise ValueError("Table references must be unique")

        normalized_scheduled_at = (
            scheduled_at.astimezone(timezone.utc).isoformat()
        )
        normalized_tables = tuple(sorted(table_references))

        created_at = datetime.now(timezone.utc).isoformat()

        with closing(self._database.connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")

                existing_function = connection.execute(
                    """
                    SELECT show_script_id, scheduled_at
                    FROM functions
                    WHERE id = ?
                    """,
                    (str(function_id),),
                ).fetchone()

                if existing_function is not None:
                    existing_tables = connection.execute(
                        """
                        SELECT table_reference
                        FROM function_tables
                        WHERE function_id = ?
                        """,
                        (str(function_id),),
                    ).fetchall()

                    stored_tables = tuple(
                        sorted(
                            row["table_reference"]
                            for row in existing_tables
                        )
                    )

                    same_configuration = (
                        existing_function["show_script_id"]
                        == show_script_id
                        and existing_function["scheduled_at"]
                        == normalized_scheduled_at
                        and stored_tables == normalized_tables
                    )

                    if not same_configuration:
                        raise FunctionProvisioningConflict(
                            "The function already exists with a "
                            "different configuration"
                        )

                    connection.commit()
                    return None

                connection.execute(
                    """
                    INSERT INTO functions (
                        id,
                        show_script_id,
                        scheduled_at,
                        created_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        str(function_id),
                        show_script_id,
                        normalized_scheduled_at,
                        created_at,
                    ),
                )

                connection.executemany(
                    """
                    INSERT INTO function_tables (
                        function_id,
                        table_reference
                    )
                    VALUES (?, ?)
                    """,
                    [
                        (str(function_id), reference)
                        for reference in normalized_tables
                    ],
                )

                connection.commit()
                return None

            except Exception:
                connection.rollback()
                raise
