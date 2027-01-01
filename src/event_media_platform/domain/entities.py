
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from fractions import Fraction
from math import isfinite
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Participation:
    id: UUID
    function_id: UUID
    browser_reference: str
    table_reference: str
    created_at: datetime
    is_current: bool = True
    superseded_by: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id debe ser UUID")

        if not isinstance(self.function_id, UUID):
            raise TypeError("function_id debe ser UUID")

        for name, value in (
            ("browser_reference", self.browser_reference),
            ("table_reference", self.table_reference),
        ):
            if not isinstance(value, str):
                raise TypeError(f"{name} debe ser un texto")

            if not value.strip():
                raise ValueError(f"{name} no puede estar vacío")

        if (
            not isinstance(self.created_at, datetime)
            or self.created_at.tzinfo is None
            or self.created_at.utcoffset() is None
        ):
            raise ValueError("created_at debe incluir zona horaria")

        if not isinstance(self.is_current, bool):
            raise TypeError("is_current debe ser boolean")

        if self.superseded_by is not None:
            if not isinstance(self.superseded_by, UUID):
                raise TypeError("superseded_by debe ser UUID o None")

            if self.superseded_by == self.id:
                raise ValueError(
                    "una participación no puede sustituirse a sí misma"
                )

        if self.is_current and self.superseded_by is not None:
            raise ValueError(
                "una participación vigente no puede tener sucesora"
            )

        if not self.is_current and self.superseded_by is None:
            raise ValueError(
                "una participación sustituida debe identificar su sucesora"
            )


@dataclass(frozen=True, slots=True)
class Authorization:
    id: UUID
    participation_id: UUID
    purpose: str
    granted: bool
    recorded_at: datetime
    decision_sequence: int

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id debe ser UUID")

        if not isinstance(self.participation_id, UUID):
            raise TypeError("participation_id debe ser UUID")

        if not isinstance(self.purpose, str) or not self.purpose.strip():
            raise ValueError("purpose debe ser un texto no vacío")

        if not isinstance(self.granted, bool):
            raise TypeError("granted debe ser boolean")

        if (
            self.recorded_at.tzinfo is None
            or self.recorded_at.utcoffset() is None
        ):
            raise ValueError("recorded_at debe incluir zona horaria")

        if (
            isinstance(self.decision_sequence, bool)
            or not isinstance(self.decision_sequence, int)
        ):
            raise TypeError("decision_sequence debe ser un entero")

        if self.decision_sequence <= 0:
            raise ValueError("decision_sequence debe ser mayor que cero")



@dataclass(frozen=True)
class VideoStreamMetadata:
    """Describe las propiedades técnicas detectadas de una pista de video.

    pixel_format y bit_depth pueden ser None cuando la fuente de inspección
    no proporciona esos datos.

    sample_aspect_ratio representa la relación entre el ancho y el alto
    de los píxeles. Ambos componentes deben estar presentes conjuntamente.
    None indica que la fuente no informó esa relación.

    display_rotation_degrees representa la rotación residual indicada por
    los metadatos de presentación del archivo, no la orientación física
    de los píxeles ya decodificados.
    """

    codec: str
    width: int
    height: int
    frame_rate_numerator: int
    frame_rate_denominator: int
    pixel_format: str | None = None
    bit_depth: int | None = None
    display_rotation_degrees: int = 0
    sample_aspect_ratio_numerator: int | None = None
    sample_aspect_ratio_denominator: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.codec, str) or not self.codec.strip():
            raise ValueError("codec de video debe ser un texto no vacío")

        for name, value in (
            ("width", self.width),
            ("height", self.height),
            ("frame_rate_numerator", self.frame_rate_numerator),
            ("frame_rate_denominator", self.frame_rate_denominator),
        ):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} debe ser un entero")

            if value <= 0:
                raise ValueError(f"{name} debe ser mayor que cero")

        if self.pixel_format is not None:
            if (
                not isinstance(self.pixel_format, str)
                or not self.pixel_format.strip()
            ):
                raise ValueError(
                    "pixel_format debe ser un texto no vacío o None"
                )

        if self.bit_depth is not None:
            if isinstance(self.bit_depth, bool) or not isinstance(
                self.bit_depth, int
            ):
                raise TypeError("bit_depth debe ser un entero o None")

            if self.bit_depth <= 0:
                raise ValueError("bit_depth debe ser mayor que cero")

        if (
            isinstance(self.display_rotation_degrees, bool)
            or not isinstance(self.display_rotation_degrees, int)
        ):
            raise TypeError("display_rotation_degrees debe ser un entero")

        if self.display_rotation_degrees not in {
            0, 90, 180, 270, -90, -180, -270
        }:
            raise ValueError(
                "display_rotation_degrees debe representar "
                "una rotación múltiplo de 90 grados"
            )

        sar_values = (
            self.sample_aspect_ratio_numerator,
            self.sample_aspect_ratio_denominator,
        )

        if (sar_values[0] is None) != (sar_values[1] is None):
            raise ValueError(
                "sample_aspect_ratio_numerator y "
                "sample_aspect_ratio_denominator "
                "deben estar presentes conjuntamente"
            )

        for name, value in (
            ("sample_aspect_ratio_numerator", sar_values[0]),
            ("sample_aspect_ratio_denominator", sar_values[1]),
        ):
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise TypeError(f"{name} debe ser un entero o None")

                if value <= 0:
                    raise ValueError(f"{name} debe ser mayor que cero")


