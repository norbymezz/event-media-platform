from contextlib import closing
from uuid import UUID

from event_media_platform.application.ports import ParticipationMediaRepository
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)


class SQLiteParticipationMediaRepository(ParticipationMediaRepository):
    """SQLite persistence for participation-to-media-asset associations."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    def associate(
        self,
        participation_id: UUID,
        media_asset_id: UUID,
    ) -> None:
        """Associate an existing participation with an existing media asset.

        Repeating an existing association is harmless. Foreign keys enforce
        the existence of both records.
        """
        if not isinstance(participation_id, UUID):
            raise TypeError("participation_id must be UUID")

        if not isinstance(media_asset_id, UUID):
            raise TypeError("media_asset_id must be UUID")

        with closing(self._database.connect()) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO participation_media_assets (
                    participation_id,
                    media_asset_id
                )
                VALUES (?, ?)
                """,
                (str(participation_id), str(media_asset_id)),
            )

    def dissociate(
        self,
        participation_id: UUID,
        media_asset_id: UUID,
    ) -> None:
        """Remove an association; succeed if it does not exist."""
        if not isinstance(participation_id, UUID):
            raise TypeError("participation_id must be UUID")

        if not isinstance(media_asset_id, UUID):
            raise TypeError("media_asset_id must be UUID")

        with closing(self._database.connect()) as connection:
            connection.execute(
                """
                DELETE FROM participation_media_assets
                WHERE participation_id = ?
                  AND media_asset_id = ?
                """,
                (str(participation_id), str(media_asset_id)),
            )

    def list_media_asset_ids(
        self,
        participation_id: UUID,
    ) -> list[UUID]:
        """Return associated media asset identifiers in stable order."""

        if not isinstance(participation_id, UUID):
            raise TypeError("participation_id must be UUID")

        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                """
                SELECT media_asset_id
                FROM participation_media_assets
                WHERE participation_id = ?
                ORDER BY media_asset_id
                """,
                (str(participation_id),),
            ).fetchall()

        return [UUID(row["media_asset_id"]) for row in rows]