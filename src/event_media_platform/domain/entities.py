from dataclasses import dataclass
from datetime import datetime, timezone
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
class MediaAsset:
    id: UUID
    provenance: str
    created_at: datetime
    derived_from: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id debe ser UUID")

        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise ValueError("provenance debe ser un texto no vacío")

        if (
            self.created_at.tzinfo is None
            or self.created_at.utcoffset() is None
        ):
            raise ValueError("created_at debe incluir zona horaria")

        if not isinstance(self.derived_from, tuple):
            raise TypeError("derived_from debe ser una tupla")

        if any(not isinstance(asset_id, UUID) for asset_id in self.derived_from):
            raise TypeError("cada elemento de derived_from debe ser UUID")

        if len(self.derived_from) != len(set(self.derived_from)):
            raise ValueError("derived_from no puede contener UUID duplicados")

        if self.id in self.derived_from:
            raise ValueError("un activo no puede derivarse de sí mismo")