@dataclass(frozen=True, slots=True)
class AudioStreamMetadata:
    codec: str
    sample_rate_hz: int

    def __post_init__(self) -> None:
        if not isinstance(self.codec, str) or not self.codec.strip():
            raise ValueError("codec de audio debe ser un texto no vacío")

        if isinstance(self.sample_rate_hz, bool) or not isinstance(
            self.sample_rate_hz, int
        ):
            raise TypeError("sample_rate_hz debe ser un entero")

        if self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz debe ser mayor que cero")


@dataclass(frozen=True, slots=True)
class MediaTechnicalMetadata:
    container: str
    duration_seconds: float
    video: VideoStreamMetadata
    audio: AudioStreamMetadata | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.container, str) or not self.container.strip():
            raise ValueError("container debe ser un texto no vacío")

        if isinstance(self.duration_seconds, bool) or not isinstance(
            self.duration_seconds, (int, float)
        ):
            raise TypeError("duration_seconds debe ser numérico")

        if (
            not isfinite(self.duration_seconds)
            or self.duration_seconds <= 0
        ):
            raise ValueError(
                "duration_seconds debe ser finito y mayor que cero"
            )

        if not isinstance(self.video, VideoStreamMetadata):
            raise TypeError("video debe ser VideoStreamMetadata")

        if (
            self.audio is not None
            and not isinstance(self.audio, AudioStreamMetadata)
        ):
            raise TypeError("audio debe ser AudioStreamMetadata o None")


@dataclass(frozen=True, slots=True)
class MediaAsset:
    id: UUID
    provenance: str
    created_at: datetime
    derived_from: tuple[UUID, ...] = ()
    technical_metadata: MediaTechnicalMetadata | None = None
    normalization_profile_id: str | None = None
    normalization_profile_version: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id debe ser UUID")

        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise ValueError("provenance debe ser un texto no vacío")

        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("created_at debe incluir zona horaria")

        if not isinstance(self.derived_from, tuple):
            raise TypeError("derived_from debe ser una tupla")

        if any(not isinstance(asset_id, UUID) for asset_id in self.derived_from):
            raise TypeError("cada elemento de derived_from debe ser UUID")

        if len(self.derived_from) != len(set(self.derived_from)):
            raise ValueError("derived_from no puede contener UUID duplicados")

        if self.id in self.derived_from:
            raise ValueError("un activo no puede derivarse de sí mismo")

        if (
            self.technical_metadata is not None
            and not isinstance(
                self.technical_metadata, MediaTechnicalMetadata
            )
        ):
            raise TypeError(
                "technical_metadata debe ser MediaTechnicalMetadata o None"
            )

        if (
            (self.normalization_profile_id is None)
            != (self.normalization_profile_version is None)
        ):
            raise ValueError(
                "normalization_profile_id y normalization_profile_version "
                "deben estar informados conjuntamente"
            )

        if self.normalization_profile_id is not None:
            if (
                not isinstance(self.normalization_profile_id, str)
                or not self.normalization_profile_id.strip()
            ):
                raise ValueError(
                    "normalization_profile_id debe ser un texto no vacío o None"
                )

        if self.normalization_profile_version is not None:
            if (
                not isinstance(self.normalization_profile_version, str)
                or not self.normalization_profile_version.strip()
            ):
                raise ValueError(
                    "normalization_profile_version debe ser "
                    "un texto no vacío o None"
                )

            if self.technical_metadata is None:
                raise ValueError(
                    "un activo normalizado debe tener technical_metadata"
                )

            if not self.derived_from:
                raise ValueError(
                    "un activo normalizado debe derivar de al menos un activo"
                )



