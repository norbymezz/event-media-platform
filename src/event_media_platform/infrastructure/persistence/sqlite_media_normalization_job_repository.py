"""SQLite repository for media normalization jobs."""

import json
from contextlib import closing
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from event_media_platform.application.ports import (
    MediaNormalizationJobRepository,
)
from event_media_platform.domain.entities import (
    MediaAsset,
    MediaNormalizationAttempt,
    MediaNormalizationAttemptStatus,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    NormalizationJobClaim,
    NormalizationValidationReport,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.serialization import (
    media_asset_from_dict,
    media_asset_to_dict,
    normalization_validation_report_from_dict,
    normalization_validation_report_to_dict,
)


class SQLiteMediaNormalizationJobRepository(
    MediaNormalizationJobRepository
):
    """Persist normalization jobs and their state in SQLite."""

    def __init__(self, database: SQLiteDatabase) -> None:
        if not isinstance(database, SQLiteDatabase):
            raise TypeError("database debe ser SQLiteDatabase")
        self._database = database

    def create_if_absent(
        self,
        job: MediaNormalizationJob,
    ) -> MediaNormalizationJob:
        """Create a job unless its original/profile/version identity exists."""
        if not isinstance(job, MediaNormalizationJob):
            raise TypeError("job debe ser MediaNormalizationJob")

        values = self._job_to_values(job)

        with closing(self._database.connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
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
                    ON CONFLICT (
                        original_media_asset_id,
                        profile_id,
                        profile_version
                    ) DO NOTHING
                    """,
                    values,
                )

                row = connection.execute(
                    """
                    SELECT *
                    FROM media_normalization_jobs
                    WHERE original_media_asset_id = ?
                      AND profile_id = ?
                      AND profile_version = ?
                    """,
                    (
                        str(job.original_media_asset_id),
                        job.profile_id,
                        job.profile_version,
                    ),
                ).fetchone()

                if row is None:
                    raise RuntimeError(
                        "No se pudo recuperar el trabajo después de crearlo"
                    )

                result = self._job_from_row(row)
                connection.commit()
                return result
            except Exception:
                connection.rollback()
                raise

    def claim(
        self,
        job_id: UUID,
        lease_token: UUID,
        claimed_at: datetime,
        lease_expires_at: datetime,
    ) -> NormalizationJobClaim | None:
        """Atomically claim a job and create its processing attempt."""
        if not isinstance(job_id, UUID):
            raise TypeError("job_id debe ser UUID")
        if not isinstance(lease_token, UUID):
            raise TypeError("lease_token debe ser UUID")

        for field_name, value in (
            ("claimed_at", claimed_at),
            ("lease_expires_at", lease_expires_at),
        ):
            if not isinstance(value, datetime):
                raise TypeError(f"{field_name} debe ser datetime")
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{field_name} debe incluir zona horaria")

        if lease_expires_at <= claimed_at:
            raise ValueError(
                "lease_expires_at debe ser posterior a claimed_at"
            )

        with closing(self._database.connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    """
                    SELECT *
                    FROM media_normalization_jobs
                    WHERE id = ?
                    """,
                    (str(job_id),),
                ).fetchone()

                if row is None:
                    connection.commit()
                    return None

                status = MediaNormalizationJobStatus(row["status"])
                eligible = status in (
                    MediaNormalizationJobStatus.PENDING,
                    MediaNormalizationJobStatus.FAILED,
                )
                expired_attempt = None

                if status is MediaNormalizationJobStatus.PROCESSING:
                    current_expiration = datetime.fromisoformat(
                        row["lease_expires_at"]
                    )
                    eligible = current_expiration <= claimed_at
                    if eligible:
                        expired_attempt = connection.execute(
                            """
                            SELECT *
                            FROM media_normalization_attempts
                            WHERE job_id = ? AND lease_token = ?
                            """,
                            (str(job_id), row["lease_token"]),
                        ).fetchone()
                        if expired_attempt is None:
                            raise RuntimeError(
                                "No existe el intento asociado al lease vencido"
                            )

                if not eligible:
                    connection.commit()
                    return None

                if expired_attempt is not None:
                    expiration_text = expired_attempt["lease_expires_at"]
                    cursor = connection.execute(
                        """
                        UPDATE media_normalization_attempts
                        SET status = ?, finished_at = ?
                        WHERE id = ? AND status = ?
                        """,
                        (
                            MediaNormalizationAttemptStatus.LEASE_EXPIRED.value,
                            expiration_text,
                            expired_attempt["id"],
                            MediaNormalizationAttemptStatus.PROCESSING.value,
                        ),
                    )
                    if cursor.rowcount != 1:
                        raise RuntimeError(
                            "No se pudo cerrar el intento cuyo lease vencio"
                        )

                attempt_number = row["attempt_count"] + 1

                cursor = connection.execute(
                    """
                    UPDATE media_normalization_jobs
                    SET status = ?,
                        attempt_count = attempt_count + 1,
                        updated_at = ?,
                        started_at = ?,
                        finished_at = NULL,
                        lease_token = ?,
                        lease_expires_at = ?,
                        failure_reason = NULL,
                        validation_report_json = NULL
                    WHERE id = ?
                    """,
                    (
                        MediaNormalizationJobStatus.PROCESSING.value,
                        claimed_at.isoformat(),
                        claimed_at.isoformat(),
                        str(lease_token),
                        lease_expires_at.isoformat(),
                        str(job_id),
                    ),
                )
                if cursor.rowcount != 1:
                    raise RuntimeError(
                        "No se pudo actualizar el trabajo reclamado"
                    )

                attempt = MediaNormalizationAttempt(
                    id=uuid4(),
                    job_id=job_id,
                    attempt_number=attempt_number,
                    lease_token=lease_token,
                    started_at=claimed_at,
                    lease_expires_at=lease_expires_at,
                    status=MediaNormalizationAttemptStatus.PROCESSING,
                )

                connection.execute(
                    """
                    INSERT INTO media_normalization_attempts (
                        id,
                        job_id,
                        attempt_number,
                        lease_token,
                        started_at,
                        lease_expires_at,
                        status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(attempt.id),
                        str(attempt.job_id),
                        attempt.attempt_number,
                        str(attempt.lease_token),
                        attempt.started_at.isoformat(),
                        attempt.lease_expires_at.isoformat(),
                        attempt.status.value,
                    ),
                )

                updated_row = connection.execute(
                    """
                    SELECT *
                    FROM media_normalization_jobs
                    WHERE id = ?
                    """,
                    (str(job_id),),
                ).fetchone()

                result = NormalizationJobClaim(
                    self._job_from_row(updated_row),
                    attempt,
                )
                connection.commit()
                return result
            except Exception:
                connection.rollback()
                raise
    def complete(
        self,
        job_id: UUID,
        lease_token: UUID,
        derived_media_asset: MediaAsset,
        validation_report: NormalizationValidationReport,
        finished_at: datetime,
        storage_key: str,
        size_bytes: int,
        sha256: str,
    ) -> bool:
        """Atomically persist a derived asset and complete its current job."""
        if not isinstance(job_id, UUID):
            raise TypeError("job_id debe ser UUID")
        if not isinstance(lease_token, UUID):
            raise TypeError("lease_token debe ser UUID")
        if not isinstance(derived_media_asset, MediaAsset):
            raise TypeError("derived_media_asset debe ser MediaAsset")
        if not isinstance(
            validation_report, NormalizationValidationReport
        ):
            raise TypeError(
                "validation_report debe ser NormalizationValidationReport"
            )
        if not isinstance(finished_at, datetime):
            raise TypeError("finished_at debe ser datetime")
        if not isinstance(storage_key, str):
            raise TypeError("storage_key debe ser str")
        if not storage_key or storage_key != storage_key.strip():
            raise ValueError(
                "storage_key no puede estar vacía ni tener espacios externos"
            )
        if isinstance(size_bytes, bool) or not isinstance(size_bytes, int):
            raise TypeError("size_bytes debe ser int")
        if size_bytes < 0:
            raise ValueError("size_bytes no puede ser negativo")
        if not isinstance(sha256, str):
            raise TypeError("sha256 debe ser str")
        if len(sha256) != 64 or any(
            character not in "0123456789abcdefABCDEF"
            for character in sha256
        ):
            raise ValueError("sha256 debe contener exactamente 64 caracteres hexadecimales")
        if finished_at.tzinfo is None or finished_at.utcoffset() is None:
            raise ValueError("finished_at debe incluir zona horaria")

        asset_data = media_asset_to_dict(derived_media_asset)

        if asset_data["technical_metadata"] is None:
            raise ValueError(
                "El activo derivado debe incluir metadatos técnicos"
            )

        if not derived_media_asset.derived_from:
            raise ValueError(
                "El activo derivado debe declarar sus fuentes"
            )

        report_data = normalization_validation_report_to_dict(
            validation_report
        )

        report_json = json.dumps(
            report_data,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

        metadata_json = json.dumps(
            asset_data["technical_metadata"],
            sort_keys=True,
            separators=(",", ":"),
        )

        with closing(self._database.connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    """
                    SELECT
                        status,
                        lease_token,
                        started_at,
                        lease_expires_at,
                        original_media_asset_id,
                        derived_media_asset_id,
                        profile_id,
                        profile_version
                    FROM media_normalization_jobs
                    WHERE id = ?
                    """,
                    (str(job_id),),
                ).fetchone()

                if (
                    row is None
                    or row["status"]
                    != MediaNormalizationJobStatus.PROCESSING.value
                    or row["lease_token"] != str(lease_token)
                ):
                    connection.rollback()
                    return False

                started_at = datetime.fromisoformat(row["started_at"])
                lease_expires_at = datetime.fromisoformat(
                    row["lease_expires_at"]
                )

                if finished_at < started_at:
                    raise ValueError(
                        "finished_at no puede ser anterior a started_at"
                    )

                if finished_at >= lease_expires_at:
                    connection.rollback()
                    return False

                original_id = UUID(row["original_media_asset_id"])

                if derived_media_asset.id != UUID(
                    row["derived_media_asset_id"]
                ):
                    raise ValueError(
                        "El identificador del derivado no coincide "
                        "con el reservado por el trabajo"
                    )

                if original_id not in derived_media_asset.derived_from:
                    raise ValueError(
                        "El activo derivado debe incluir el original "
                        "entre sus fuentes"
                    )

                if (
                    derived_media_asset.normalization_profile_id
                    != row["profile_id"]
                    or derived_media_asset.normalization_profile_version
                    != row["profile_version"]
                ):
                    raise ValueError(
                        "El perfil del activo derivado no coincide "
                        "con el trabajo"
                    )

                if (
                    validation_report.profile_id != row["profile_id"]
                    or validation_report.profile_version
                    != row["profile_version"]
                ):
                    raise ValueError(
                        "El perfil del informe no coincide con el trabajo"
                    )

                cursor = connection.execute(
                    """
                    UPDATE media_normalization_jobs
                    SET status = ?,
                        updated_at = ?,
                        finished_at = ?,
                        lease_token = NULL,
                        lease_expires_at = NULL,
                        failure_reason = NULL,
                        validation_report_json = ?
                    WHERE id = ?
                      AND status = ?
                      AND lease_token = ?
                    """,
                    (
                        MediaNormalizationJobStatus.COMPLETED.value,
                        finished_at.isoformat(),
                        finished_at.isoformat(),
                        report_json,
                        str(job_id),
                        MediaNormalizationJobStatus.PROCESSING.value,
                        str(lease_token),
                    ),
                )

                if cursor.rowcount != 1:
                    connection.rollback()
                    return False

                connection.execute(
                    """
                    INSERT INTO media_assets (
                        id,
                        provenance,
                        created_at,
                        technical_metadata_json,
                        normalization_profile_id,
                        normalization_profile_version,
                        storage_key
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        asset_data["id"],
                        asset_data["provenance"],
                        asset_data["created_at"],
                        metadata_json,
                        asset_data["normalization_profile_id"],
                        asset_data["normalization_profile_version"],
                        storage_key,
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
                        (asset_data["id"], str(source_id), position)
                        for position, source_id in enumerate(
                            derived_media_asset.derived_from
                        )
                    ],
                )

                attempt_cursor = connection.execute(
                    """
                    UPDATE media_normalization_attempts
                    SET status = ?,
                        finished_at = ?,
                        storage_key = ?,
                        size_bytes = ?,
                        sha256 = ?,
                        validation_report_json = ?
                    WHERE job_id = ?
                      AND lease_token = ?
                      AND status = ?
                    """,
                    (
                        MediaNormalizationAttemptStatus.COMPLETED.value,
                        finished_at.isoformat(),
                        storage_key,
                        size_bytes,
                        sha256,
                        report_json,
                        str(job_id),
                        str(lease_token),
                        MediaNormalizationAttemptStatus.PROCESSING.value,
                    ),
                )
                if attempt_cursor.rowcount != 1:
                    connection.rollback()
                    return False

                connection.commit()
                return True
            except Exception:
                connection.rollback()
                raise
    def fail(
        self,
        job_id: UUID,
        lease_token: UUID,
        failure_reason: str,
        finished_at: datetime,
    ) -> bool:
        """Mark a processing job as failed when its lease token is current."""
        if not isinstance(job_id, UUID):
            raise TypeError("job_id debe ser UUID")
        if not isinstance(lease_token, UUID):
            raise TypeError("lease_token debe ser UUID")
        if not isinstance(failure_reason, str) or not failure_reason.strip():
            raise ValueError("failure_reason debe ser un texto no vacío")
        if not isinstance(finished_at, datetime):
            raise TypeError("finished_at debe ser datetime")
        if finished_at.tzinfo is None or finished_at.utcoffset() is None:
            raise ValueError("finished_at debe incluir zona horaria")

        with closing(self._database.connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    """
                    SELECT status, lease_token, started_at, lease_expires_at
                    FROM media_normalization_jobs
                    WHERE id = ?
                    """,
                    (str(job_id),),
                ).fetchone()

                if (
                    row is None
                    or row["status"] != MediaNormalizationJobStatus.PROCESSING.value
                    or row["lease_token"] != str(lease_token)
                ):
                    connection.commit()
                    return False

                started_at = datetime.fromisoformat(row["started_at"])
                lease_expires_at = datetime.fromisoformat(
                    row["lease_expires_at"]
                )
                if finished_at < started_at:
                    raise ValueError(
                        "finished_at no puede ser anterior a started_at"
                    )

                if finished_at >= lease_expires_at:
                    connection.commit()
                    return False

                cursor = connection.execute(
                    """
                    UPDATE media_normalization_jobs
                    SET status = ?,
                        updated_at = ?,
                        finished_at = ?,
                        lease_token = NULL,
                        lease_expires_at = NULL,
                        failure_reason = ?,
                        validation_report_json = NULL
                    WHERE id = ?
                      AND status = ?
                      AND lease_token = ?
                    """,
                    (
                        MediaNormalizationJobStatus.FAILED.value,
                        finished_at.isoformat(),
                        finished_at.isoformat(),
                        failure_reason,
                        str(job_id),
                        MediaNormalizationJobStatus.PROCESSING.value,
                        str(lease_token),
                    ),
                )

                if cursor.rowcount != 1:
                    connection.rollback()
                    return False

                attempt_cursor = connection.execute(
                    """
                    UPDATE media_normalization_attempts
                    SET status = ?,
                        finished_at = ?,
                        failure_reason = ?
                    WHERE job_id = ?
                      AND lease_token = ?
                      AND status = ?
                    """,
                    (
                        MediaNormalizationAttemptStatus.FAILED.value,
                        finished_at.isoformat(),
                        failure_reason,
                        str(job_id),
                        str(lease_token),
                        MediaNormalizationAttemptStatus.PROCESSING.value,
                    ),
                )
                if attempt_cursor.rowcount != 1:
                    connection.rollback()
                    return False

                connection.commit()
                return True
            except Exception:
                connection.rollback()
                raise
    def get(self, job_id: UUID) -> MediaNormalizationJob | None:
        """Retrieve a job by its identifier."""
        if not isinstance(job_id, UUID):
            raise TypeError("job_id debe ser UUID")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM media_normalization_jobs
                WHERE id = ?
                """,
                (str(job_id),),
            ).fetchone()

        return self._job_from_row(row) if row is not None else None

    def get_by_identity(
        self,
        original_media_asset_id: UUID,
        profile_id: str,
        profile_version: str,
    ) -> MediaNormalizationJob | None:
        """Retrieve a job by its original asset and profile identity."""
        if not isinstance(original_media_asset_id, UUID):
            raise TypeError("original_media_asset_id debe ser UUID")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("profile_id debe ser un texto no vacío")
        if not isinstance(profile_version, str) or not profile_version.strip():
            raise ValueError("profile_version debe ser un texto no vacío")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM media_normalization_jobs
                WHERE original_media_asset_id = ?
                  AND profile_id = ?
                  AND profile_version = ?
                """,
                (
                    str(original_media_asset_id),
                    profile_id,
                    profile_version,
                ),
            ).fetchone()

        return self._job_from_row(row) if row is not None else None

    @staticmethod
    def _job_to_values(job: MediaNormalizationJob) -> dict[str, Any]:
        """Convert a job into SQLite-compatible column values."""
        report_json = None
        if job.validation_report is not None:
            report_json = json.dumps(
                normalization_validation_report_to_dict(
                    job.validation_report
                ),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )

        return {
            "id": str(job.id),
            "original_media_asset_id": str(job.original_media_asset_id),
            "profile_id": job.profile_id,
            "profile_version": job.profile_version,
            "derived_media_asset_id": str(job.derived_media_asset_id),
            "status": job.status.value,
            "attempt_count": job.attempt_count,
            "created_at": job.created_at.isoformat(),
            "updated_at": job.updated_at.isoformat(),
            "started_at": (
                job.started_at.isoformat()
                if job.started_at is not None
                else None
            ),
            "finished_at": (
                job.finished_at.isoformat()
                if job.finished_at is not None
                else None
            ),
            "lease_token": (
                str(job.lease_token)
                if job.lease_token is not None
                else None
            ),
            "lease_expires_at": (
                job.lease_expires_at.isoformat()
                if job.lease_expires_at is not None
                else None
            ),
            "failure_reason": job.failure_reason,
            "validation_report_json": report_json,
        }

    @staticmethod
    def _job_from_row(row: Any) -> MediaNormalizationJob:
        """Reconstruct a validated domain job from a SQLite row."""
        report_data = (
            json.loads(row["validation_report_json"])
            if row["validation_report_json"] is not None
            else None
        )

        return MediaNormalizationJob(
            id=UUID(row["id"]),
            original_media_asset_id=UUID(
                row["original_media_asset_id"]
            ),
            profile_id=row["profile_id"],
            profile_version=row["profile_version"],
            derived_media_asset_id=UUID(
                row["derived_media_asset_id"]
            ),
            status=MediaNormalizationJobStatus(row["status"]),
            attempt_count=row["attempt_count"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            started_at=(
                datetime.fromisoformat(row["started_at"])
                if row["started_at"] is not None
                else None
            ),
            finished_at=(
                datetime.fromisoformat(row["finished_at"])
                if row["finished_at"] is not None
                else None
            ),
            lease_token=(
                UUID(row["lease_token"])
                if row["lease_token"] is not None
                else None
            ),
            lease_expires_at=(
                datetime.fromisoformat(row["lease_expires_at"])
                if row["lease_expires_at"] is not None
                else None
            ),
            failure_reason=row["failure_reason"],
            validation_report=(
                normalization_validation_report_from_dict(report_data)
                if report_data is not None
                else None
            ),
        )