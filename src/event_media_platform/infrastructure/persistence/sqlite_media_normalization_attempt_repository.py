"""SQLite repository for media normalization attempts."""

import json
from contextlib import closing
from datetime import datetime
from typing import Any
from uuid import UUID

from event_media_platform.application.ports import (
    MediaNormalizationAttemptRepository,
)
from event_media_platform.domain.entities import (
    MediaNormalizationAttempt,
    MediaNormalizationAttemptStatus,
    NormalizationValidationReport,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.serialization import (
    normalization_validation_report_from_dict,
    normalization_validation_report_to_dict,
)


class SQLiteMediaNormalizationAttemptRepository(
    MediaNormalizationAttemptRepository
):
    """Read normalization attempts persisted in SQLite."""

    def __init__(self, database: SQLiteDatabase) -> None:
        if not isinstance(database, SQLiteDatabase):
            raise TypeError("database debe ser SQLiteDatabase")
        self._database = database

    def get(
        self,
        attempt_id: UUID,
    ) -> MediaNormalizationAttempt | None:
        """Retrieve an attempt by its identifier."""
        if not isinstance(attempt_id, UUID):
            raise TypeError("attempt_id debe ser UUID")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM media_normalization_attempts
                WHERE id = ?
                """,
                (str(attempt_id),),
            ).fetchone()

        return self._attempt_from_row(row) if row is not None else None

    def get_by_job(
        self,
        job_id: UUID,
    ) -> tuple[MediaNormalizationAttempt, ...]:
        """Retrieve all attempts for a job in attempt-number order."""
        if not isinstance(job_id, UUID):
            raise TypeError("job_id debe ser UUID")

        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM media_normalization_attempts
                WHERE job_id = ?
                ORDER BY attempt_number ASC
                """,
                (str(job_id),),
            ).fetchall()

        return tuple(self._attempt_from_row(row) for row in rows)

    @staticmethod
    def _attempt_from_row(row: Any) -> MediaNormalizationAttempt:
        """Reconstruct a validated domain attempt from a SQLite row."""
        report_data = (
            json.loads(row["validation_report_json"])
            if row["validation_report_json"] is not None
            else None
        )

        return MediaNormalizationAttempt(
            id=UUID(row["id"]),
            job_id=UUID(row["job_id"]),
            attempt_number=row["attempt_number"],
            lease_token=UUID(row["lease_token"]),
            started_at=datetime.fromisoformat(row["started_at"]),
            lease_expires_at=datetime.fromisoformat(
                row["lease_expires_at"]
            ),
            status=MediaNormalizationAttemptStatus(row["status"]),
            finished_at=(
                datetime.fromisoformat(row["finished_at"])
                if row["finished_at"] is not None
                else None
            ),
            failure_reason=row["failure_reason"],
            storage_key=row["storage_key"],
            size_bytes=row["size_bytes"],
            sha256=row["sha256"],
            validation_report=(
                normalization_validation_report_from_dict(report_data)
                if report_data is not None
                else None
            ),
        )
