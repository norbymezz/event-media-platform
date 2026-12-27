import unittest
from dataclasses import replace
from uuid import uuid4

from event_media_platform.application.participation_service import (
    ParticipationConflict,
    ParticipationService,
)


class FakeFunctionReader:
    def __init__(self, existing_ids, enabled_tables=None):
        self.existing_ids = set(existing_ids)
        self.enabled_tables = enabled_tables or {}

    def exists(self, function_id):
        return function_id in self.existing_ids

    def list_enabled_tables(self, function_id):
        return list(self.enabled_tables.get(function_id, []))


class FakeParticipationRepository:
    """Double en memoria que simula operaciones atomicas."""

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
        for item in self.items.values():
            if (
                item.is_current
                and item.browser_reference == browser_reference
                and item.function_id == function_id
                and item.table_reference == table_reference
            ):
                return item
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


class ParticipationServiceTests(unittest.TestCase):
    def setUp(self):
        self.function_id = uuid4()
        self.table_reference = "Mesa 12"
        self.functions = FakeFunctionReader(
            {self.function_id},
            {self.function_id: [self.table_reference]},
        )
        self.repository = FakeParticipationRepository()

        self.service = ParticipationService(
            self.functions,
            self.repository,
        )
        self.browser_reference = "browser-reference-123"

    def create(self):
        return self.service.create(
            self.function_id,
            self.browser_reference,
            self.table_reference,
        )

    def test_creates_and_persists_participation(self):
        participation = self.create()

        self.assertEqual(participation.function_id, self.function_id)
        self.assertEqual(
            participation.browser_reference,
            self.browser_reference,
        )
        self.assertEqual(
            participation.table_reference,
            self.table_reference,
        )
        self.assertTrue(participation.is_current)
        self.assertIsNone(participation.superseded_by)
        self.assertEqual(
            self.repository.get(participation.id),
            participation,
        )

    def test_returns_conflict_when_current_participation_exists(self):
        existing = self.create()

        result = self.create()

        self.assertIsInstance(result, ParticipationConflict)
        self.assertEqual(result.participation, existing)
        self.assertEqual(len(self.repository.items), 1)

    def test_can_create_participation_for_another_origin(self):
        first = self.create()

        second = self.service.create(
            self.function_id,
            "another-browser-reference",
            self.table_reference,
        )

        self.assertNotIsInstance(second, ParticipationConflict)
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(len(self.repository.items), 2)

    def test_rejects_nonexistent_function(self):
        service = ParticipationService(
            FakeFunctionReader(set()),
            self.repository,
        )

        with self.assertRaisesRegex(
            ValueError,
            "Function does not exist",
        ):
            service.create(
                uuid4(),
                self.browser_reference,
                self.table_reference,
            )

        self.assertEqual(self.repository.items, {})

    def test_replaces_current_participation(self):
        previous = self.create()

        replacement = self.service.replace(previous.id)

        self.assertNotIsInstance(replacement, ParticipationConflict)
        self.assertNotEqual(replacement.id, previous.id)
        self.assertTrue(replacement.is_current)
        self.assertEqual(replacement.function_id, previous.function_id)
        self.assertEqual(
            replacement.browser_reference,
            previous.browser_reference,
        )
        self.assertEqual(
            replacement.table_reference,
            previous.table_reference,
        )

        stored_previous = self.repository.get(previous.id)
        self.assertFalse(stored_previous.is_current)
        self.assertEqual(stored_previous.superseded_by, replacement.id)
        self.assertEqual(
            self.repository.find_current(
                self.browser_reference,
                self.function_id,
                self.table_reference,
            ),
            replacement,
        )

    def test_replacing_superseded_participation_returns_conflict(self):
        previous = self.create()
        replacement = self.service.replace(previous.id)

        result = self.service.replace(previous.id)

        self.assertIsInstance(result, ParticipationConflict)
        self.assertEqual(result.participation, replacement)
        self.assertEqual(len(self.repository.items), 2)

    def test_rejects_replacement_of_nonexistent_participation(self):
        with self.assertRaisesRegex(
            ValueError,
            "Participation does not exist",
        ):
            self.service.replace(uuid4())

    def test_repository_refuses_creation_when_origin_is_occupied(self):
        first = self.create()
        second = self.service.create(
            self.function_id,
            self.browser_reference,
            self.table_reference,
        )

        self.assertIsInstance(second, ParticipationConflict)
        self.assertEqual(
            self.repository.find_current(
                self.browser_reference,
                self.function_id,
                self.table_reference,
            ),
            first,
        )

    def test_rejects_creation_for_disabled_table(self):
        self.functions.enabled_tables[self.function_id] = []

        with self.assertRaisesRegex(
            ValueError,
            "Table is not enabled for function",
        ):
            self.create()

        self.assertEqual(self.repository.items, {})

    def test_rejects_replacement_for_disabled_table(self):
        previous = self.create()
        self.functions.enabled_tables[self.function_id] = []

        with self.assertRaisesRegex(
            ValueError,
            "Table is not enabled for function",
        ):
            self.service.replace(previous.id)

        # The historical participation remains unchanged.
        self.assertEqual(self.repository.get(previous.id), previous)

if __name__ == "__main__":
    unittest.main()
