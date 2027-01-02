import json
from contextlib import closing
from datetime import datetime, timezone
from uuid import UUID

from event_media_platform.application.media_ingestion_errors import (
    MediaIngestionConflict,
)
from event_media_platform.application.ports import MediaIngestionRepository
from event_media_platform.domain.entities import (
    MediaAsset,
    MediaNormalizationJob,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.serialization import (
    media_asset_to_dict,
)


class SQLiteMediaIngestionRepository(MediaIngestionRepository):
    """Coordinate spectator ingestion through atomic SQLite transactions."""

    _SPECTATOR_PROVENANCE = "SPECTATOR_UPLOAD"
    _DELIVERY_PURPOSE = "INDIVIDUAL_DELIVERY"

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    @staticmethod
    def _utc_timestamp(value: datetime, field_name: str) -> str:
        """Validate an aware datetime and serialize it as normalized UTC."""
        if not isinstance(value, datetime):
            raise TypeError(f"{field_name} must be datetime")

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must include a timezone")

        return value.astimezone(timezone.utc).isoformat(
            timespec="microseconds"
        )

    @staticmethod
    def _validate_uuid(value: UUID, field_name: str) -> None:
        if not isinstance(value, UUID):
            raise TypeError(f"{field_name} must be UUID")

    @staticmethod
    def _ensure_current_participation(
        connection,
        participation_id: UUID,
    ) -> None:
        row = connection.execute(
            """
            SELECT is_current
            FROM participations
            WHERE id = ?
            """,
            (str(participation_id),),
        ).fetchone()

        if row is None or not row["is_current"]:
            raise MediaIngestionConflict(
                "Participation does not exist or is no longer current"
            )

    @classmethod
    def _ensure_delivery_authorization(
        cls,
        connection,
        participation_id: UUID,
    ) -> None:
        row = connection.execute(
            """
            SELECT granted
            FROM authorizations
            WHERE participation_id = ?
              AND purpose = ?
            ORDER BY decision_sequence DESC
            LIMIT 1
            """,
            (str(participation_id), cls._DELIVERY_PURPOSE),
        ).fetchone()

        if row is None or not row["granted"]:
            raise MediaIngestionConflict(
                "Individual delivery authorization is not granted"
            )

    @classmethod
    def _ensure_no_spectator_original(
        cls,
        connection,
        participation_id: UUID,
    ) -> None:
        row = connection.execute(
            """
            SELECT 1
            FROM participation_media_assets AS association
            INNER JOIN media_assets AS asset
                ON asset.id = association.media_asset_id
            WHERE association.participation_id = ?
              AND asset.provenance = ?
            LIMIT 1
            """,
            (str(participation_id), cls._SPECTATOR_PROVENANCE),
        ).fetchone()

        if row is not None:
            raise MediaIngestionConflict(
                "A spectator original is already associated"
            )

    def reserve(
        self,
        participation_id: UUID,
        reservation_token: UUID,
        created_at: datetime,
        expires_at: datetime,
    ) -> None:
        """Atomically reserve an eligible participation for ingestion."""
        self._validate_uuid(participation_id, "participation_id")
        self._validate_uuid(reservation_token, "reservation_token")

        created_timestamp = self._utc_timestamp(created_at, "created_at")
        expires_timestamp = self._utc_timestamp(expires_at, "expires_at")

        if expires_at <= created_at:
            raise ValueError("expires_at must be later than created_at")

        with closing(self._database.connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")

                self._ensure_current_participation(
                    connection,
                    participation_id,
                )
                self._ensure_delivery_authorization(
                    connection,
                    participation_id,
                )
                self._ensure_no_spectator_original(
                    connection,
                    participation_id,
                )

                existing = connection.execute(
                    """
                    SELECT reservation_token, expires_at
                    FROM media_ingestion_reservations
                    WHERE participation_id = ?
                    """,
                    (str(participation_id),),
                ).fetchone()

                if existing is not None:
                    if existing["expires_at"] > created_timestamp:
                        raise MediaIngestionConflict(
                            "An unexpired ingestion reservation already exists"
                        )

                    connection.execute(
                        """
                        DELETE FROM media_ingestion_reservations
                        WHERE participation_id = ?
                        """,
                        (str(participation_id),),
                    )

                connection.execute(
                    """
                    INSERT INTO media_ingestion_reservations (
                        participation_id,
                        reservation_token,
                        created_at,
                        expires_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        str(participation_id),
                        str(reservation_token),
                        created_timestamp,
                        expires_timestamp,
                    ),
                )

                connection.commit()

            except Exception:
                connection.rollback()
                raise

    def complete(
        self,
        participation_id: UUID,
        reservation_token: UUID,
        media_asset: MediaAsset,
        normalization_job: MediaNormalizationJob,
        storage_key: str,
        completed_at: datetime,
    ) -> None:
        """Atomically persist the asset, derivations and participation link."""
        self._validate_uuid(participation_id, "participation_id")
        self._validate_uuid(reservation_token, "reservation_token")

        if not isinstance(media_asset, MediaAsset):
            raise TypeError("media_asset must be MediaAsset")
        if not isinstance(normalization_job, MediaNormalizationJob):
            raise TypeError(
                "normalization_job must be MediaNormalizationJob"
            )

        if normalization_job.original_media_asset_id != media_asset.id:
            raise ValueError(
                "normalization_job must reference the ingested media asset"
            )

        if normalization_job.status.value != "PENDING":
            raise ValueError(
                "normalization_job must have PENDING status"
            )

        if normalization_job.attempt_count != 0:
            raise ValueError(
                "normalization_job must have zero attempts"
            )

        if media_asset.provenance != self._SPECTATOR_PROVENANCE:
            raise ValueError(
                "media_asset provenance must be SPECTATOR_UPLOAD"
            )

        if not isinstance(storage_key, str) or not storage_key.strip():
            raise ValueError("storage_key must be a non-empty string")

        if storage_key != str(media_asset.id):
            raise ValueError(
                "storage_key must match the media asset UUID"
            )

        completed_timestamp = self._utc_timestamp(
            completed_at,
            "completed_at",
        )

        data = media_asset_to_dict(media_asset)
        technical_metadata = data["technical_metadata"]
        job_values = {
            "id": str(normalization_job.id),
            "original_media_asset_id": str(
                normalization_job.original_media_asset_id
            ),
            "profile_id": normalization_job.profile_id,
            "profile_version": normalization_job.profile_version,
            "derived_media_asset_id": str(
                normalization_job.derived_media_asset_id
            ),
            "status": normalization_job.status.value,
            "attempt_count": normalization_job.attempt_count,
            "created_at": normalization_job.created_at.isoformat(),
            "updated_at": normalization_job.updated_at.isoformat(),
            "started_at": None,
            "finished_at": None,
            "lease_token": None,
            "lease_expires_at": None,
            "failure_reason": None,
            "validation_report_json": None,
        }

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

                reservation = connection.execute(
                    """
                    SELECT reservation_token, expires_at
                    FROM media_ingestion_reservations
                    WHERE participation_id = ?
                    """,
                    (str(participation_id),),
                ).fetchone()

                if (
                    reservation is None
                    or reservation["reservation_token"]
                    != str(reservation_token)
                    or reservation["expires_at"] <= completed_timestamp
                ):
                    raise MediaIngestionConflict(
                        "Ingestion reservation is missing, expired or obsolete"
                    )

                self._ensure_current_participation(
                    connection,
                    participation_id,
                )
                self._ensure_delivery_authorization(
                    connection,
                    participation_id,
                )
                self._ensure_no_spectator_original(
                    connection,
                    participation_id,
                )

                connection.execute(
                    """
                    INSERT INTO media_assets (
                        id,
                        provenance,
                        created_at,
                        storage_key,
                        technical_metadata_json,
                        normalization_profile_id,
                        normalization_profile_version
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data["id"],
                        data["provenance"],
                        data["created_at"],
                        storage_key,
                        metadata_json,
                        data["normalization_profile_id"],
                        data["normalization_profile_version"],
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO media_normalization_jobs (
                        id,
                        original_media_asset_id,
                        profile_id,
                        profile_version,
                        derived_media_asset_id,
                        status,
                        attempt_count,
                        created_at,
                        updated_at,
                        started_at,
                        finished_at,
                        lease_token,
                        lease_expires_at,
                        failure_reason,
                        validation_report_json
                    )
                    VALUES (
                        :id,
                        :original_media_asset_id,
                        :profile_id,
                        :profile_version,
                        :derived_media_asset_id,
                        :status,
                        :attempt_count,
                        :created_at,
                        :updated_at,
                        :started_at,
                        :finished_at,
                        :lease_token,
                        :lease_expires_at,
                        :failure_reason,
                        :validation_report_json
                    )
                    """,
                    job_values,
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

                connection.execute(
                    """
                    INSERT INTO participation_media_assets (
                        participation_id,
                        media_asset_id
                    )
                    VALUES (?, ?)
                    """,
                    (str(participation_id), data["id"]),
                )

                connection.execute(
                    """
                    DELETE FROM media_ingestion_reservations
                    WHERE participation_id = ?
                      AND reservation_token = ?
                    """,
                    (str(participation_id), str(reservation_token)),
                )

                connection.commit()

            except Exception:
                connection.rollback()
                raise

    def release(
        self,
        participation_id: UUID,
        reservation_token: UUID,
    ) -> None:
        """Release only the reservation identified by the supplied token."""
        self._validate_uuid(participation_id, "participation_id")
        self._validate_uuid(reservation_token, "reservation_token")

        with closing(self._database.connect()) as connection:
            connection.execute(
                """
                DELETE FROM media_ingestion_reservations
                WHERE participation_id = ?
                  AND reservation_token = ?
                """,
                (str(participation_id), str(reservation_token)),
            )
