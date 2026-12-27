import sqlite3
from contextlib import closing
from datetime import datetime
from uuid import UUID, uuid4

from event_media_platform.application.ports import AuthorizationRepository
from event_media_platform.domain.entities import Authorization
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.serialization import (
    authorization_from_dict,
    authorization_to_dict,
)


class SQLiteAuthorizationRepository(AuthorizationRepository):
    """SQLite persistence for authorization decisions and their history."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    @staticmethod
    def _validate_record_arguments(
        participation_id: UUID,
        purpose: str,
        granted: bool,
        recorded_at: datetime,
    ) -> None:
        """Validate the repository input before opening a transaction."""
        if not isinstance(participation_id, UUID):
            raise TypeError("participation_id must be UUID")

        if not isinstance(purpose, str):
            raise TypeError("purpose must be a string")

        if not purpose.strip():
            raise ValueError("purpose must not be empty")

        if not isinstance(granted, bool):
            raise TypeError("granted must be bool")

        if not isinstance(recorded_at, datetime):
            raise TypeError("recorded_at must be datetime")

        if (
            recorded_at.tzinfo is None
            or recorded_at.utcoffset() is None
        ):
            raise ValueError("recorded_at must include a timezone")

    @staticmethod
    def _to_entity(row: sqlite3.Row) -> Authorization:
        """Convert a persisted row into its domain entity."""
        data = dict(row)
        data["granted"] = bool(data["granted"])
        return authorization_from_dict(data)

    def record(
        self,
        participation_id: UUID,
        purpose: str,
        granted: bool,
        recorded_at: datetime,
    ) -> Authorization:
        self._validate_record_arguments(
            participation_id,
            purpose,
            granted,
            recorded_at,
        )

        with closing(self._database.connect()) as connection:
            try:
                # Serialize writers. The current-participation check,
                # sequence allocation and insertion share this transaction.
                connection.execute("BEGIN IMMEDIATE")

                participation = connection.execute(
                    """
                    SELECT is_current
                    FROM participations
                    WHERE id = ?
                    """,
                    (str(participation_id),),
                ).fetchone()

                # Preserve the foreign-key error for an unknown participation.
                # A known but superseded participation is explicitly rejected.
                if (
                    participation is not None
                    and not participation["is_current"]
                ):
                    raise PermissionError(
                        "Participation is not current"
                    )

                row = connection.execute(
                    """
                    SELECT COALESCE(MAX(decision_sequence), 0) + 1
                        AS next_sequence
                    FROM authorizations
                    WHERE participation_id = ?
                      AND purpose = ?
                    """,
                    (str(participation_id), purpose),
                ).fetchone()

                authorization = Authorization(
                    id=uuid4(),
                    participation_id=participation_id,
                    purpose=purpose,
                    granted=granted,
                    recorded_at=recorded_at,
                    decision_sequence=row["next_sequence"],
                )
                data = authorization_to_dict(authorization)

                connection.execute(
                    """
                    INSERT INTO authorizations (
                        id,
                        participation_id,
                        purpose,
                        granted,
                        recorded_at,
                        decision_sequence
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data["id"],
                        data["participation_id"],
                        data["purpose"],
                        int(data["granted"]),
                        data["recorded_at"],
                        data["decision_sequence"],
                    ),
                )

                connection.commit()
                return authorization

            except Exception:
                connection.rollback()
                raise

    def get_by_participation(
        self,
        participation_id: UUID,
    ) -> list[Authorization]:
        if not isinstance(participation_id, UUID):
            raise TypeError("participation_id must be UUID")

        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM authorizations
                WHERE participation_id = ?
                ORDER BY purpose, decision_sequence
                """,
                (str(participation_id),),
            ).fetchall()

        return [self._to_entity(row) for row in rows]
