"""Coordinación de la entrega individual de medios aportados por espectadores."""

from uuid import UUID

from event_media_platform.application.authorization_service import (
    AuthorizationService,
)
from event_media_platform.application.ports import (
    MediaAssetRepository,
    MediaStorage,
    ParticipationMediaRepository,
    ParticipationRepository,
)


class MediaDeliveryNotFound(LookupError):
    """El recurso solicitado no existe o no está asociado a la participación."""


class MediaDeliveryService:
    """Recupera originales cuya entrega individual está autorizada."""

    def __init__(
        self,
        participations: ParticipationRepository,
        authorizations: AuthorizationService,
        media_assets: MediaAssetRepository,
        participation_media: ParticipationMediaRepository,
        storage: MediaStorage,
    ) -> None:
        self._participations = participations
        self._authorizations = authorizations
        self._media_assets = media_assets
        self._participation_media = participation_media
        self._storage = storage

    def retrieve(
        self,
        participation_id: UUID,
        media_asset_id: UUID,
    ) -> bytes:
        """Devuelve el original tras verificar todos los controles de acceso.

        No exige autorización de publicación ni metadatos técnicos opcionales.
        """
        participation = self._participations.get(participation_id)

        if participation is None:
            raise MediaDeliveryNotFound("Participation does not exist")

        if not participation.is_current:
            raise PermissionError("Participation is not current")

        if not self._authorizations.is_granted(
            participation_id,
            "INDIVIDUAL_DELIVERY",
        ):
            raise PermissionError(
                "Individual delivery is not authorized"
            )

        associated_ids = self._participation_media.list_media_asset_ids(
            participation_id
        )

        if media_asset_id not in associated_ids:
            raise MediaDeliveryNotFound(
                "Media asset is not associated with this participation"
            )

        if self._media_assets.get(media_asset_id) is None:
            raise MediaDeliveryNotFound("Media asset does not exist")

        content = self._storage.retrieve(media_asset_id)

        if content is None:
            raise MediaDeliveryNotFound("Media content does not exist")

        if not isinstance(content, bytes):
            raise TypeError("Media storage must return bytes or None")

        return content