@dataclass(frozen=True, slots=True)
class NormalizationProfile:
    """Define una configuración inmutable y versionada de normalización."""

    profile_id: str
    version: str
    container: str
    video_codec: str
    pixel_format: str
    bit_depth: int
    max_width: int
    max_height: int
    max_frame_rate: Fraction
    audio_codec: str | None = None
    audio_sample_rate_hz: int | None = None
    orientation_policy: str = (
        "Aplicar la orientación indicada por los metadatos de origen"
    )
    scaling_policy: str = (
        "Conservar relación de aspecto, sin ampliación artificial"
    )

    def __post_init__(self) -> None:
        for name, value in (
            ("profile_id", self.profile_id),
            ("version", self.version),
            ("container", self.container),
            ("video_codec", self.video_codec),
            ("pixel_format", self.pixel_format),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} debe ser un texto no vacío")

        for name, value in (
            ("bit_depth", self.bit_depth),
            ("max_width", self.max_width),
            ("max_height", self.max_height),
        ):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} debe ser un entero")

            if value <= 0:
                raise ValueError(f"{name} debe ser mayor que cero")

        if not isinstance(self.max_frame_rate, Fraction):
            raise TypeError("max_frame_rate debe ser Fraction")

        if self.max_frame_rate <= 0:
            raise ValueError("max_frame_rate debe ser mayor que cero")

        if self.audio_codec is None:
            if self.audio_sample_rate_hz is not None:
                raise ValueError(
                    "audio_codec y audio_sample_rate_hz "
                    "deben estar presentes conjuntamente"
                )
        else:
            if (
                not isinstance(self.audio_codec, str)
                or not self.audio_codec.strip()
            ):
                raise ValueError(
                    "audio_codec debe ser un texto no vacío o None"
                )

            if self.audio_sample_rate_hz is None:
                raise ValueError(
                    "audio_codec y audio_sample_rate_hz "
                    "deben estar presentes conjuntamente"
                )

        if self.audio_sample_rate_hz is not None:
            if isinstance(self.audio_sample_rate_hz, bool) or not isinstance(
                self.audio_sample_rate_hz, int
            ):
                raise TypeError("audio_sample_rate_hz debe ser un entero")

            if self.audio_sample_rate_hz <= 0:
                raise ValueError(
                    "audio_sample_rate_hz debe ser mayor que cero"
                )

        if self.orientation_policy != (
            "Aplicar la orientación indicada por los metadatos de origen"
        ):
            raise ValueError("orientation_policy no admitida")

        if self.scaling_policy != (
            "Conservar relación de aspecto, sin ampliación artificial"
        ):
            raise ValueError("scaling_policy no admitida")


@dataclass(frozen=True, slots=True)
class NormalizationResult:
    """Contiene el contenido normalizado y los metadatos inspeccionados."""

    content: bytes
    source_metadata: MediaTechnicalMetadata
    output_metadata: MediaTechnicalMetadata

    def __post_init__(self) -> None:
        if not isinstance(self.content, bytes):
            raise TypeError("content debe ser bytes")

        if not self.content:
            raise ValueError("content no puede estar vacío")

        if not isinstance(
            self.source_metadata,
            MediaTechnicalMetadata,
        ):
            raise TypeError(
                "source_metadata debe ser MediaTechnicalMetadata"
            )

        if not isinstance(
            self.output_metadata,
            MediaTechnicalMetadata,
        ):
            raise TypeError(
                "output_metadata debe ser MediaTechnicalMetadata"
            )


