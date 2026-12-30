from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID, uuid4

from event_media_platform.application.ports import (
    DeliveryDestinationRepository,
    ParticipationRepository,
)
from event_media_platform.domain.entities import (
    DeliveryChannel,
    DeliveryDestination,
)


class DeliveryDestinationService:
    """Gestiona los destinos de entrega asociados a participaciones vigentes."""

    def __init__(
        self,
        participations: ParticipationRepository,
        destinations: DeliveryDestinationRepository,
    ) -> None:
        self._participations = participations
        self._destinations = destinations

    def create(
        self,
        participation_id: UUID,
        channel: DeliveryChannel,
        value: str,
    ) -> DeliveryDestination:
        """Registra un destino para una participaci?n vigente."""
        self._require_current_participation(participation_id)

        destination = DeliveryDestination(
            id=uuid4(),
            participation_id=participation_id,
            channel=channel,
            value=value,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        self._destinations.add(destination)
        return destination

    def get_by_participation(
        self,
        participation_id: UUID,
    ) -> list[DeliveryDestination]:
        """Devuelve los destinos de una participaci?n vigente."""
        self._require_current_participation(participation_id)

        return self._destinations.get_by_participation(
            participation_id
        )

    def update(
        self,
        participation_id: UUID,
        destination_id: UUID,
        channel: DeliveryChannel,
        value: str,
    ) -> DeliveryDestination | None:
        """Actualiza canal y valor sin alterar identidad ni pertenencia."""
        self._require_current_participation(participation_id)

        destination = self._destinations.get(destination_id)

        if destination is None:
            return None

        if destination.participation_id != participation_id:
            return None

        updated = replace(
            destination,
            channel=channel,
            value=value,
            updated_at=datetime.now(timezone.utc),
        )

        if not self._destinations.update(updated):
            return None

        return updated

    def _require_current_participation(
        self,
        participation_id: UUID,
    ) -> None:
        """Reject operations for missing or superseded participations."""
        participation = self._participations.get(participation_id)

        if participation is None:
            raise ValueError("Participation does not exist")

        if not participation.is_current:
            raise PermissionError("Participation is not current")
