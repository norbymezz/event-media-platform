import json
from contextlib import closing
from uuid import UUID

from event_media_platform.application.ports import MediaAssetRepository
from event_media_platform.domain.entities import MediaAsset
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.serialization import (
    media_asset_from_dict,
    media_asset_to_dict,
)


class SQLiteMediaAssetRepository(MediaAssetRepository):
    """SQLite repository for media assets and their derivation relations."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    def add(self, media_asset: MediaAsset) -> None:
        """Persist an asset and its source relations atomically.

        Every source asset must already exist. If insertion fails, the
        transaction is rolled back and no partial asset is retained.
        """
        if not isinstance(media_asset, MediaAsset):
            raise TypeError("media_asset must be MediaAsset")

        data = media_asset_to_dict(media_asset)
        technical_metadata = data["technical_metadata"]

        metadata_json = (
            json.dumps(
                technical_metadata,
                sort_keys=True,
                separators=(",", ":"),
            )
            if technical_metadata is not None
            else None
        )

        with closing(self._database.connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")

                connection.execute(
                    """
                    INSERT INTO media_assets (
                        id,
                        provenance,
                        created_at,
                        technical_metadata_json,
                        normalization_profile_id,
                        normalization_profile_version
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data["id"],
                        data["provenance"],
                        data["created_at"],
                        metadata_json,
                        data["normalization_profile_id"],
                        data["normalization_profile_version"],
                    ),
                )

                connection.executemany(
                    """
                    INSERT INTO media_asset_derivations (
                        media_asset_id,
                        source_media_asset_id,
                        position
                    )
                    VALUES (?, ?, ?)
                    """,
                    [
                        (data["id"], str(source_id), position)
                        for position, source_id in enumerate(
                            media_asset.derived_from
                        )
                    ],
                )

                connection.commit()

            except Exception:
                connection.rollback()
                raise

    def get(self, media_asset_id: UUID) -> MediaAsset | None:
        """Retrieve an asset and restore its ordered source relations."""
        if not isinstance(media_asset_id, UUID):
            raise TypeError("media_asset_id must be UUID")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM media_assets
                WHERE id = ?
                """,
                (str(media_asset_id),),
            ).fetchone()

            if row is None:
                return None

            derivations = connection.execute(
                """
                SELECT source_media_asset_id
                FROM media_asset_derivations
                WHERE media_asset_id = ?
                ORDER BY position
                """,
                (str(media_asset_id),),
            ).fetchall()

        metadata_json = row["technical_metadata_json"]

        data = {
            "id": row["id"],
            "provenance": row["provenance"],
            "created_at": row["created_at"],
            "derived_from": [
                item["source_media_asset_id"]
                for item in derivations
            ],
            "technical_metadata": (
                json.loads(metadata_json)
                if metadata_json is not None
                else None
            ),
            "normalization_profile_id": row["normalization_profile_id"],
            "normalization_profile_version": (
                row["normalization_profile_version"]
            ),
        }

        return media_asset_from_dict(data)

    def get_storage_key(self, media_asset_id: UUID) -> str | None:
        """Return the physical storage key associated with an asset.

        The storage key is infrastructure metadata and is deliberately kept
        outside the MediaAsset domain entity.
        """
        if not isinstance(media_asset_id, UUID):
            raise TypeError("media_asset_id must be UUID")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT storage_key
                FROM media_assets
                WHERE id = ?
                """,
                (str(media_asset_id),),
            ).fetchone()

        return row["storage_key"] if row is not None else None

    def delete(self, media_asset_id: UUID) -> None:
        """Delete an asset if no other asset derives from it.

        Deleting an unknown identifier is harmless. SQLite rejects deletion
        when the asset is still referenced as a source by another asset.
        """
        if not isinstance(media_asset_id, UUID):
            raise TypeError("media_asset_id must be UUID")

        with closing(self._database.connect()) as connection:
            connection.execute(
                """
                DELETE FROM media_assets
                WHERE id = ?
                """,
                (str(media_asset_id),),
            )
