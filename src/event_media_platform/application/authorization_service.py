
from datetime import datetime, timezone
from uuid import UUID, uuid4

from event_media_platform.domain.entities import Authorization
from event_media_platform.application.ports import (
    AuthorizationRepository,
    ParticipationRepository,
)


class AuthorizationService:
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

        authorization = Authorization(
            id=uuid4(),
            participation_id=participation_id,
            purpose=purpose,
            granted=granted,
            recorded_at=datetime.now(timezone.utc),
        )

        self._authorizations.add(authorization)
        return authorization

    def is_granted(
        self,
        participation_id: UUID,
        purpose: str,
    ) -> bool:
        authorizations = self._authorizations.get_by_participation(
            participation_id
        )

        relevant = [
            authorization
            for authorization in authorizations
            if authorization.purpose == purpose
        ]

        if not relevant:
            return False

        latest = max(
            relevant,
            key=lambda authorization: authorization.recorded_at,
        )

        return latest.granted
