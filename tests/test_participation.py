
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.domain.entities import Participation


class TestParticipation(unittest.TestCase):
    def setUp(self):
        self.participation_id = uuid4()
        self.function_id = uuid4()
        self.created_at = datetime.now(timezone.utc)

    def test_creates_valid_participation(self):
        participation = Participation(
            id=self.participation_id,
            function_id=self.function_id,
            created_at=self.created_at,
            table_reference="Mesa 12",
        )

        self.assertEqual(participation.id, self.participation_id)
        self.assertEqual(participation.function_id, self.function_id)
        self.assertEqual(participation.created_at, self.created_at)
        self.assertEqual(participation.table_reference, "Mesa 12")

    def test_table_reference_can_be_none(self):
        participation = Participation(
            id=self.participation_id,
            function_id=self.function_id,
            created_at=self.created_at,
        )

        self.assertIsNone(participation.table_reference)

    def test_rejects_invalid_id(self):
        with self.assertRaises(TypeError):
            Participation(
                id="invalid",
                function_id=self.function_id,
                created_at=self.created_at,
            )

    def test_rejects_invalid_function_id(self):
        with self.assertRaises(TypeError):
            Participation(
                id=self.participation_id,
                function_id="invalid",
                created_at=self.created_at,
            )

    def test_rejects_naive_datetime(self):
        with self.assertRaises(ValueError):
            Participation(
                id=self.participation_id,
                function_id=self.function_id,
                created_at=datetime.now(),
            )

    def test_rejects_empty_table_reference(self):
        with self.assertRaises(ValueError):
            Participation(
                id=self.participation_id,
                function_id=self.function_id,
                created_at=self.created_at,
                table_reference="   ",
            )

    def test_is_immutable(self):
        participation = Participation(
            id=self.participation_id,
            function_id=self.function_id,
            created_at=self.created_at,
        )

        with self.assertRaises(AttributeError):
            participation.table_reference = "Mesa 15"


if __name__ == "__main__":
    unittest.main()
