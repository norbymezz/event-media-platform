from uuid import UUID, uuid4
from datetime import datetime, timezone

from event_media_platform.domain.entities import Participation
from event_media_platform.application.ports import (
    FunctionReader,
    ParticipationRepository,
)


class ParticipationService:
    def __init__(
        self,
        functions: FunctionReader,
        participations: ParticipationRepository,
    ) -> None:
        self._functions = functions
        self._participations = participations

    def create(
        self,
        function_id: UUID,
        table_reference: str | None = None,
    ) -> Participation:
        if not self._functions.exists(function_id):
            raise ValueError("Function does not exist")

        participation = Participation(
            id=uuid4(),
            function_id=function_id,
            created_at=datetime.now(timezone.utc),
            table_reference=table_reference,
        )

        self._participations.add(participation)
        return participation
