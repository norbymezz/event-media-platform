from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4

from event_media_platform.application.ports import (
    FunctionReader,
    ParticipationRepository,
)
from event_media_platform.domain.entities import Participation


@dataclass(frozen=True, slots=True)
class ParticipationConflict:
    """Reports that a current participation already exists."""

    participation: Participation

    def __post_init__(self) -> None:
        if not isinstance(self.participation, Participation):
            raise TypeError("participation must be Participation")

        if not self.participation.is_current:
            raise ValueError(
                "conflict participation must be current"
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
        browser_reference: str,
        table_reference: str,
    ) -> Participation | ParticipationConflict:
        if not self._functions.exists(function_id):
            raise ValueError("Function does not exist")

        self._validate_enabled_table(function_id, table_reference)
        current = self._participations.find_current(
            browser_reference,
            function_id,
            table_reference,
        )
        if current is not None:
            return ParticipationConflict(current)

        participation = Participation(
            id=uuid4(),
            function_id=function_id,
            browser_reference=browser_reference,
            table_reference=table_reference,
            created_at=datetime.now(timezone.utc),
        )

        if self._participations.create_if_absent(participation):
            return participation

        current = self._participations.find_current(
            browser_reference,
            function_id,
            table_reference,
        )
        if current is None:
            raise RuntimeError(
                "Repository reported a creation conflict "
                "but no current participation exists"
            )

        return ParticipationConflict(current)

    def replace(
        self,
        previous_id: UUID,
    ) -> Participation | ParticipationConflict:
        previous = self._participations.get(previous_id)

        if previous is None:
            raise ValueError("Participation does not exist")

        if not previous.is_current:
            current = self._participations.find_current(
                previous.browser_reference,
                previous.function_id,
                previous.table_reference,
            )
            if current is None:
                raise RuntimeError(
                    "Superseded participation has no current successor"
                )
            return ParticipationConflict(current)

        self._validate_enabled_table(
            previous.function_id,
            previous.table_reference,
        )

        replacement = Participation(
            id=uuid4(),
            function_id=previous.function_id,
            browser_reference=previous.browser_reference,
            table_reference=previous.table_reference,
            created_at=datetime.now(timezone.utc),
        )

        if self._participations.replace_current(
            previous_id,
            replacement,
        ):
            return replacement

        current = self._participations.find_current(
            previous.browser_reference,
            previous.function_id,
            previous.table_reference,
        )
        if current is None:
            raise RuntimeError(
                "Repository reported a replacement conflict "
                "but no current participation exists"
            )

        return ParticipationConflict(current)

    def _validate_enabled_table(
        self,
        function_id: UUID,
        table_reference: str,
    ) -> None:
        """Reject participation operations for unconfigured or disabled tables."""
        if table_reference not in self._functions.list_enabled_tables(
            function_id
        ):
            raise ValueError("Table is not enabled for function")
