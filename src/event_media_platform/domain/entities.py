
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Participation:
    id: UUID
    function_id: UUID
    created_at: datetime
    table_reference: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id debe ser UUID")

        if not isinstance(self.function_id, UUID):
            raise TypeError("function_id debe ser UUID")

        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("created_at debe incluir zona horaria")

        if (
            self.table_reference is not None
            and not self.table_reference.strip()
        ):
            raise ValueError("table_reference no puede estar vacío")


@dataclass(frozen=True, slots=True)
class Authorization:
    id: UUID
    participation_id: UUID
    purpose: str
    granted: bool
    recorded_at: datetime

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


@dataclass(frozen=True, slots=True)
class VideoStreamMetadata:
    codec: str
    width: int
    height: int
    frame_rate_numerator: int
    frame_rate_denominator: int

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
