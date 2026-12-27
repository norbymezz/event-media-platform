from datetime import datetime, timezone
from uuid import UUID

from event_media_platform.application.ports import (
    AuthorizationRepository,
    ParticipationRepository,
)
from event_media_platform.domain.entities import Authorization


class AuthorizationService:
    """Gestiona las decisiones de autorización de las participaciones."""

    def __init__(
        self,
        participations: ParticipationRepository,
        authorizations: AuthorizationRepository,
    ) -> None:
        self._participations = participations
        self._authorizations = authorizations

    def record(
        self,
        participation_id: UUID,
        purpose: str,
        granted: bool,
    ) -> Authorization:
        participation = self._participations.get(participation_id)

        if participation is None:
            raise ValueError("Participation does not exist")

        if not participation.is_current:
            raise PermissionError("Participation is not current")

        return self._authorizations.record(
            participation_id=participation_id,
            purpose=purpose,
            granted=granted,
            recorded_at=datetime.now(timezone.utc),
        )

    def get_decision(
        self,
        participation_id: UUID,
        purpose: str,
    ) -> bool | None:
        """Devuelve la última decisión de una finalidad.

        Retorna None si la participación no existe, no está vigente
        o todavía no tiene una decisión para la finalidad indicada.
        """
        participation = self._participations.get(participation_id)

        if participation is None or not participation.is_current:
            return None

        authorizations = self._authorizations.get_by_participation(
            participation_id
        )

        relevant = [
            authorization
            for authorization in authorizations
            if authorization.purpose == purpose
        ]

        if not relevant:
            return None

        latest = max(
            relevant,
            key=lambda authorization: authorization.decision_sequence,
        )

        return latest.granted

    def is_granted(
        self,
        participation_id: UUID,
        purpose: str,
    ) -> bool:
        """Indica si la última decisión permite la operación."""
        return self.get_decision(participation_id, purpose) is True
