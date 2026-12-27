import tempfile
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.domain.entities import Participation
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_function_repository import (
    SQLiteFunctionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_repository import (
    SQLiteParticipationRepository,
)


class SQLiteParticipationRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "test.sqlite3"
        )
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()
        self.repository = SQLiteParticipationRepository(self.database)

        self.function_id = uuid4()
        self.browser_reference = "browser-1"
        self.table_reference = "Mesa 1"

        function_repository = SQLiteFunctionRepository(self.database)
        function_repository.provision(
            function_id=self.function_id,
            show_script_id=str(uuid4()),
            scheduled_at=datetime(2030, 1, 1, 20, 0, tzinfo=timezone.utc),
            table_references=(self.table_reference,),
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def make_participation(
        self,
        *,
        participation_id=None,
        browser_reference=None,
        function_id=None,
        table_reference=None,
        is_current=True,
        superseded_by=None,
    ):
        return Participation(
            id=participation_id or uuid4(),
            function_id=function_id or self.function_id,
            browser_reference=(
                browser_reference or self.browser_reference
            ),
            table_reference=table_reference or self.table_reference,
            created_at=datetime.now(timezone.utc),
            is_current=is_current,
            superseded_by=superseded_by,
        )

    def add_table(self, table_reference, enabled=True):
        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                INSERT INTO function_tables (
                    function_id, table_reference, enabled
                )
                VALUES (?, ?, ?)
                """,
                (
                    str(self.function_id),
                    table_reference,
                    int(enabled),
                ),
            )

    def disable_table(self, table_reference):
        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                UPDATE function_tables
                SET enabled = 0
                WHERE function_id = ? AND table_reference = ?
                """,
                (str(self.function_id), table_reference),
            )

    def test_create_and_read_participation(self):
        participation = self.make_participation()

        self.assertTrue(
            self.repository.create_if_absent(participation)
        )
        self.assertEqual(
            self.repository.get(participation.id),
            participation,
        )
        self.assertEqual(
            self.repository.find_current(
                self.browser_reference,
                self.function_id,
                self.table_reference,
            ),
            participation,
        )

    def test_find_current_returns_none_when_origin_is_unoccupied(self):
        self.assertIsNone(
            self.repository.find_current(
                self.browser_reference,
                self.function_id,
                self.table_reference,
            )
        )

    def test_create_rejects_an_occupied_origin_without_modification(self):
        original = self.make_participation()
        conflicting = self.make_participation()

        self.assertTrue(self.repository.create_if_absent(original))
        self.assertFalse(self.repository.create_if_absent(conflicting))

        self.assertEqual(self.repository.get(original.id), original)
        self.assertIsNone(self.repository.get(conflicting.id))

    def test_create_rejects_disabled_table(self):
        self.disable_table(self.table_reference)
        participation = self.make_participation()

        self.assertFalse(
            self.repository.create_if_absent(participation)
        )
        self.assertIsNone(self.repository.get(participation.id))

    def test_create_rejects_duplicate_id_without_modification(self):
        existing = self.make_participation(
            browser_reference="browser-2",
        )
        conflicting = self.make_participation(
            participation_id=existing.id,
            browser_reference="browser-3",
        )

        self.assertTrue(self.repository.create_if_absent(existing))

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.create_if_absent(conflicting)

        self.assertEqual(
            self.repository.get(existing.id),
            existing,
        )
        self.assertIsNone(
            self.repository.find_current(
                "browser-3",
                self.function_id,
                self.table_reference,
            )
        )

    def test_replace_current_updates_both_records_atomically(self):
        previous = self.make_participation()
        replacement = self.make_participation()

        self.assertTrue(self.repository.create_if_absent(previous))
        self.assertTrue(
            self.repository.replace_current(previous.id, replacement)
        )

        stored_previous = self.repository.get(previous.id)
        stored_replacement = self.repository.get(replacement.id)

        self.assertFalse(stored_previous.is_current)
        self.assertEqual(
            stored_previous.superseded_by,
            replacement.id,
        )
        self.assertTrue(stored_replacement.is_current)
        self.assertIsNone(stored_replacement.superseded_by)

        self.assertEqual(
            self.repository.find_current(
                self.browser_reference,
                self.function_id,
                self.table_reference,
            ),
            replacement,
        )

    def test_replace_rejects_missing_previous_without_modification(self):
        replacement = self.make_participation()

        self.assertFalse(
            self.repository.replace_current(uuid4(), replacement)
        )
        self.assertIsNone(self.repository.get(replacement.id))

    def test_replace_rejects_non_current_previous(self):
        previous = self.make_participation()
        first_replacement = self.make_participation()
        second_replacement = self.make_participation()

        self.assertTrue(self.repository.create_if_absent(previous))
        self.assertTrue(
            self.repository.replace_current(
                previous.id,
                first_replacement,
            )
        )

        self.assertFalse(
            self.repository.replace_current(
                previous.id,
                second_replacement,
            )
        )

        self.assertIsNone(self.repository.get(second_replacement.id))
        self.assertEqual(
            self.repository.get(previous.id).superseded_by,
            first_replacement.id,
        )

    def test_replace_rejects_different_origin_without_modification(self):
        self.add_table("Mesa 2")
        previous = self.make_participation()
        replacement = self.make_participation(
            table_reference="Mesa 2",
        )

        self.assertTrue(self.repository.create_if_absent(previous))
        self.assertFalse(
            self.repository.replace_current(previous.id, replacement)
        )

        self.assertEqual(self.repository.get(previous.id), previous)
        self.assertIsNone(self.repository.get(replacement.id))

    def test_replace_rejects_disabled_table_without_modification(self):
        previous = self.make_participation()
        replacement = self.make_participation()

        self.assertTrue(self.repository.create_if_absent(previous))
        self.disable_table(self.table_reference)

        self.assertFalse(
            self.repository.replace_current(previous.id, replacement)
        )

        self.assertEqual(self.repository.get(previous.id), previous)
        self.assertIsNone(self.repository.get(replacement.id))

    def test_replace_rejects_duplicate_replacement_id_without_modification(self):
        previous = self.make_participation()
        existing = self.make_participation(browser_reference="browser-3")

        self.assertTrue(self.repository.create_if_absent(previous))
        self.assertTrue(self.repository.create_if_absent(
            self.make_participation(browser_reference="browser-2")
        ))
        self.assertTrue(self.repository.create_if_absent(existing))

        replacement = self.make_participation(
            participation_id=existing.id,
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.replace_current(previous.id, replacement)

        self.assertEqual(self.repository.get(previous.id), previous)
        self.assertEqual(self.repository.get(existing.id), existing)


if __name__ == "__main__":
    unittest.main()