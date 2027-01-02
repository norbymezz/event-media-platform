from typing import BinaryIO, Protocol, runtime_checkable
from uuid import UUID
from datetime import datetime

from event_media_platform.domain.entities import (
    Authorization,
    DeliveryDestination,
    MediaAsset,
    MediaNormalizationAttempt,
    MediaNormalizationJob,
    NormalizationJobClaim,
    NormalizationValidationReport,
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


class DeliveryDestinationRepository(Protocol):
    """Persistence contract for participation delivery destinations.

    A participation may have multiple destinations. Implementations
    must preserve that cardinality and scope updates to the destination.
    """

    def add(self, destination: DeliveryDestination) -> None:
        ...

    def get(self, destination_id: UUID) -> DeliveryDestination | None:
        ...

    def get_by_participation(
        self,
        participation_id: UUID,
    ) -> list[DeliveryDestination]:
        ...

    def update(self, destination: DeliveryDestination) -> bool:
        """Update an existing destination; return whether it existed."""
        ...


class NormalizationProfileRepository(Protocol):
    """Persistence contract for immutable, versioned normalization profiles."""

    def create_if_absent(
        self,
        profile: NormalizationProfile,
    ) -> NormalizationProfile:
        """Persist a profile version or return its identical existing version.

        Raise ValueError if the identity already exists with different
        configuration. Never overwrite an existing profile version.
        """
        ...

    def get(
        self,
        profile_id: str,
        version: str,
    ) -> NormalizationProfile | None:
        """Return the exact profile version, or None when it is absent."""
        ...


class MediaNormalizer(Protocol):
    """Puerto técnico para transformar e inspeccionar contenido audiovisual.

    La implementación puede utilizar FFmpeg, FFprobe u otra tecnología.
    Debe devolver el resultado de la ejecución, pero no decidir si cumple
    el perfil: esa responsabilidad corresponde al servicio de aplicación.
    """

    def normalize(
        self,
        source: BinaryIO,
        destination: BinaryIO,
        profile: NormalizationProfile,
    ) -> NormalizationExecutionResult:
        """Ejecuta la transformación y devuelve su resultado técnico."""
        ...


class MediaIngestionRepository(Protocol):
    """Atomic persistence contract for spectator media ingestion.

    Implementations must coordinate reservations, participation state,
    authorization decisions, media asset persistence and association.
    """

    def reserve(
        self,
        participation_id: UUID,
        reservation_token: UUID,
        created_at: datetime,
        expires_at: datetime,
    ) -> None:
        """Reserve ingestion for a current, authorized participation.

        Raise MediaIngestionConflict if the participation is not current,
        delivery authorization is not granted, an original already exists,
        or another unexpired reservation occupies the participation.
        """
        ...

    def complete(
        self,
        participation_id: UUID,
        reservation_token: UUID,
        media_asset: MediaAsset,
        normalization_job: MediaNormalizationJob,
        storage_key: str,
        completed_at: datetime,
    ) -> None:
        """Atomically persist the original asset and its participation link.

        Revalidate all ingestion invariants within the transaction:
        - The reservation exists, matches the token and has not expired.
        - The participation is still current.
        - The latest individual delivery authorization is granted.
        - No other SPECTATOR_UPLOAD original is associated with the participation.
        - Persist the normalization job as PENDING, linked to the original
          asset and the exact immutable profile version.

        Raise MediaIngestionConflict if any precondition is no longer valid.
        """
        ...

    def release(
        self,
        participation_id: UUID,
        reservation_token: UUID,
    ) -> None:
        """Release a reservation only when its token matches."""
        ...


class MediaAssetRepository(Protocol):
    def add(self, media_asset: MediaAsset) -> None:
        ...

    def get(self, media_asset_id: UUID) -> MediaAsset | None:
        ...

    def get_storage_key(self, media_asset_id: UUID) -> str | None:
        """Return the physical storage key for an asset, if available."""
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

    def open_read(self, media_asset_id: UUID) -> BinaryIO | None:
        """Abre el original para lectura binaria; el llamador lo cierra."""
        ...

    def delete(self, media_asset_id: UUID) -> None:
        """Delete stored content; succeed if it does not exist."""
        ...


class AttemptStorageReceipt(Protocol):
    """Identifica el contenido almacenado por un intento."""

    storage_key: str
    size_bytes: int
    sha256: str


class MediaNormalizationStorage(MediaStorage, Protocol):
    """Extiende el almacenamiento para ejecutar normalizaciones aisladas."""

    def store_attempt(
        self,
        job_id: UUID,
        lease_token: UUID,
        source: BinaryIO,
    ) -> AttemptStorageReceipt:
        """Almacena la salida bajo una identidad exclusiva del intento."""
        ...

    def delete_by_key(self, storage_key: str) -> None:
        """Elimina el contenido de un intento sin afectar otros archivos."""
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


@runtime_checkable
class MediaNormalizationAttemptRepository(Protocol):
    """Read-only access to normalization attempt history."""

    def get(
        self,
        attempt_id: UUID,
    ) -> MediaNormalizationAttempt | None:
        """Return an attempt by identifier."""
        ...

    def get_by_job(
        self,
        job_id: UUID,
    ) -> tuple[MediaNormalizationAttempt, ...]:
        """Return a job's attempts ordered by attempt number."""
        ...


@runtime_checkable
class MediaNormalizationJobRepository(Protocol):
    """Persistence contract for versioned media normalization jobs.

    A job is uniquely identified by its original asset and profile version.
    Implementations must make identity creation and lease transitions atomic.
    """

    def create_if_absent(
        self,
        job: MediaNormalizationJob,
    ) -> MediaNormalizationJob:
        """Create a new PENDING job or return the existing logical job.

        The supplied job must be new (PENDING, with zero attempts). When an
        identity already exists, its persisted job and reserved derived asset
        identifier are returned unchanged.
        """
        ...

    def get(self, job_id: UUID) -> MediaNormalizationJob | None:
        """Return a job by identifier, or None when it does not exist."""
        ...

    def get_by_identity(
        self,
        original_media_asset_id: UUID,
        profile_id: str,
        profile_version: str,
    ) -> MediaNormalizationJob | None:
        """Return the job for an original asset and exact profile version."""
        ...

    def claim(
        self,
        job_id: UUID,
        lease_token: UUID,
        claimed_at: datetime,
        lease_expires_at: datetime,
    ) -> NormalizationJobClaim | None:
        """Claim an eligible job and return its updated state.

        PENDING and FAILED jobs are eligible. PROCESSING jobs are eligible only
        when their current lease has expired at claimed_at. A successful claim
        increments attempt_count, creates its attempt record, and returns
        both records as one claim. Otherwise, return None without changing
        either record.
        """
        ...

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
        """Complete a job only when the supplied lease is still current.

        The derived asset must use the identifier reserved by the job, derive
        from its original asset, and carry the same profile ID and version.
        The report must describe that exact profile version.

        Implementations must persist the derived asset, its storage key, its
        derivation, the completed job and its attempt metadata atomically.
        Return False for an obsolete lease or a job that is no longer
        PROCESSING. Invalid result data must raise an error.
        """
        ...

    def fail(
        self,
        job_id: UUID,
        lease_token: UUID,
        failure_reason: str,
        finished_at: datetime,
    ) -> bool:
        """Fail a job only when the supplied lease is still current.

        Release the lease and record the failure on both the job and its
        current attempt atomically. Return False for an obsolete lease or a job
        that is no longer PROCESSING.
        """
        ...
