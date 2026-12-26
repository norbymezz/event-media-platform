import unittest
from uuid import uuid4

from event_media_platform.application.participation_service import (
    ParticipationService,
)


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


class ParticipationServiceTests(unittest.TestCase):
    def test_creates_and_persists_participation(self):
        function_id = uuid4()
        functions = FakeFunctionReader({function_id})
        repository = FakeParticipationRepository()
        service = ParticipationService(functions, repository)

        participation = service.create(
            function_id,
            table_reference="Mesa 12",
        )

        self.assertEqual(participation.function_id, function_id)
        self.assertEqual(participation.table_reference, "Mesa 12")
        self.assertEqual(
            repository.get(participation.id),
            participation,
        )

    def test_rejects_nonexistent_function(self):
        functions = FakeFunctionReader(set())
        repository = FakeParticipationRepository()
        service = ParticipationService(functions, repository)

        with self.assertRaisesRegex(
            ValueError,
            "Function does not exist",
        ):
            service.create(uuid4())

        self.assertEqual(repository.items, {})


if __name__ == "__main__":
    unittest.main()
