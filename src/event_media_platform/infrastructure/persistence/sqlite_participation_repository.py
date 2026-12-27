import sqlite3
from contextlib import closing
from uuid import UUID

from event_media_platform.application.ports import ParticipationRepository
from event_media_platform.domain.entities import Participation
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.serialization import (
    participation_from_dict,
    participation_to_dict,
)


class SQLiteParticipationRepository(ParticipationRepository):
    """SQLite implementation of the participation persistence contract."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    @staticmethod
    def _to_entity(row: sqlite3.Row | None) -> Participation | None:
        if row is None:
            return None

        data = dict(row)
        data["is_current"] = bool(data["is_current"])

        return participation_from_dict(data)

    def get(self, participation_id: UUID) -> Participation | None:
        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM participations
                WHERE id = ?
                """,
                (str(participation_id),),
            ).fetchone()

        return self._to_entity(row)

    def find_current(
        self,
        browser_reference: str,
        function_id: UUID,
        table_reference: str,
    ) -> Participation | None:
        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM participations
                WHERE browser_reference = ?
                  AND function_id = ?
                  AND table_reference = ?
                  AND is_current = 1
                """,
                (
                    browser_reference,
                    str(function_id),
                    table_reference,
                ),
            ).fetchone()

        return self._to_entity(row)

    def create_if_absent(self, participation: Participation) -> bool:
        if not isinstance(participation, Participation):
            raise TypeError("participation must be Participation")

        if not participation.is_current or participation.superseded_by is not None:
            raise ValueError(
                "A new participation must be current and have no successor"
            )

        data = participation_to_dict(participation)

        with closing(self._database.connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")

                table = connection.execute(
                    """
                    SELECT enabled
                    FROM function_tables
                    WHERE function_id = ?
                      AND table_reference = ?
                    """,
                    (
                        data["function_id"],
                        data["table_reference"],
                    ),
                ).fetchone()

                if table is None or not table["enabled"]:
                    connection.rollback()
                    return False

                current = connection.execute(
                    """
                    SELECT 1
                    FROM participations
                    WHERE browser_reference = ?
                      AND function_id = ?
                      AND table_reference = ?
                      AND is_current = 1
                    """,
                    (
                        data["browser_reference"],
                        data["function_id"],
                        data["table_reference"],
                    ),
                ).fetchone()

                if current is not None:
                    connection.rollback()
                    return False

                connection.execute(
                    """
                    INSERT INTO participations (
                        id,
                        function_id,
                        browser_reference,
                        table_reference,
                        created_at,
                        is_current,
                        superseded_by
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data["id"],
                        data["function_id"],
                        data["browser_reference"],
                        data["table_reference"],
                        data["created_at"],
                        int(data["is_current"]),
                        data["superseded_by"],
                    ),
                )

                connection.commit()
                return True

            except Exception:
                connection.rollback()
                raise

    def replace_current(
        self,
        previous_id: UUID,
        replacement: Participation,
    ) -> bool:
        if not isinstance(replacement, Participation):
            raise TypeError("replacement must be Participation")

        if not replacement.is_current or replacement.superseded_by is not None:
            raise ValueError(
                "A replacement must be current and have no successor"
            )

        if previous_id == replacement.id:
            return False

        data = participation_to_dict(replacement)

        with closing(self._database.connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")

                previous_row = connection.execute(
                    """
                    SELECT *
                    FROM participations
                    WHERE id = ?
                    """,
                    (str(previous_id),),
                ).fetchone()

                previous = self._to_entity(previous_row)

                if previous is None or not previous.is_current:
                    connection.rollback()
                    return False

                same_origin = (
                    previous.browser_reference == replacement.browser_reference
                    and previous.function_id == replacement.function_id
                    and previous.table_reference == replacement.table_reference
                )

                if not same_origin:
                    connection.rollback()
                    return False

                table = connection.execute(
                    """
                    SELECT enabled
                    FROM function_tables
                    WHERE function_id = ?
                      AND table_reference = ?
                    """,
                    (
                        data["function_id"],
                        data["table_reference"],
                    ),
                ).fetchone()

                if table is None or not table["enabled"]:
                    connection.rollback()
                    return False

                other_current = connection.execute(
                    """
                    SELECT 1
                    FROM participations
                    WHERE browser_reference = ?
                      AND function_id = ?
                      AND table_reference = ?
                      AND is_current = 1
                      AND id <> ?
                    """,
                    (
                        data["browser_reference"],
                        data["function_id"],
                        data["table_reference"],
                        str(previous_id),
                    ),
                ).fetchone()

                if other_current is not None:
                    connection.rollback()
                    return False

                updated = connection.execute(
                    """
                    UPDATE participations
                    SET is_current = 0,
                        superseded_by = ?
                    WHERE id = ?
                      AND is_current = 1
                    """,
                    (data["id"], str(previous_id)),
                )

                if updated.rowcount != 1:
                    connection.rollback()
                    return False

                connection.execute(
                    """
                    INSERT INTO participations (
                        id,
                        function_id,
                        browser_reference,
                        table_reference,
                        created_at,
                        is_current,
                        superseded_by
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data["id"],
                        data["function_id"],
                        data["browser_reference"],
                        data["table_reference"],
                        data["created_at"],
                        int(data["is_current"]),
                        data["superseded_by"],
                    ),
                )

                connection.commit()
                return True

            except Exception:
                connection.rollback()
                raise