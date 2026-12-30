import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from event_media_platform.domain.entities import (
    DeliveryChannel,
    DeliveryDestination,
)


class TestDeliveryDestination(unittest.TestCase):
    def setUp(self):
        self.destination_id = uuid4()
        self.participation_id = uuid4()
        self.created_at = datetime.now(timezone.utc)
        self.updated_at = self.created_at + timedelta(minutes=1)

    def create_destination(self, **overrides):
        values = {
            "id": self.destination_id,
            "participation_id": self.participation_id,
            "channel": DeliveryChannel.EMAIL,
            "value": "spectator@example.com",
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        values.update(overrides)
        return DeliveryDestination(**values)

    def test_creates_valid_email_destination(self):
        destination = self.create_destination()

        self.assertEqual(destination.id, self.destination_id)
        self.assertEqual(destination.participation_id, self.participation_id)
        self.assertEqual(destination.channel, DeliveryChannel.EMAIL)
        self.assertEqual(destination.value, "spectator@example.com")
        self.assertEqual(destination.created_at, self.created_at)
        self.assertEqual(destination.updated_at, self.updated_at)

    def test_supports_all_declared_channels(self):
        for channel in DeliveryChannel:
            with self.subTest(channel=channel):
                destination = self.create_destination(channel=channel)
                self.assertEqual(destination.channel, channel)

    def test_allows_multiple_destinations_for_same_participation(self):
        first = self.create_destination()
        second = self.create_destination(
            id=uuid4(),
            channel=DeliveryChannel.INSTAGRAM,
            value="@spectator",
        )

        self.assertEqual(first.participation_id, second.participation_id)
        self.assertNotEqual(first.id, second.id)

    def test_rejects_invalid_id(self):
        with self.assertRaises(TypeError):
            self.create_destination(id="invalid")

    def test_rejects_invalid_participation_id(self):
        with self.assertRaises(TypeError):
            self.create_destination(participation_id="invalid")

    def test_rejects_invalid_channel(self):
        with self.assertRaises(TypeError):
            self.create_destination(channel="EMAIL")

    def test_rejects_non_string_value(self):
        with self.assertRaises(TypeError):
            self.create_destination(value=None)

    def test_rejects_empty_value(self):
        with self.assertRaises(ValueError):
            self.create_destination(value="   ")

    def test_rejects_naive_created_at(self):
        with self.assertRaises(ValueError):
            self.create_destination(created_at=datetime.now())

    def test_rejects_naive_updated_at(self):
        with self.assertRaises(ValueError):
            self.create_destination(updated_at=datetime.now())

    def test_rejects_updated_at_before_created_at(self):
        with self.assertRaises(ValueError):
            self.create_destination(
                updated_at=self.created_at - timedelta(seconds=1)
            )

    def test_allows_equal_creation_and_update_timestamps(self):
        destination = self.create_destination(
            updated_at=self.created_at
        )

        self.assertEqual(destination.created_at, destination.updated_at)

    def test_is_immutable(self):
        destination = self.create_destination()

        with self.assertRaises(FrozenInstanceError):
            destination.value = "other@example.com"


if __name__ == "__main__":
    unittest.main()
