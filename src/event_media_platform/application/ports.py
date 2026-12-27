from typing import Protocol
from uuid import UUID

from event_media_platform.domain.entities import (
    Authorization,
    MediaAsset,
    NormalizationExecutionResult,
    NormalizationProfile,
    Participation,
)


class FunctionReader(Protocol):
    def exists(self, function_id: UUID) -> bool:
        ...


class ParticipationRepository(Protocol):
    def add(self, participation: Participation) -> None:
        ...

    def get(self, participation_id: UUID) -> Participation | None:
        ...


class AuthorizationRepository(Protocol):
    def add(self, authorization: Authorization) -> None:
        ...

    def get_by_participation(
        self,
        participation_id: UUID,
    ) -> list[Authorization]:
        ...


class MediaNormalizer(Protocol):
    """Puerto técnico para transformar e inspeccionar contenido audiovisual.

    La implementación puede utilizar FFmpeg, FFprobe u otra tecnología.
    Debe devolver el resultado de la ejecución, pero no decidir si cumple
    el perfil: esa responsabilidad corresponde al servicio de aplicación.
    """

    def normalize(
        self,
        content: bytes,
        profile: NormalizationProfile,
    ) -> NormalizationExecutionResult:
        """Ejecuta la transformación y devuelve su resultado técnico."""
        ...


class MediaAssetRepository(Protocol):
    def add(self, media_asset: MediaAsset) -> None:
        ...

    def get(self, media_asset_id: UUID) -> MediaAsset | None:
        ...

    def delete(self, media_asset_id: UUID) -> None:
        """Delete an asset; succeed if it does not exist."""
        ...


class MediaStorage(Protocol):
    def store(self, media_asset_id: UUID, content: bytes) -> None:
        ...

    def retrieve(self, media_asset_id: UUID) -> bytes | None:
        ...

    def delete(self, media_asset_id: UUID) -> None:
        """Delete stored content; succeed if it does not exist."""
        ...


class ParticipationMediaRepository(Protocol):
    def associate(
        self,
        participation_id: UUID,
        media_asset_id: UUID,
    ) -> None:
        ...

    def dissociate(
        self,
        participation_id: UUID,
        media_asset_id: UUID,
    ) -> None:
        """Remove an association; succeed if it does not exist."""
        ...


class MediaContentValidator(Protocol):
    def validate(self, content: bytes) -> None:
        ...
