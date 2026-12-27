
from datetime import datetime, timezone
from typing import Callable
from uuid import UUID, uuid4

from event_media_platform.application.authorization_service import (
    AuthorizationService,
)
from event_media_platform.application.ports import (
    MediaAssetRepository,
    MediaContentValidator,
    MediaStorage,
    ParticipationMediaRepository,
    ParticipationRepository,
)
from event_media_platform.domain.entities import MediaAsset


class MediaIngestionError(RuntimeError):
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
    def __init__(
        self,
        participations: ParticipationRepository,
        authorizations: AuthorizationService,
        validator: MediaContentValidator,
        storage: MediaStorage,
        media_assets: MediaAssetRepository,
        participation_media: ParticipationMediaRepository,
    ) -> None:
        self._participations = participations
        self._authorizations = authorizations
        self._validator = validator
        self._storage = storage
        self._media_assets = media_assets
        self._participation_media = participation_media

    def ingest(
        self,
        participation_id: UUID,
        content: bytes,
    ) -> MediaAsset:
        participation = self._participations.get(participation_id)

        if participation is None:
            raise ValueError("Participation does not exist")
        if not participation.is_current:
            raise PermissionError("Participation is not current")
        if not self._authorizations.is_granted(
            participation_id,
            "INDIVIDUAL_DELIVERY",
        ):
            raise PermissionError(
                "Individual delivery is not authorized"
            )

        self._validator.validate(content)

        media_asset = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=datetime.now(timezone.utc),
        )

        try:
            self._storage.store(media_asset.id, content)
        except Exception as error:
            self._raise_failure(
                "Media storage failed",
                error,
                (lambda: self._storage.delete(media_asset.id),),
            )

        try:
            self._media_assets.add(media_asset)
        except Exception as error:
            self._raise_failure(
                "Media asset registration failed",
                error,
                (
                    lambda: self._media_assets.delete(media_asset.id),
                    lambda: self._storage.delete(media_asset.id),
                ),
            )

        try:
            self._participation_media.associate(
                participation_id,
                media_asset.id,
            )
        except Exception as error:
            self._raise_failure(
                "Media participation association failed",
                error,
                (
                    lambda: self._participation_media.dissociate(
                        participation_id,
                        media_asset.id,
                    ),
                    lambda: self._media_assets.delete(media_asset.id),
                    lambda: self._storage.delete(media_asset.id),
                ),
            )

        return media_asset

    @staticmethod
    def _raise_failure(
        message: str,
        cause: Exception,
        compensations: tuple[Callable[[], None], ...],
    ) -> None:
        compensation_errors = []

        for compensation in compensations:
            try:
                compensation()
            except Exception as error:
                compensation_errors.append(error)
                break

        raise MediaIngestionError(
            message,
            cause,
            tuple(compensation_errors),
        ) from cause
