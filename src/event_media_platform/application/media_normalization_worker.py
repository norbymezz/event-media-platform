
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from tempfile import TemporaryFile
from uuid import UUID, uuid4

from event_media_platform.application.media_normalization_service import (
    MediaNormalizationService,
)
from event_media_platform.application.ports import (
    MediaNormalizationJobRepository,
    MediaNormalizationStorage,
    NormalizationProfileRepository,
)
from event_media_platform.domain.entities import (
    MediaAsset,
    NormalizationExecutionStatus,
    NormalizationJobClaim,
    NormalizationValidationReport,
)


class MediaNormalizationWorkerStatus(str, Enum):
    NOT_CLAIMED = "NOT_CLAIMED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    LEASE_LOST = "LEASE_LOST"


@dataclass(frozen=True, slots=True)
class MediaNormalizationWorkerResult:
    job_id: UUID
    status: MediaNormalizationWorkerStatus
    attempt_number: int | None = None
    failure_reason: str | None = None
    validation_report: NormalizationValidationReport | None = None


class MediaNormalizationWorker:
    """Orquesta una ejecución de normalización bajo un lease existente.

    El worker no implementa persistencia, almacenamiento físico ni
    transformación audiovisual. Coordina los puertos de esas operaciones.
    Cada invocación intenta adquirir y ejecutar un único job.
    """

    def __init__(
        self,
        job_repository: MediaNormalizationJobRepository,
        profile_repository: NormalizationProfileRepository,
        storage: MediaNormalizationStorage,
        normalization_service: MediaNormalizationService,
        *,
        lease_duration: timedelta,
        clock: Callable[[], datetime] | None = None,
        token_factory: Callable[[], UUID] = uuid4,
    ) -> None:
        if not isinstance(lease_duration, timedelta):
            raise TypeError("lease_duration debe ser timedelta")

        if lease_duration <= timedelta(0):
            raise ValueError("lease_duration debe ser positiva")

        if not callable(clock) and clock is not None:
            raise TypeError("clock debe ser callable o None")

        if not callable(token_factory):
            raise TypeError("token_factory debe ser callable")

        self._jobs = job_repository
        self._profiles = profile_repository
        self._storage = storage
        self._normalization = normalization_service
        self._lease_duration = lease_duration
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._token_factory = token_factory

    def run(self, job_id: UUID) -> MediaNormalizationWorkerResult:
        """Intenta ejecutar un único job identificado explícitamente."""

        if not isinstance(job_id, UUID):
            raise TypeError("job_id debe ser UUID")

        claimed_at = self._now()
        lease_token = self._token_factory()

        if not isinstance(lease_token, UUID):
            raise TypeError("token_factory debe devolver UUID")

        claim = self._jobs.claim(
            job_id,
            lease_token,
            claimed_at,
            claimed_at + self._lease_duration,
        )

        if claim is None:
            return MediaNormalizationWorkerResult(
                job_id=job_id,
                status=MediaNormalizationWorkerStatus.NOT_CLAIMED,
            )

        return self._execute(claim)

    def _execute(
        self,
        claim: NormalizationJobClaim,
    ) -> MediaNormalizationWorkerResult:
        job = claim.job
        attempt_number = claim.attempt.attempt_number
        lease_token = claim.attempt.lease_token
        storage_key: str | None = None
        failure_reason: str | None = None

        try:
            profile = self._profiles.get(
                job.profile_id,
                job.profile_version,
            )

            if profile is None:
                failure_reason = (
                    "No existe la versión de perfil requerida."
                )
            else:
                source = self._storage.open_read(
                    job.original_media_asset_id
                )

                if source is None:
                    failure_reason = (
                        "No existe el archivo original en el almacenamiento."
                    )
                else:
                    with source:
                        with TemporaryFile(mode="w+b") as destination:
                            result = self._normalization.normalize(
                                source,
                                destination,
                                profile,
                            )

                            if (
                                result.execution.status
                                == NormalizationExecutionStatus.FAILED
                            ):
                                failure_reason = (
                                    result.execution.failure_reason
                                    or "La normalización falló."
                                )
                            else:
                                if result.validation_report is None:
                                    raise RuntimeError(
                                        "La ejecución completada no contiene "
                                        "un informe de validación."
                                    )

                                normalization_result = (
                                    result.execution.normalization_result
                                )

                                if normalization_result is None:
                                    raise RuntimeError(
                                        "La ejecución completada no contiene "
                                        "metadatos de salida."
                                    )

                                destination.seek(0)

                                receipt = self._storage.store_attempt(
                                    job.id,
                                    lease_token,
                                    destination,
                                )

                                storage_key = receipt.storage_key

                    if failure_reason is None:
                        finished_at = self._now()

                        derived_asset = MediaAsset(
                            id=job.derived_media_asset_id,
                            provenance="SYSTEM_GENERATED",
                            created_at=finished_at,
                            derived_from=(
                                job.original_media_asset_id,
                            ),
                            technical_metadata=(
                                normalization_result.output_metadata
                            ),
                            normalization_profile_id=job.profile_id,
                            normalization_profile_version=(
                                job.profile_version
                            ),
                        )

                        completed = self._jobs.complete(
                            job.id,
                            lease_token,
                            derived_asset,
                            result.validation_report,
                            finished_at,
                            receipt.storage_key,
                            receipt.size_bytes,
                            receipt.sha256,
                        )

        except Exception as error:
            failure_reason = self._exception_reason(error)

        if failure_reason is not None:
            cleanup_error = self._cleanup(storage_key)

            if cleanup_error is not None:
                failure_reason = (
                    f"{failure_reason}. Error de limpieza: {cleanup_error}"
                )

            return self._fail(
                job.id,
                lease_token,
                attempt_number,
                failure_reason,
            )

        if not completed:
            cleanup_error = self._cleanup(storage_key)

            reason = (
                "El lease dejó de ser válido antes de completar el job."
            )

            if cleanup_error is not None:
                reason = f"{reason} Error de limpieza: {cleanup_error}"

            return MediaNormalizationWorkerResult(
                job_id=job.id,
                status=MediaNormalizationWorkerStatus.LEASE_LOST,
                attempt_number=attempt_number,
                failure_reason=reason,
            )

        return MediaNormalizationWorkerResult(
            job_id=job.id,
            status=MediaNormalizationWorkerStatus.COMPLETED,
            attempt_number=attempt_number,
            validation_report=result.validation_report,
        )

    def _fail(
        self,
        job_id: UUID,
        lease_token: UUID,
        attempt_number: int,
        reason: str,
    ) -> MediaNormalizationWorkerResult:
        failure_reason = reason.strip()[:1000] or "Error de ejecución."

        failed = self._jobs.fail(
            job_id,
            lease_token,
            failure_reason,
            self._now(),
        )

        return MediaNormalizationWorkerResult(
            job_id=job_id,
            status=(
                MediaNormalizationWorkerStatus.FAILED
                if failed
                else MediaNormalizationWorkerStatus.LEASE_LOST
            ),
            attempt_number=attempt_number,
            failure_reason=failure_reason,
        )

    def _cleanup(self, storage_key: str | None) -> str | None:
        if storage_key is None:
            return None

        try:
            self._storage.delete_by_key(storage_key)
        except Exception as error:
            return self._exception_reason(error)

        return None

    def _now(self) -> datetime:
        value = self._clock()

        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise ValueError("clock debe devolver datetime con zona horaria")

        return value

    @staticmethod
    def _exception_reason(error: Exception) -> str:
        message = str(error).strip()

        if message:
            return f"{type(error).__name__}: {message}"

        return type(error).__name__
