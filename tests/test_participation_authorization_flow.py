import unittest
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.application.participation_service import (
    ParticipationService,
)
from event_media_platform.application.authorization_service import (
    AuthorizationService,
)
from event_media_platform.domain.entities import Authorization


class FakeFunctionReader:
    def __init__(self, existing_ids):
        self.existing_ids = set(existing_ids)

    def exists(self, function_id):
        return function_id in self.existing_ids

    def list_enabled_tables(self, function_id):
        """Return the test table configured for existing functions."""
        return ["Mesa 12"] if function_id in self.existing_ids else []


class FakeParticipationRepository:
    def __init__(self):
        self.items = {}

    def get(self, participation_id):
        return self.items.get(participation_id)

    def find_current(
        self,
        browser_reference,
        function_id,
        table_reference,
    ):
        for participation in self.items.values():
            if (
                participation.is_current
                and participation.browser_reference == browser_reference
                and participation.function_id == function_id
                and participation.table_reference == table_reference
            ):
                return participation
        return None

    def create_if_absent(self, participation):
        if (
            not participation.is_current
            or participation.superseded_by is not None
            or participation.id in self.items
        ):
            return False

        if self.find_current(
            participation.browser_reference,
            participation.function_id,
            participation.table_reference,
        ) is not None:
            return False

        self.items[participation.id] = participation
        return True

    def replace_current(self, previous_id, replacement):
        previous = self.items.get(previous_id)

        if previous is None or not previous.is_current:
            return False

        if (
            not replacement.is_current
            or replacement.superseded_by is not None
            or replacement.id in self.items
            or replacement.id == previous_id
        ):
            return False

        if (
            previous.browser_reference != replacement.browser_reference
            or previous.function_id != replacement.function_id
            or previous.table_reference != replacement.table_reference
        ):
            return False

        current_participations = [
            item
            for item in self.items.values()
            if (
                item.is_current
                and item.browser_reference == replacement.browser_reference
                and item.function_id == replacement.function_id
                and item.table_reference == replacement.table_reference
            )
        ]

        if (
            len(current_participations) != 1
            or current_participations[0].id != previous_id
        ):
            return False

        self.items[previous_id] = replace(
            previous,
            is_current=False,
            superseded_by=replacement.id,
        )
        self.items[replacement.id] = replacement
        return True


class FakeAuthorizationRepository:
    def __init__(self):
        self.items = {}
        self.sequences = {}

    def record(
        self,
        participation_id,
        purpose,
        granted,
        recorded_at,
    ):
        key = (participation_id, purpose)
        sequence = self.sequences.get(key, 0) + 1
        self.sequences[key] = sequence

        authorization = Authorization(
            id=uuid4(),
            participation_id=participation_id,
            purpose=purpose,
            granted=granted,
            recorded_at=recorded_at,
            decision_sequence=sequence,
        )

        self.items[authorization.id] = authorization
        return authorization

    def get_by_participation(self, participation_id):
        return [
            authorization
            for authorization in self.items.values()
            if authorization.participation_id == participation_id
        ]


class ParticipationAuthorizationFlowTests(unittest.TestCase):

    def test_creates_participation_and_records_authorizations(self):
        function_id = uuid4()

        functions = FakeFunctionReader({function_id})
        participations = FakeParticipationRepository()
        authorizations = FakeAuthorizationRepository()

        participation_service = ParticipationService(
            functions,
            participations,
        )

        authorization_service = AuthorizationService(
            participations,
            authorizations,
        )

        participation = participation_service.create(
            function_id,
            browser_reference="browser-test",
            table_reference="Mesa 12",
        )

        individual_delivery = authorization_service.record(
            participation.id,
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
        )

        public_publication = authorization_service.record(
            participation.id,
            purpose="PUBLICATION",
            granted=False,
        )

        self.assertEqual(
            participations.get(participation.id),
            participation,
        )
        self.assertEqual(
            individual_delivery.participation_id,
            participation.id,
        )
        self.assertEqual(
            public_publication.participation_id,
            participation.id,
        )
        self.assertTrue(individual_delivery.granted)
        self.assertFalse(public_publication.granted)
        self.assertEqual(individual_delivery.decision_sequence, 1)
        self.assertEqual(public_publication.decision_sequence, 1)
        self.assertEqual(len(authorizations.items), 2)

    def test_replacement_preserves_history_and_blocks_new_authorizations(self):
        function_id = uuid4()

        functions = FakeFunctionReader({function_id})
        participations = FakeParticipationRepository()
        authorizations = FakeAuthorizationRepository()

        participation_service = ParticipationService(
            functions,
            participations,
        )
        authorization_service = AuthorizationService(
            participations,
            authorizations,
        )

        previous = participation_service.create(
            function_id,
            browser_reference="browser-test",
            table_reference="Mesa 12",
        )
        authorization_service.record(
            previous.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )

        replacement = participation_service.replace(previous.id)

        stored_previous = participations.get(previous.id)
        self.assertFalse(stored_previous.is_current)
        self.assertEqual(stored_previous.superseded_by, replacement.id)
        self.assertTrue(participations.get(replacement.id).is_current)

        self.assertFalse(
            authorization_service.is_granted(
                previous.id,
                "INDIVIDUAL_DELIVERY",
            )
        )

        with self.assertRaisesRegex(
            PermissionError,
            "Participation is not current",
        ):
            authorization_service.record(
                previous.id,
                "PUBLICATION",
                True,
            )

        self.assertEqual(len(authorizations.items), 1)


if __name__ == "__main__":
    unittest.main()
