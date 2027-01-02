"""Coordinación de la ingesta atómica de originales aportados por espectadores."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import BinaryIO, Callable
from uuid import UUID, uuid4

from event_media_platform.application.media_ingestion_errors import (
    MediaIngestionConflict,
)
from event_media_platform.application.ports import (
    MediaContentValidator,
    MediaIngestionRepository,
    MediaStorage,
)
from event_media_platform.domain.entities import (
    MediaAsset,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    NormalizationProfile,
)


RESERVATION_DURATION = timedelta(minutes=60)


class MediaIngestionError(RuntimeError):
    """Fallo de ingesta que conserva el error original y los de compensación."""

    def __init__(
        self,
        message: str,
        cause: Exception,
        compensation_errors: tuple[Exception, ...] = (),
    ) -> None:
        super().__init__(message)
        self.cause = cause
        self.compensation_errors = compensation_errors


class MediaIngestionService:
    """Valida y almacena originales mediante una reserva transaccional."""

    def __init__(
        self,
        ingestion_repository: MediaIngestionRepository,
        validator: MediaContentValidator,
        storage: MediaStorage,
        normalization_profile: NormalizationProfile,
    ) -> None:
        self._ingestion_repository = ingestion_repository
        self._validator = validator
        self._storage = storage
        self._normalization_profile = normalization_profile

    def ingest(
        self,
        participation_id: UUID,
        content: bytes,
    ) -> MediaAsset:
        """Conserva la interfaz basada en bytes mediante la ruta de streaming."""
        if not isinstance(content, bytes):
            raise TypeError("Media content must be bytes")

        return self.ingest_stream(
            participation_id,
            BytesIO(content),
        )

    def ingest_stream(
        self,
        participation_id: UUID,
        source: BinaryIO,
    ) -> MediaAsset:
        """Ingiere un flujo reposicionable con confirmación atómica.

        La reserva comprueba las precondiciones iniciales. El repositorio
        vuelve a validar participación, autorización y reserva al confirmar,
        evitando aceptar una carga si esas condiciones cambiaron durante
        la validación o el almacenamiento.

        El archivo se elimina si la confirmación no llega a completarse.
        """
        if not callable(getattr(source, "read", None)):
            raise TypeError("Media source must provide read()")

        self._seek_source(
            source,
            "Media source must be seekable and support seek(0)",
        )

        created_at = datetime.now(timezone.utc)
        reservation_token = uuid4()

        self._ingestion_repository.reserve(
            participation_id,
            reservation_token,
            created_at,
            created_at + RESERVATION_DURATION,
        )

        try:
            self._validator.validate_stream(source)

            self._seek_source(
                source,
                "Media source could not be repositioned after validation",
            )
        except Exception as error:
            self._release_after_failure(
                participation_id,
                reservation_token,
                error,
                "Media validation failed",
            )
            raise

        media_asset = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=created_at,
        )

        try:
            self._storage.store_stream(media_asset.id, source)
        except Exception as error:
            self._raise_failure(
                "Media storage failed",
                error,
                (
                    lambda: self._storage.delete(media_asset.id),
                    lambda: self._ingestion_repository.release(
                        participation_id,
                        reservation_token,
                    ),
                ),
            )

        normalization_job = MediaNormalizationJob(
            id=uuid4(),
            original_media_asset_id=media_asset.id,
            profile_id=self._normalization_profile.profile_id,
            profile_version=self._normalization_profile.version,
            derived_media_asset_id=uuid4(),
            status=MediaNormalizationJobStatus.PENDING,
            attempt_count=0,
            created_at=created_at,
            updated_at=created_at,
        )

        try:
            self._ingestion_repository.complete(
                participation_id,
                reservation_token,
                media_asset,
                normalization_job,
                str(media_asset.id),
                datetime.now(timezone.utc),
            )
        except MediaIngestionConflict as error:
            self._compensate_or_raise(
                "Media ingestion conflict compensation failed",
                error,
                (
                    lambda: self._storage.delete(media_asset.id),
                    lambda: self._ingestion_repository.release(
                        participation_id,
                        reservation_token,
                    ),
                ),
            )
            raise
        except Exception as error:
            self._raise_failure(
                "Media ingestion completion failed",
                error,
                (
                    lambda: self._storage.delete(media_asset.id),
                    lambda: self._ingestion_repository.release(
                        participation_id,
                        reservation_token,
                    ),
                ),
            )

        return media_asset

    @staticmethod
    def _seek_source(source: BinaryIO, message: str) -> None:
        """Reposiciona el flujo y normaliza los errores de seek."""
        try:
            source.seek(0)
        except (AttributeError, OSError, ValueError) as error:
            raise ValueError(message) from error

    def _release_after_failure(
        self,
        participation_id: UUID,
        reservation_token: UUID,
        cause: Exception,
        message: str,
    ) -> None:
        """Libera la reserva y conserva el error original."""
        self._compensate_or_raise(
            message,
            cause,
            (
                lambda: self._ingestion_repository.release(
                    participation_id,
                    reservation_token,
                ),
            ),
        )

    @staticmethod
    def _compensate_or_raise(
        message: str,
        cause: Exception,
        compensations: tuple[Callable[[], None], ...],
    ) -> None:
        """Ejecuta todas las compensaciones y conserva sus errores."""
        compensation_errors = []

        for compensation in compensations:
            try:
                compensation()
            except Exception as error:
                compensation_errors.append(error)

        if compensation_errors:
            raise MediaIngestionError(
                message,
                cause,
                tuple(compensation_errors),
            ) from cause

    @staticmethod
    def _raise_failure(
        message: str,
        cause: Exception,
        compensations: tuple[Callable[[], None], ...],
    ) -> None:
        """Compensa todos los efectos parciales y conserva el error original."""
        compensation_errors = []

        for compensation in compensations:
            try:
                compensation()
            except Exception as error:
                compensation_errors.append(error)

        raise MediaIngestionError(
            message,
            cause,
            tuple(compensation_errors),
        ) from cause