class NormalizationExecutionStatus(str, Enum):
    """Resultado técnico de la ejecución de una normalización."""

    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class NormalizationExecutionResult:
    """Describe exclusivamente el resultado de ejecutar la transformación.

    COMPLETED significa que la transformación terminó y produjo un resultado
    inspeccionable. No implica que ese resultado cumpla el perfil solicitado.

    FAILED significa que no se obtuvo un resultado técnico completo que pueda
    someterse a validación.
    """

    status: NormalizationExecutionStatus
    normalization_result: NormalizationResult | None = None
    failure_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, NormalizationExecutionStatus):
            raise TypeError(
                "status debe ser NormalizationExecutionStatus"
            )

        if (
            self.normalization_result is not None
            and not isinstance(
                self.normalization_result,
                NormalizationResult,
            )
        ):
            raise TypeError(
                "normalization_result debe ser NormalizationResult o None"
            )

        if self.failure_reason is not None:
            if not isinstance(self.failure_reason, str):
                raise TypeError(
                    "failure_reason debe ser un texto o None"
                )

            if not self.failure_reason.strip():
                raise ValueError(
                    "failure_reason no puede estar vacío"
                )

        if self.status == NormalizationExecutionStatus.COMPLETED:
            if self.normalization_result is None:
                raise ValueError(
                    "COMPLETED requiere normalization_result"
                )

            if self.failure_reason is not None:
                raise ValueError(
                    "COMPLETED no admite failure_reason"
                )

        elif self.status == NormalizationExecutionStatus.FAILED:
            if self.normalization_result is not None:
                raise ValueError(
                    "FAILED no puede contener normalization_result"
                )

            if self.failure_reason is None:
                raise ValueError(
                    "FAILED requiere failure_reason"
                )


class NormalizationCheckStatus(str, Enum):
    """Estado de una comprobación individual de conformidad."""

    PASS = "PASS"
    FAIL = "FAIL"
    INDETERMINATE = "INDETERMINATE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True, slots=True)
class NormalizationCheck:
    """Resultado de evaluar un criterio concreto del perfil.

    expected y observed conservan la expectativa y la evidencia utilizada.
    reason explica el resultado, especialmente cuando no puede determinarse
    la conformidad.

    NOT_APPLICABLE indica que el criterio no corresponde al caso evaluado.
    No debe utilizarse para ocultar información técnica desconocida.
    """

    criterion_id: str
    status: NormalizationCheckStatus
    expected: str | None = None
    observed: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.criterion_id, str)
            or not self.criterion_id.strip()
        ):
            raise ValueError(
                "criterion_id debe ser un texto no vacío"
            )

        if not isinstance(self.status, NormalizationCheckStatus):
            raise TypeError(
                "status debe ser NormalizationCheckStatus"
            )

        for name, value in (
            ("expected", self.expected),
            ("observed", self.observed),
            ("reason", self.reason),
        ):
            if value is not None:
                if not isinstance(value, str):
                    raise TypeError(
                        f"{name} debe ser un texto o None"
                    )

                if not value.strip():
                    raise ValueError(
                        f"{name} no puede estar vacío"
                    )


class NormalizationValidationStatus(str, Enum):
    """Estado agregado de la validación de un resultado normalizado."""

    COMPLIANT = "COMPLIANT"
    NON_COMPLIANT = "NON_COMPLIANT"
    INDETERMINATE = "INDETERMINATE"


