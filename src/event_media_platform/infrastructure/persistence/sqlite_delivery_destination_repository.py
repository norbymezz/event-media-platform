from contextlib import closing
from datetime import datetime
from uuid import UUID

from event_media_platform.application.ports import (
    DeliveryDestinationRepository,
)
from event_media_platform.domain.entities import (
    DeliveryChannel,
    DeliveryDestination,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)


class SQLiteDeliveryDestinationRepository(DeliveryDestinationRepository):
    """SQLite persistence for participation delivery destinations."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    @staticmethod
    def _validate_destination(destination: DeliveryDestination) -> None:
        """Reject values that do not satisfy the repository contract."""
        if not isinstance(destination, DeliveryDestination):
            raise TypeError("destination must be DeliveryDestination")

    @staticmethod
    def _validate_identifier(identifier: UUID, name: str) -> None:
        """Validate UUID arguments before opening a database connection."""
        if not isinstance(identifier, UUID):
            raise TypeError(f"{name} must be UUID")

    @staticmethod
    def _to_entity(row) -> DeliveryDestination:
        """Reconstruct a domain entity from a persisted SQLite row."""
        return DeliveryDestination(
            id=UUID(row["id"]),
            participation_id=UUID(row["participation_id"]),
            channel=DeliveryChannel(row["channel"]),
            value=row["value"],
            created_at=datetime.fromisoformat(
                row["created_at"]
            ),
            updated_at=datetime.fromisoformat(
                row["updated_at"]
            ),
        )

    def add(self, destination: DeliveryDestination) -> None:
        """Persist a destination; foreign keys validate its participation."""
        self._validate_destination(destination)

        with closing(self._database.connect()) as connection:
            connection.execute(
                """
                INSERT INTO delivery_destinations (
                    id,
                    participation_id,
                    channel,
                    value,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(destination.id),
                    str(destination.participation_id),
                    destination.channel.value,
                    destination.value,
                    destination.created_at.isoformat(),
                    destination.updated_at.isoformat(),
                ),
            )

    def get(self, destination_id: UUID) -> DeliveryDestination | None:
        """Return a destination by identifier, if it exists."""
        self._validate_identifier(destination_id, "destination_id")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM delivery_destinations
                WHERE id = ?
                """,
                (str(destination_id),),
            ).fetchone()

        return self._to_entity(row) if row is not None else None

    def get_by_participation(
        self,
        participation_id: UUID,
    ) -> list[DeliveryDestination]:
        """Return all destinations for a participation in stable order."""
        self._validate_identifier(participation_id, "participation_id")

        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM delivery_destinations
                WHERE participation_id = ?
                ORDER BY created_at, id
                """,
                (str(participation_id),),
            ).fetchall()

        return [self._to_entity(row) for row in rows]

    def update(self, destination: DeliveryDestination) -> bool:
        """Update mutable fields without changing ownership or creation time.

        Return False when the destination does not exist or belongs to
        another participation.
        """
        self._validate_destination(destination)

        with closing(self._database.connect()) as connection:
            cursor = connection.execute(
                """
                UPDATE delivery_destinations
                SET channel = ?,
                    value = ?,
                    updated_at = ?
                WHERE id = ?
                  AND participation_id = ?
                """,
                (
                    destination.channel.value,
                    destination.value,
                    destination.updated_at.isoformat(),
                    str(destination.id),
                    str(destination.participation_id),
                ),
            )

        return cursor.rowcount == 1
