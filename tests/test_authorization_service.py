
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.application.authorization_service import (
    AuthorizationService,
)
from event_media_platform.domain.entities import Participation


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

    def add(self, authorization):
        self.items[authorization.id] = authorization

    def get_by_participation(self, participation_id):
        return [
            authorization
            for authorization in self.items.values()
            if authorization.participation_id == participation_id
        ]


class AuthorizationServiceTests(unittest.TestCase):
    def create_participation(self):
        return Participation(
            id=uuid4(),
            function_id=uuid4(),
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

    def test_is_not_granted_without_authorizations(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        self.assertFalse(
            service.is_granted(
                participation.id,
                "INDIVIDUAL_DELIVERY",
            )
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

        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )
        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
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

        service.record(
            participation.id,
            "INDIVIDUAL_DELIVERY",
            True,
        )
        service.record(
            participation.id,
            "PUBLICATION",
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


if __name__ == "__main__":
    unittest.main()