@dataclass(frozen=True, slots=True)
class NormalizationValidationReport:
    """Informe completo de conformidad respecto de un perfil versionado.

    El estado global se calcula a partir de todos los checks:
    - Cualquier FAIL determina NON_COMPLIANT.
    - Sin FAIL, cualquier INDETERMINATE determina INDETERMINATE.
    - Los restantes casos determinan COMPLIANT.

    NOT_APPLICABLE no participa en la agregación. Los checks se conservan
    íntegramente para permitir auditoría y diagnóstico.
    """

    profile_id: str
    profile_version: str
    checks: tuple[NormalizationCheck, ...]

    def __post_init__(self) -> None:
        for name, value in (
            ("profile_id", self.profile_id),
            ("profile_version", self.profile_version),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"{name} debe ser un texto no vacío"
                )

        if not isinstance(self.checks, tuple):
            raise TypeError("checks debe ser una tupla")

        if not self.checks:
            raise ValueError(
                "checks debe contener al menos una comprobación"
            )

        if any(
            not isinstance(check, NormalizationCheck)
            for check in self.checks
        ):
            raise TypeError(
                "todos los elementos de checks deben ser NormalizationCheck"
            )

        criterion_ids = tuple(
            check.criterion_id for check in self.checks
        )

        if len(criterion_ids) != len(set(criterion_ids)):
            raise ValueError(
                "checks no puede repetir criterion_id"
            )

    @property
    def status(self) -> NormalizationValidationStatus:
        """Calcula la conformidad global sin permitir estados contradictorios."""

        statuses = {check.status for check in self.checks}

        if NormalizationCheckStatus.FAIL in statuses:
            return NormalizationValidationStatus.NON_COMPLIANT

        if NormalizationCheckStatus.INDETERMINATE in statuses:
            return NormalizationValidationStatus.INDETERMINATE

        # PASS y NOT_APPLICABLE son compatibles con la conformidad.
        return NormalizationValidationStatus.COMPLIANT


@dataclass(frozen=True, slots=True)
class MediaNormalizationResult:
    """Combina la ejecución técnica y su validación de conformidad.

    Una ejecución fallida no genera informe porque no existe un resultado
    completo que pueda validarse. Una ejecución completada siempre debe
    acompañarse de un informe, incluso si este resulta indeterminado o no
    conforme.
    """

    execution: NormalizationExecutionResult
    validation_report: NormalizationValidationReport | None = None

    def __post_init__(self) -> None:
        if not isinstance(
            self.execution,
            NormalizationExecutionResult,
        ):
            raise TypeError(
                "execution debe ser NormalizationExecutionResult"
            )

        if (
            self.validation_report is not None
            and not isinstance(
                self.validation_report,
                NormalizationValidationReport,
            )
        ):
            raise TypeError(
                "validation_report debe ser "
                "NormalizationValidationReport o None"
            )

        if (
            self.execution.status
            == NormalizationExecutionStatus.COMPLETED
        ):
            if self.validation_report is None:
                raise ValueError(
                    "una ejecución completada requiere validation_report"
                )

        elif self.validation_report is not None:
            raise ValueError(
                "una ejecución fallida no puede tener validation_report"
            )


