import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.domain.entities import (
    DeliveryChannel,
    DeliveryDestination,
    Participation,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_function_repository import (
    SQLiteFunctionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_repository import (
    SQLiteParticipationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_delivery_destination_repository import (
    SQLiteDeliveryDestinationRepository,
)


class SQLiteDeliveryDestinationRepositoryTests(unittest.TestCase):
    """Tests for SQLite persistence of participation delivery destinations."""

    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "test.sqlite3"
        self.database = SQLiteDatabase(database_path)
        self.database.initialize()

        self.function_id = uuid4()
        self.table_reference = "Mesa 1"

        functions = SQLiteFunctionRepository(self.database)
        functions.provision(
            function_id=self.function_id,
            show_script_id=str(uuid4()),
            scheduled_at=datetime(2030, 1, 1, 20, 0, tzinfo=timezone.utc),
            table_references=(self.table_reference,),
        )

        self.participations = SQLiteParticipationRepository(self.database)
        self.repository = SQLiteDeliveryDestinationRepository(self.database)
        self.participation = self._create_participation("browser-1")
        self.other_participation = self._create_participation("browser-2")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _create_participation(self, browser_reference: str) -> Participation:
        participation = Participation(
            id=uuid4(),
            function_id=self.function_id,
            browser_reference=browser_reference,
            table_reference=self.table_reference,
            created_at=datetime.now(timezone.utc),
        )
        self.assertTrue(self.participations.create_if_absent(participation))
        return participation

    def _make_destination(
        self,
        participation_id=None,
        *,
        channel=DeliveryChannel.EMAIL,
        value="spectator@example.com",
        created_at=None,
        updated_at=None,
        destination_id=None,
    ) -> DeliveryDestination:
        timestamp = datetime(2030, 1, 2, 12, 0, tzinfo=timezone.utc)
        return DeliveryDestination(
            id=destination_id or uuid4(),
            participation_id=participation_id or self.participation.id,
            channel=channel,
            value=value,
            created_at=created_at or timestamp,
            updated_at=updated_at or created_at or timestamp,
        )

    def test_add_and_get_preserve_destination(self) -> None:
        destination = self._make_destination()
        self.repository.add(destination)
        self.assertEqual(self.repository.get(destination.id), destination)

    def test_get_returns_none_for_unknown_identifier(self) -> None:
        self.assertIsNone(self.repository.get(uuid4()))

    def test_add_rejects_unknown_participation(self) -> None:
        destination = self._make_destination(uuid4())
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.add(destination)
        self.assertIsNone(self.repository.get(destination.id))

    def test_get_by_participation_returns_empty_list(self) -> None:
        self.assertEqual(
            self.repository.get_by_participation(self.participation.id),
            [],
        )

    def test_participation_can_have_multiple_destinations(self) -> None:
        first_time = datetime(2030, 1, 2, 12, 0, tzinfo=timezone.utc)
        second_time = first_time + timedelta(seconds=1)
        first = self._make_destination(created_at=first_time)
        second = self._make_destination(
            channel=DeliveryChannel.WHATSAPP,
            value="+5491112345678",
            created_at=second_time,
        )

        self.repository.add(second)
        self.repository.add(first)

        self.assertEqual(
            self.repository.get_by_participation(self.participation.id),
            [first, second],
        )

    def test_destinations_are_scoped_to_their_participation(self) -> None:
        first = self._make_destination()
        second = self._make_destination(
            self.other_participation.id,
            value="other@example.com",
        )
        self.repository.add(first)
        self.repository.add(second)

        self.assertEqual(
            self.repository.get_by_participation(self.participation.id),
            [first],
        )
        self.assertEqual(
            self.repository.get_by_participation(
                self.other_participation.id
            ),
            [second],
        )

    def test_update_changes_channel_value_and_updated_at(self) -> None:
        original = self._make_destination()
        self.repository.add(original)

        updated = DeliveryDestination(
            id=original.id,
            participation_id=original.participation_id,
            channel=DeliveryChannel.INSTAGRAM,
            value="@spectator",
            created_at=original.created_at,
            updated_at=original.updated_at + timedelta(minutes=1),
        )

        self.assertTrue(self.repository.update(updated))
        self.assertEqual(self.repository.get(original.id), updated)

    def test_update_does_not_change_creation_time_or_ownership(self) -> None:
        original = self._make_destination()
        self.repository.add(original)

        attempted_update = DeliveryDestination(
            id=original.id,
            participation_id=self.other_participation.id,
            channel=DeliveryChannel.X,
            value="@other",
            created_at=original.created_at,
            updated_at=original.updated_at + timedelta(minutes=1),
        )

        self.assertFalse(self.repository.update(attempted_update))
        self.assertEqual(self.repository.get(original.id), original)

    def test_update_returns_false_for_unknown_destination(self) -> None:
        self.assertFalse(self.repository.update(self._make_destination()))

    def test_deleting_participation_cascades_destinations(self) -> None:
        destination = self._make_destination()
        self.repository.add(destination)

        with closing(self.database.connect()) as connection:
            connection.execute(
                "DELETE FROM participations WHERE id = ?",
                (str(self.participation.id),),
            )

        self.assertIsNone(self.repository.get(destination.id))

    def test_repository_rejects_invalid_destination_type(self) -> None:
        with self.assertRaises(TypeError):
            self.repository.add("not-a-destination")
        with self.assertRaises(TypeError):
            self.repository.update("not-a-destination")

    def test_repository_rejects_invalid_identifier_types(self) -> None:
        with self.assertRaises(TypeError):
            self.repository.get(str(self.participation.id))
        with self.assertRaises(TypeError):
            self.repository.get_by_participation(
                str(self.participation.id)
            )


if __name__ == "__main__":
    unittest.main()
