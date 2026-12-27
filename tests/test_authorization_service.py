import unittest
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.application.authorization_service import (
    AuthorizationService,
)
from event_media_platform.domain.entities import (
    Authorization,
    Participation,
)


class FakeParticipationRepository:
    def __init__(self, items=None):
        self.items = items or {}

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
        return list(reversed([
            authorization
            for authorization in self.items.values()
            if authorization.participation_id == participation_id
        ]))


class AuthorizationServiceTests(unittest.TestCase):
    def create_participation(self):
        return Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-test",
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
        )

    def create_service(self, participation):
        participations = FakeParticipationRepository(
            {participation.id: participation}
        )
        authorizations = FakeAuthorizationRepository()
        service = AuthorizationService(participations, authorizations)

        return service, authorizations

    def test_records_and_persists_granted_authorization(self):
        participation = self.create_participation()
        service, authorizations = self.create_service(participation)

        authorization = service.record(
            participation.id,
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
        )

        self.assertEqual(authorization.participation_id, participation.id)
        self.assertTrue(authorization.granted)
        self.assertEqual(authorization.decision_sequence, 1)
        self.assertEqual(
            authorizations.items[authorization.id],
            authorization,
        )

    def test_records_denied_authorization(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        authorization = service.record(
            participation.id,
            purpose="PUBLICATION",
            granted=False,
        )

        self.assertFalse(authorization.granted)
        self.assertEqual(authorization.decision_sequence, 1)

    def test_rejects_nonexistent_participation(self):
        service = AuthorizationService(
            FakeParticipationRepository(),
            FakeAuthorizationRepository(),
        )

        with self.assertRaisesRegex(
            ValueError,
            "Participation does not exist",
        ):
            service.record(
                uuid4(),
                purpose="INDIVIDUAL_DELIVERY",
                granted=True,
            )

    def test_get_decision_returns_none_without_authorizations(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        self.assertIsNone(
            service.get_decision(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
        )

    def test_is_not_granted_without_authorizations(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        self.assertFalse(
            service.is_granted(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
        )

    def test_get_decision_returns_true_for_positive_authorization(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )

        self.assertIs(
            service.get_decision(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            ),
            True,
        )

    def test_get_decision_returns_false_for_denied_authorization(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            False,
        )

        self.assertIs(
            service.get_decision(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            ),
            False,
        )

    def test_is_granted_with_positive_authorization(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )

        self.assertTrue(
            service.is_granted(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
        )

    def test_latest_denial_overrides_previous_grant(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        first = service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )
        second = service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            False,
        )

        self.assertEqual(first.recorded_at.tzinfo, timezone.utc)
        self.assertEqual(second.recorded_at.tzinfo, timezone.utc)
        self.assertLess(
            first.decision_sequence,
            second.decision_sequence,
        )

        self.assertIs(
            service.get_decision(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            ),
            False,
        )
        self.assertFalse(
            service.is_granted(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
        )

    def test_authorization_purposes_are_independent(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        individual = service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )
        publication = service.record(
            participation.id,
            "PUBLICATION",
            False,
        )

        self.assertEqual(individual.decision_sequence, 1)
        self.assertEqual(publication.decision_sequence, 1)

        self.assertIs(
            service.get_decision(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            ),
            True,
        )
        self.assertIs(
            service.get_decision(
                participation.id,
                "PUBLICATION",
            ),
            False,
        )

        self.assertTrue(
            service.is_granted(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
        )
        self.assertFalse(
            service.is_granted(
                participation.id,
                "PUBLICATION",
            )
        )

    def test_rejects_recording_authorization_for_superseded_participation(self):
        participation = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-test",
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
            is_current=False,
            superseded_by=uuid4(),
        )
        service, authorizations = self.create_service(participation)

        with self.assertRaisesRegex(
            PermissionError,
            "Participation is not current",
        ):
            service.record(
                participation.id,
                "INDIVIDUAL_DELIVERY",
                True,
            )

        self.assertEqual(authorizations.items, {})

    def test_get_decision_returns_none_for_superseded_participation(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )

        superseded = Participation(
            id=participation.id,
            function_id=participation.function_id,
            browser_reference=participation.browser_reference,
            table_reference=participation.table_reference,
            created_at=participation.created_at,
            is_current=False,
            superseded_by=uuid4(),
        )
        service._participations.items[participation.id] = superseded

        self.assertIsNone(
            service.get_decision(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
        )

    def test_is_not_granted_for_superseded_participation(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )

        superseded = Participation(
            id=participation.id,
            function_id=participation.function_id,
            browser_reference=participation.browser_reference,
            table_reference=participation.table_reference,
            created_at=participation.created_at,
            is_current=False,
            superseded_by=uuid4(),
        )
        service._participations.items[participation.id] = superseded

        self.assertFalse(
            service.is_granted(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
        )


if __name__ == "__main__":
    unittest.main()