class MediaNormalizationJobStatus(str, Enum):
    """Estados persistentes del ciclo de vida de una normalización."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    FAILED = "FAILED"
    COMPLETED = "COMPLETED"


@dataclass(frozen=True, slots=True)
class MediaNormalizationJob:
    """Representa una operación de normalización para un perfil versionado.

    La identidad lógica del trabajo está determinada por el activo original
    y la versión del perfil. El identificador del derivado se reserva desde
    la creación y permanece estable durante todos los reintentos.

    El lease identifica una reclamación concreta. Su validación frente a la
    ejecución vigente corresponde al repositorio, no a esta entidad.
    """

    id: UUID
    original_media_asset_id: UUID
    profile_id: str
    profile_version: str
    derived_media_asset_id: UUID
    status: MediaNormalizationJobStatus
    attempt_count: int
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    lease_token: UUID | None = None
    lease_expires_at: datetime | None = None
    failure_reason: str | None = None
    validation_report: NormalizationValidationReport | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("id", self.id),
            ("original_media_asset_id", self.original_media_asset_id),
            ("derived_media_asset_id", self.derived_media_asset_id),
        ):
            if not isinstance(value, UUID):
                raise TypeError(f"{name} debe ser UUID")

        if self.original_media_asset_id == self.derived_media_asset_id:
            raise ValueError(
                "el activo derivado debe ser distinto del original"
            )

        for name, value in (
            ("profile_id", self.profile_id),
            ("profile_version", self.profile_version),
        ):
            if not isinstance(value, str):
                raise TypeError(f"{name} debe ser un texto")

            if not value.strip():
                raise ValueError(f"{name} no puede estar vacío")

        if not isinstance(self.status, MediaNormalizationJobStatus):
            raise TypeError(
                "status debe ser MediaNormalizationJobStatus"
            )

        if (
            isinstance(self.attempt_count, bool)
            or not isinstance(self.attempt_count, int)
        ):
            raise TypeError("attempt_count debe ser un entero")

        if self.attempt_count < 0:
            raise ValueError("attempt_count no puede ser negativo")

        for name, value in (
            ("created_at", self.created_at),
            ("updated_at", self.updated_at),
            ("started_at", self.started_at),
            ("finished_at", self.finished_at),
            ("lease_expires_at", self.lease_expires_at),
        ):
            if value is not None:
                if (
                    not isinstance(value, datetime)
                    or value.tzinfo is None
                    or value.utcoffset() is None
                ):
                    raise ValueError(
                        f"{name} debe ser datetime con zona horaria"
                    )

        if self.updated_at < self.created_at:
            raise ValueError(
                "updated_at no puede ser anterior a created_at"
            )

        if self.started_at is not None:
            if self.started_at < self.created_at:
                raise ValueError(
                    "started_at no puede ser anterior a created_at"
                )

        if self.finished_at is not None:
            if self.started_at is None:
                raise ValueError(
                    "finished_at requiere started_at"
                )

            if self.finished_at < self.started_at:
                raise ValueError(
                    "finished_at no puede ser anterior a started_at"
                )

            if self.updated_at < self.finished_at:
                raise ValueError(
                    "updated_at no puede ser anterior a finished_at"
                )

        if self.lease_token is not None:
            if not isinstance(self.lease_token, UUID):
                raise TypeError("lease_token debe ser UUID o None")

        if self.failure_reason is not None:
            if not isinstance(self.failure_reason, str):
                raise TypeError(
                    "failure_reason debe ser un texto o None"
                )

            if not self.failure_reason.strip():
                raise ValueError(
                    "failure_reason no puede estar vacío"
                )

        if (
            self.validation_report is not None
            and not isinstance(
                self.validation_report,
                NormalizationValidationReport,
            )
        ):
            raise TypeError(
                "validation_report debe ser "
                "NormalizationValidationReport o None"
            )

        if self.status == MediaNormalizationJobStatus.PENDING:
            if self.attempt_count != 0:
                raise ValueError(
                    "PENDING requiere attempt_count igual a cero"
                )

            if any(
                value is not None
                for value in (
                    self.started_at,
                    self.finished_at,
                    self.lease_token,
                    self.lease_expires_at,
                    self.failure_reason,
                    self.validation_report,
                )
            ):
                raise ValueError(
                    "PENDING no admite datos de ejecución"
                )

        elif self.status == MediaNormalizationJobStatus.PROCESSING:
            if self.attempt_count < 1:
                raise ValueError(
                    "PROCESSING requiere al menos un intento"
                )

            if self.started_at is None:
                raise ValueError(
                    "PROCESSING requiere started_at"
                )

            if self.finished_at is not None:
                raise ValueError(
                    "PROCESSING no admite finished_at"
                )

            if self.lease_token is None or self.lease_expires_at is None:
                raise ValueError(
                    "PROCESSING requiere lease_token y lease_expires_at"
                )

            if self.updated_at < self.started_at:
                raise ValueError(
                    "updated_at no puede ser anterior a started_at"
                )

            if self.lease_expires_at <= self.updated_at:
                raise ValueError(
                    "lease_expires_at debe ser posterior a updated_at"
                )

            if (
                self.failure_reason is not None
                or self.validation_report is not None
            ):
                raise ValueError(
                    "PROCESSING no admite failure_reason ni informe"
                )

        elif self.status == MediaNormalizationJobStatus.FAILED:
            if self.attempt_count < 1:
                raise ValueError(
                    "FAILED requiere al menos un intento"
                )

            if self.started_at is None or self.finished_at is None:
                raise ValueError(
                    "FAILED requiere started_at y finished_at"
                )

            if self.lease_token is not None or self.lease_expires_at is not None:
                raise ValueError(
                    "FAILED no puede conservar un lease"
                )

            if self.failure_reason is None:
                raise ValueError(
                    "FAILED requiere failure_reason"
                )

            if self.validation_report is not None:
                raise ValueError(
                    "FAILED no puede tener validation_report"
                )

        elif self.status == MediaNormalizationJobStatus.COMPLETED:
            if self.attempt_count < 1:
                raise ValueError(
                    "COMPLETED requiere al menos un intento"
                )

            if self.started_at is None or self.finished_at is None:
                raise ValueError(
                    "COMPLETED requiere started_at y finished_at"
                )

            if self.lease_token is not None or self.lease_expires_at is not None:
                raise ValueError(
                    "COMPLETED no puede conservar un lease"
                )

            if self.failure_reason is not None:
                raise ValueError(
                    "COMPLETED no admite failure_reason"
                )

            if self.validation_report is None:
                raise ValueError(
                    "COMPLETED requiere validation_report"
                )


class MediaNormalizationAttemptStatus(str, Enum):
    """Persistent states of an individual normalization execution."""

    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    LEASE_EXPIRED = "LEASE_EXPIRED"


@dataclass(frozen=True, slots=True)
class MediaNormalizationAttempt:
    """Immutable record of one claimed normalization execution."""

    id: UUID
    job_id: UUID
    attempt_number: int
    lease_token: UUID
    started_at: datetime
    lease_expires_at: datetime
    status: MediaNormalizationAttemptStatus
    finished_at: datetime | None = None
    failure_reason: str | None = None
    storage_key: str | None = None
    size_bytes: int | None = None
    sha256: str | None = None
    validation_report: NormalizationValidationReport | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("id", self.id),
            ("job_id", self.job_id),
            ("lease_token", self.lease_token),
        ):
            if not isinstance(value, UUID):
                raise TypeError(f"{name} must be UUID")

        if (
            isinstance(self.attempt_number, bool)
            or not isinstance(self.attempt_number, int)
        ):
            raise TypeError("attempt_number must be an integer")

        if self.attempt_number < 1:
            raise ValueError("attempt_number must be positive")

        if not isinstance(self.status, MediaNormalizationAttemptStatus):
            raise TypeError(
                "status must be MediaNormalizationAttemptStatus"
            )

        for name, value in (
            ("started_at", self.started_at),
            ("lease_expires_at", self.lease_expires_at),
            ("finished_at", self.finished_at),
        ):
            if value is not None and (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise ValueError(
                    f"{name} must be a timezone-aware datetime"
                )

        if self.lease_expires_at <= self.started_at:
            raise ValueError(
                "lease_expires_at must be later than started_at"
            )

        if (
            self.finished_at is not None
            and self.finished_at < self.started_at
        ):
            raise ValueError(
                "finished_at cannot precede started_at"
            )

        if self.failure_reason is not None:
            if not isinstance(self.failure_reason, str):
                raise TypeError("failure_reason must be a string or None")
            if not self.failure_reason.strip():
                raise ValueError("failure_reason cannot be empty")

        metadata = (
            self.storage_key,
            self.size_bytes,
            self.sha256,
        )
        metadata_present = tuple(value is not None for value in metadata)

        if any(metadata_present) and not all(metadata_present):
            raise ValueError(
                "storage_key, size_bytes and sha256 must be provided together"
            )

        if self.storage_key is not None:
            if not isinstance(self.storage_key, str):
                raise TypeError("storage_key must be a string")
            if not self.storage_key.strip():
                raise ValueError("storage_key cannot be empty")

        if self.size_bytes is not None:
            if (
                isinstance(self.size_bytes, bool)
                or not isinstance(self.size_bytes, int)
            ):
                raise TypeError("size_bytes must be an integer")
            if self.size_bytes < 0:
                raise ValueError("size_bytes cannot be negative")

        if self.sha256 is not None:
            if not isinstance(self.sha256, str):
                raise TypeError("sha256 must be a string")
            if (
                len(self.sha256) != 64
                or any(
                    character not in "0123456789abcdefABCDEF"
                    for character in self.sha256
                )
            ):
                raise ValueError("sha256 must contain 64 hexadecimal characters")

        if (
            self.validation_report is not None
            and not isinstance(
                self.validation_report,
                NormalizationValidationReport,
            )
        ):
            raise TypeError(
                "validation_report must be NormalizationValidationReport or None"
            )

        if self.status == MediaNormalizationAttemptStatus.PROCESSING:
            if self.finished_at is not None:
                raise ValueError("PROCESSING cannot have finished_at")
            if self.failure_reason is not None:
                raise ValueError("PROCESSING cannot have failure_reason")
            if self.validation_report is not None:
                raise ValueError("PROCESSING cannot have validation_report")

        elif self.status == MediaNormalizationAttemptStatus.COMPLETED:
            if self.finished_at is None:
                raise ValueError("COMPLETED requires finished_at")
            if self.failure_reason is not None:
                raise ValueError("COMPLETED cannot have failure_reason")
            if self.validation_report is None:
                raise ValueError("COMPLETED requires validation_report")
            if not all(metadata_present):
                raise ValueError("COMPLETED requires storage metadata")

        elif self.status == MediaNormalizationAttemptStatus.FAILED:
            if self.finished_at is None:
                raise ValueError("FAILED requires finished_at")
            if self.failure_reason is None:
                raise ValueError("FAILED requires failure_reason")
            if self.validation_report is not None:
                raise ValueError("FAILED cannot have validation_report")

        elif self.status == MediaNormalizationAttemptStatus.LEASE_EXPIRED:
            if self.finished_at is None:
                raise ValueError("LEASE_EXPIRED requires finished_at")
            if self.validation_report is not None:
                raise ValueError(
                    "LEASE_EXPIRED cannot have validation_report"
                )


@dataclass(frozen=True, slots=True)
class NormalizationJobClaim:
    """A job and the attempt created by one successful claim."""

    job: MediaNormalizationJob
    attempt: MediaNormalizationAttempt

    def __post_init__(self) -> None:
        if not isinstance(self.job, MediaNormalizationJob):
            raise TypeError("job must be MediaNormalizationJob")

        if not isinstance(self.attempt, MediaNormalizationAttempt):
            raise TypeError(
                "attempt must be MediaNormalizationAttempt"
            )

        if self.job.status != MediaNormalizationJobStatus.PROCESSING:
            raise ValueError("job must be PROCESSING")

        if self.attempt.status != MediaNormalizationAttemptStatus.PROCESSING:
            raise ValueError("attempt must be PROCESSING")

        if self.job.id != self.attempt.job_id:
            raise ValueError("job and attempt identifiers do not match")

        if self.job.attempt_count != self.attempt.attempt_number:
            raise ValueError("job and attempt numbers do not match")

        if self.job.lease_token != self.attempt.lease_token:
            raise ValueError("job and attempt lease tokens do not match")

        if self.job.started_at != self.attempt.started_at:
            raise ValueError("job and attempt start times do not match")

        if self.job.lease_expires_at != self.attempt.lease_expires_at:
            raise ValueError("job and attempt lease expirations do not match")


class DeliveryChannel(str, Enum):
    """Supported channels for individual media delivery."""

    EMAIL = "EMAIL"
    INSTAGRAM = "INSTAGRAM"
    X = "X"
    WHATSAPP = "WHATSAPP"


@dataclass(frozen=True, slots=True)
class DeliveryDestination:
    """Identifies a destination associated with a participation.

    Multiple destinations may belong to the same participation. Channel-
    specific validation and delivery capabilities belong to application
    services, not to this domain entity.
    """

    id: UUID
    participation_id: UUID
    channel: DeliveryChannel
    value: str
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id debe ser UUID")

        if not isinstance(self.participation_id, UUID):
            raise TypeError("participation_id debe ser UUID")

        if not isinstance(self.channel, DeliveryChannel):
            raise TypeError("channel debe ser DeliveryChannel")

        if not isinstance(self.value, str):
            raise TypeError("value debe ser un texto")

        if not self.value.strip():
            raise ValueError("value no puede estar vacio")

        for name, value in (
            ("created_at", self.created_at),
            ("updated_at", self.updated_at),
        ):
            if (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise ValueError(f"{name} debe incluir zona horaria")

        if self.updated_at < self.created_at:
            raise ValueError(
                "updated_at no puede ser anterior a created_at"
            )
