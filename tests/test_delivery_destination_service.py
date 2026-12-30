import unittest
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.application.delivery_destination_service import (
    DeliveryDestinationService,
)
from event_media_platform.domain.entities import (
    DeliveryChannel,
    DeliveryDestination,
    Participation,
)


class FakeParticipationRepository:
    def __init__(self, items=None):
        self.items = items or {}

    def get(self, participation_id):
        return self.items.get(participation_id)


class FakeDeliveryDestinationRepository:
    def __init__(self):
        self.items = {}
        self.update_result = True

    def add(self, destination):
        self.items[destination.id] = destination

    def get(self, destination_id):
        return self.items.get(destination_id)

    def get_by_participation(self, participation_id):
        return [
            destination
            for destination in self.items.values()
            if destination.participation_id == participation_id
        ]

    def update(self, destination):
        if not self.update_result or destination.id not in self.items:
            return False

        self.items[destination.id] = destination
        return True


class DeliveryDestinationServiceTests(unittest.TestCase):
    def create_participation(self, *, is_current=True):
        return Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-test",
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
            is_current=is_current,
            superseded_by=None if is_current else uuid4(),
        )

    def create_service(self, *participations):
        participation_repository = FakeParticipationRepository(
            {item.id: item for item in participations}
        )
        destination_repository = FakeDeliveryDestinationRepository()
        service = DeliveryDestinationService(
            participation_repository,
            destination_repository,
        )
        return service, destination_repository

    def create_destination(self, participation_id):
        now = datetime.now(timezone.utc)
        return DeliveryDestination(
            id=uuid4(),
            participation_id=participation_id,
            channel=DeliveryChannel.EMAIL,
            value="persona@example.com",
            created_at=now,
            updated_at=now,
        )

    def test_creates_and_persists_destination(self):
        participation = self.create_participation()
        service, destinations = self.create_service(participation)

        destination = service.create(
            participation.id,
            DeliveryChannel.EMAIL,
            "persona@example.com",
        )

        self.assertEqual(destination.participation_id, participation.id)
        self.assertEqual(destination.channel, DeliveryChannel.EMAIL)
        self.assertEqual(destination.value, "persona@example.com")
        self.assertEqual(destination.created_at.tzinfo, timezone.utc)
        self.assertEqual(destination.updated_at.tzinfo, timezone.utc)
        self.assertIs(destinations.items[destination.id], destination)

    def test_rejects_creation_for_nonexistent_participation(self):
        service, destinations = self.create_service()

        with self.assertRaisesRegex(
            ValueError,
            "Participation does not exist",
        ):
            service.create(
                uuid4(),
                DeliveryChannel.EMAIL,
                "persona@example.com",
            )

        self.assertEqual(destinations.items, {})

    def test_rejects_creation_for_superseded_participation(self):
        participation = self.create_participation(is_current=False)
        service, destinations = self.create_service(participation)

        with self.assertRaisesRegex(
            PermissionError,
            "Participation is not current",
        ):
            service.create(
                participation.id,
                DeliveryChannel.EMAIL,
                "persona@example.com",
            )

        self.assertEqual(destinations.items, {})

    def test_lists_destinations_for_participation(self):
        participation = self.create_participation()
        service, destinations = self.create_service(participation)
        first = self.create_destination(participation.id)
        second = self.create_destination(participation.id)
        destinations.add(first)
        destinations.add(second)

        result = service.get_by_participation(participation.id)

        self.assertEqual(result, [first, second])

    def test_rejects_listing_for_nonexistent_participation(self):
        service, _ = self.create_service()

        with self.assertRaisesRegex(
            ValueError,
            "Participation does not exist",
        ):
            service.get_by_participation(uuid4())

    def test_updates_destination_without_changing_its_identity(self):
        participation = self.create_participation()
        service, destinations = self.create_service(participation)
        original = self.create_destination(participation.id)
        destinations.add(original)

        updated = service.update(
            participation.id,
            original.id,
            DeliveryChannel.WHATSAPP,
            "+5491100000000",
        )

        self.assertIsNotNone(updated)
        self.assertEqual(updated.id, original.id)
        self.assertEqual(updated.participation_id, original.participation_id)
        self.assertEqual(updated.created_at, original.created_at)
        self.assertEqual(updated.channel, DeliveryChannel.WHATSAPP)
        self.assertEqual(updated.value, "+5491100000000")
        self.assertGreaterEqual(updated.updated_at, original.updated_at)
        self.assertEqual(destinations.items[original.id], updated)

    def test_returns_none_when_destination_does_not_exist(self):
        participation = self.create_participation()
        service, _ = self.create_service(participation)

        result = service.update(
            participation.id,
            uuid4(),
            DeliveryChannel.EMAIL,
            "persona@example.com",
        )

        self.assertIsNone(result)

    def test_does_not_update_destination_owned_by_another_participation(self):
        first = self.create_participation()
        second = self.create_participation()
        service, destinations = self.create_service(first, second)
        destination = self.create_destination(second.id)
        destinations.add(destination)

        result = service.update(
            first.id,
            destination.id,
            DeliveryChannel.EMAIL,
            "intruso@example.com",
        )

        self.assertIsNone(result)
        self.assertEqual(destinations.items[destination.id], destination)

    def test_returns_none_when_repository_update_fails(self):
        participation = self.create_participation()
        service, destinations = self.create_service(participation)
        destination = self.create_destination(participation.id)
        destinations.add(destination)
        destinations.update_result = False

        result = service.update(
            participation.id,
            destination.id,
            DeliveryChannel.EMAIL,
            "nuevo@example.com",
        )

        self.assertIsNone(result)
        self.assertEqual(destinations.items[destination.id], destination)

    def test_rejects_update_for_superseded_participation(self):
        participation = self.create_participation(is_current=False)
        service, destinations = self.create_service(participation)
        destination = self.create_destination(participation.id)
        destinations.add(destination)

        with self.assertRaisesRegex(
            PermissionError,
            "Participation is not current",
        ):
            service.update(
                participation.id,
                destination.id,
                DeliveryChannel.EMAIL,
                "nuevo@example.com",
            )

        self.assertEqual(destinations.items[destination.id], destination)


if __name__ == "__main__":
    unittest.main()
