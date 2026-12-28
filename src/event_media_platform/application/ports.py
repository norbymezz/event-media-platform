from typing import BinaryIO, Protocol
from uuid import UUID
from datetime import datetime

from event_media_platform.domain.entities import (
    Authorization,
    MediaAsset,
    NormalizationExecutionResult,
    NormalizationProfile,
    Participation,
)


class FunctionReader(Protocol):
    """Read-only access to provisioned functions and their enabled tables."""

    def exists(self, function_id: UUID) -> bool:
        """Return whether the function exists."""
        ...

    def list_enabled_tables(self, function_id: UUID) -> list[str]:
        """Return the enabled table references for a function."""
        ...


class ParticipationRepository(Protocol):
    """Persistence contract for participation lifecycle management.

    The repository must enforce origin exclusivity atomically.
    An origin is the combination of browser_reference, function_id
    and table_reference.
    """

    def get(self, participation_id: UUID) -> Participation | None:
        ...

    def find_current(
        self,
        browser_reference: str,
        function_id: UUID,
        table_reference: str,
    ) -> Participation | None:
        """Return the current participation for an origin, if any."""
        ...

    def create_if_absent(self, participation: Participation) -> bool:
        """Atomically create a participation only if its origin is unoccupied.

        Return True when created.
        Return False when a current participation already exists.
        The created participation must be current and have no successor.
        """
        ...

    def replace_current(
        self,
        previous_id: UUID,
        replacement: Participation,
    ) -> bool:
        """Atomically replace a current participation with its successor.

        Preconditions:
        - The previous participation exists and is current.
        - The replacement is current and has no successor.
        - Both participations have the same origin.
        - No other current participation occupies that origin.

        On success, in one atomic operation:
        - Mark the previous participation as not current.
        - Set previous.superseded_by to replacement.id.
        - Persist the replacement as current.

        Return False without modifying anything if a precondition fails.
        """
        ...


class AuthorizationRepository(Protocol):
    """Persiste decisiones de autorización con orden inequívoco.

    La secuencia debe asignarse atómicamente y ser estrictamente creciente
    para cada combinación de participation_id y purpose.
    """

    def record(
        self,
        participation_id: UUID,
        purpose: str,
        granted: bool,
        recorded_at: datetime,
    ) -> Authorization:
        """Registra una decisión y devuelve su secuencia persistida.

        La asignación de decision_sequence y la persistencia deben formar
        una única operación atómica.
        """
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


class StorageReceipt(Protocol):
    """Resultado verificable de almacenar un medio original."""

    size_bytes: int
    sha256: str


class MediaStorage(Protocol):
    """Puerto para conservar originales mediante bytes o flujos binarios."""

    def store(self, media_asset_id: UUID, content: bytes) -> None:
        """Almacena contenido recibido íntegramente en memoria."""
        ...

    def store_stream(
        self,
        media_asset_id: UUID,
        source: BinaryIO,
    ) -> StorageReceipt:
        """Almacena un flujo y devuelve tamaño y huella SHA-256."""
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

    def list_media_asset_ids(
        self,
        participation_id: UUID,
    ) -> list[UUID]:
        """Return the media assets associated with a participation."""
        ...


class MediaContentValidator(Protocol):
    """Puerto para validar contenido audiovisual sin exigir carga en memoria."""

    def validate(self, content: bytes) -> None:
        """Valida contenido ya disponible en memoria."""
        ...

    def validate_stream(self, source: BinaryIO) -> None:
        """Valida un flujo binario consumiéndolo por bloques."""
        ...
