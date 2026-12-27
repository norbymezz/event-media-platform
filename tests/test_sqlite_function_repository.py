import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_function_repository import (
    FunctionProvisioningConflict,
    SQLiteFunctionRepository,
)


class SQLiteFunctionRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "test.sqlite3"
        )
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()
        self.repository = SQLiteFunctionRepository(self.database)

        self.function_id = uuid4()
        self.show_script_id = "show-script-1"
        self.scheduled_at = datetime(
            2030, 1, 1, 20, 0, tzinfo=timezone.utc
        )
        self.table_references = ("Mesa 1", "Mesa 2")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def provision(self):
        return self.repository.provision(
            self.function_id,
            self.show_script_id,
            self.scheduled_at,
            self.table_references,
        )

    def read_function(self):
        with closing(self.database.connect()) as connection:
            return connection.execute(
                """
                SELECT *
                FROM functions
                WHERE id = ?
                """,
                (str(self.function_id),),
            ).fetchone()

    def read_tables(self):
        with closing(self.database.connect()) as connection:
            rows = connection.execute(
                """
                SELECT table_reference, enabled
                FROM function_tables
                WHERE function_id = ?
                ORDER BY table_reference
                """,
                (str(self.function_id),),
            ).fetchall()

        return [
            (row["table_reference"], row["enabled"])
            for row in rows
        ]

    def test_provision_creates_function_and_tables(self):
        self.assertIsNone(self.provision())

        function = self.read_function()

        self.assertIsNotNone(function)
        self.assertEqual(function["id"], str(self.function_id))
        self.assertEqual(
            function["show_script_id"],
            self.show_script_id,
        )
        self.assertEqual(
            function["scheduled_at"],
            self.scheduled_at.isoformat(),
        )
        self.assertTrue(function["created_at"])

        self.assertEqual(
            self.read_tables(),
            [
                ("Mesa 1", 1),
                ("Mesa 2", 1),
            ],
        )

        self.assertTrue(self.repository.exists(self.function_id))

    def test_exists_returns_false_when_function_does_not_exist(self):
        self.assertFalse(self.repository.exists(self.function_id))

    def test_provision_is_idempotent_and_ignores_table_order(self):
        self.provision()
        original_function = self.read_function()

        self.repository.provision(
            self.function_id,
            self.show_script_id,
            self.scheduled_at,
            ("Mesa 2", "Mesa 1"),
        )

        current_function = self.read_function()

        self.assertEqual(
            current_function["created_at"],
            original_function["created_at"],
        )
        self.assertEqual(
            self.read_tables(),
            [
                ("Mesa 1", 1),
                ("Mesa 2", 1),
            ],
        )

    def test_provision_is_idempotent_for_equivalent_timezones(self):
        self.provision()
        original_function = self.read_function()

        equivalent_time = datetime(
            2030,
            1,
            1,
            17,
            0,
            tzinfo=timezone(timedelta(hours=-3)),
        )

        self.repository.provision(
            self.function_id,
            self.show_script_id,
            equivalent_time,
            self.table_references,
        )

        self.assertEqual(
            self.read_function()["scheduled_at"],
            original_function["scheduled_at"],
        )

    def test_idempotent_provision_preserves_disabled_tables(self):
        self.provision()

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                UPDATE function_tables
                SET enabled = 0
                WHERE function_id = ?
                  AND table_reference = ?
                """,
                (str(self.function_id), "Mesa 1"),
            )

        self.repository.provision(
            self.function_id,
            self.show_script_id,
            self.scheduled_at,
            self.table_references,
        )

        self.assertEqual(
            self.read_tables(),
            [
                ("Mesa 1", 0),
                ("Mesa 2", 1),
            ],
        )

    def test_provision_rejects_different_existing_configuration(self):
        self.provision()

        conflicting_configurations = [
            (
                "different show script",
                "show-script-2",
                self.scheduled_at,
                self.table_references,
            ),
            (
                "different scheduled time",
                self.show_script_id,
                datetime(2030, 1, 2, 20, 0, tzinfo=timezone.utc),
                self.table_references,
            ),
            (
                "different tables",
                self.show_script_id,
                self.scheduled_at,
                ("Mesa 1", "Mesa 3"),
            ),
        ]

        original_function = self.read_function()
        original_tables = self.read_tables()

        for (
            description,
            show_script_id,
            scheduled_at,
            table_references,
        ) in conflicting_configurations:
            with self.subTest(description=description):
                with self.assertRaises(FunctionProvisioningConflict):
                    self.repository.provision(
                        self.function_id,
                        show_script_id,
                        scheduled_at,
                        table_references,
                    )

                self.assertEqual(
                    self.read_function()["created_at"],
                    original_function["created_at"],
                )
                self.assertEqual(self.read_tables(), original_tables)

    def test_provision_rolls_back_function_and_tables_on_failure(self):
        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                CREATE TRIGGER reject_second_table
                BEFORE INSERT ON function_tables
                WHEN NEW.table_reference = 'Mesa 2'
                BEGIN
                    SELECT RAISE(ABORT, 'simulated insertion failure');
                END;
                """
            )

        with self.assertRaises(sqlite3.IntegrityError):
            self.provision()

        self.assertIsNone(self.read_function())
        self.assertEqual(self.read_tables(), [])
        self.assertFalse(self.repository.exists(self.function_id))

    def test_provision_rejects_naive_datetime(self):
        with self.assertRaises(ValueError):
            self.repository.provision(
                self.function_id,
                self.show_script_id,
                datetime(2030, 1, 1, 20, 0),
                self.table_references,
            )

        self.assertIsNone(self.read_function())

    def test_provision_rejects_empty_or_duplicate_tables(self):
        invalid_tables = [
            (),
            ("Mesa 1", ""),
            ("Mesa 1", "   "),
            ("Mesa 1", "Mesa 1"),
        ]

        for table_references in invalid_tables:
            with self.subTest(table_references=table_references):
                with self.assertRaises(ValueError):
                    self.repository.provision(
                        self.function_id,
                        self.show_script_id,
                        self.scheduled_at,
                        table_references,
                    )

                self.assertIsNone(self.read_function())

    def test_provision_rejects_invalid_argument_types(self):
        invalid_arguments = [
            (str(self.function_id), self.show_script_id,
             self.scheduled_at, self.table_references),
            (self.function_id, 123, self.scheduled_at,
             self.table_references),
            (self.function_id, self.show_script_id, "2030-01-01",
             self.table_references),
            (self.function_id, self.show_script_id, self.scheduled_at,
             "Mesa 1"),
            (self.function_id, self.show_script_id, self.scheduled_at,
             ("Mesa 1", 123)),
        ]

        for arguments in invalid_arguments:
            with self.subTest(arguments=arguments):
                with self.assertRaises(TypeError):
                    self.repository.provision(*arguments)

                self.assertIsNone(self.read_function())

    def test_exists_rejects_non_uuid_argument(self):
        with self.assertRaises(TypeError):
            self.repository.exists(str(self.function_id))

    def test_list_enabled_tables_excludes_disabled_tables(self):
        """Only tables enabled for the function are returned."""
        self.provision()

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                UPDATE function_tables
                SET enabled = 0
                WHERE function_id = ?
                  AND table_reference = ?
                """,
                (str(self.function_id), "Mesa 1"),
            )

        self.assertEqual(
            self.repository.list_enabled_tables(self.function_id),
            ["Mesa 2"],
        )

    def test_list_enabled_tables_returns_empty_list_when_all_disabled(self):
        """A function without enabled tables returns an empty list."""
        self.provision()

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                UPDATE function_tables
                SET enabled = 0
                WHERE function_id = ?
                """,
                (str(self.function_id),),
            )

        self.assertEqual(
            self.repository.list_enabled_tables(self.function_id),
            [],
        )

    def test_list_enabled_tables_rejects_non_uuid_argument(self):
        """The repository requires a UUID as function identifier."""
        with self.assertRaises(TypeError):
            self.repository.list_enabled_tables(str(self.function_id))

if __name__ == "__main__":
    unittest.main()
