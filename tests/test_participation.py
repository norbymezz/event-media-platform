import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.domain.entities import Participation


class TestParticipation(unittest.TestCase):
    def setUp(self):
        self.participation_id = uuid4()
        self.function_id = uuid4()
        self.created_at = datetime.now(timezone.utc)

    def create_participation(self, **overrides):
        values = {
            "id": self.participation_id,
            "function_id": self.function_id,
            "browser_reference": "browser-reference-123",
            "table_reference": "Mesa 12",
            "created_at": self.created_at,
        }
        values.update(overrides)
        return Participation(**values)

    def test_creates_valid_current_participation(self):
        participation = self.create_participation()

        self.assertEqual(participation.id, self.participation_id)
        self.assertEqual(participation.function_id, self.function_id)
        self.assertEqual(
            participation.browser_reference,
            "browser-reference-123",
        )
        self.assertEqual(participation.table_reference, "Mesa 12")
        self.assertTrue(participation.is_current)
        self.assertIsNone(participation.superseded_by)

    def test_creates_superseded_participation(self):
        successor_id = uuid4()
        participation = self.create_participation(
            is_current=False,
            superseded_by=successor_id,
        )

        self.assertFalse(participation.is_current)
        self.assertEqual(participation.superseded_by, successor_id)

    def test_rejects_invalid_id(self):
        with self.assertRaises(TypeError):
            self.create_participation(id="invalid")

    def test_rejects_invalid_function_id(self):
        with self.assertRaises(TypeError):
            self.create_participation(function_id="invalid")

    def test_rejects_empty_browser_reference(self):
        with self.assertRaises(ValueError):
            self.create_participation(browser_reference="   ")

    def test_rejects_non_string_browser_reference(self):
        with self.assertRaises(TypeError):
            self.create_participation(browser_reference=None)

    def test_rejects_empty_table_reference(self):
        with self.assertRaises(ValueError):
            self.create_participation(table_reference="   ")

    def test_rejects_non_string_table_reference(self):
        with self.assertRaises(TypeError):
            self.create_participation(table_reference=None)

    def test_rejects_naive_datetime(self):
        with self.assertRaises(ValueError):
            self.create_participation(created_at=datetime.now())

    def test_rejects_current_participation_with_successor(self):
        with self.assertRaises(ValueError):
            self.create_participation(superseded_by=uuid4())

    def test_rejects_superseded_participation_without_successor(self):
        with self.assertRaises(ValueError):
            self.create_participation(is_current=False)

    def test_rejects_self_supersession(self):
        with self.assertRaises(ValueError):
            self.create_participation(
                is_current=False,
                superseded_by=self.participation_id,
            )

    def test_rejects_invalid_successor_type(self):
        with self.assertRaises(TypeError):
            self.create_participation(superseded_by="invalid")

    def test_rejects_non_boolean_current_state(self):
        with self.assertRaises(TypeError):
            self.create_participation(is_current=1)

    def test_is_immutable(self):
        participation = self.create_participation()

        with self.assertRaises(FrozenInstanceError):
            participation.table_reference = "Mesa 15"


if __name__ == "__main__":
    unittest.main()
