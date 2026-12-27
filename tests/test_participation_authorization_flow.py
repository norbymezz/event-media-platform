import unittest
from datetime import datetime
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


class FakeParticipationRepository:
    def __init__(self):
        self.items = {}

    def add(self, participation):
        self.items[participation.id] = participation

    def get(self, participation_id):
        return self.items.get(participation_id)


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


if __name__ == "__main__":
    unittest.main()
