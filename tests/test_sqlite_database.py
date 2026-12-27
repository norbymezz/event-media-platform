import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)


class SQLiteDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "test.sqlite3"
        )
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def insert_function_and_table(
        self,
        connection,
        function_id=None,
        table_reference="Mesa 1",
    ):
        function_id = function_id or str(uuid4())

        connection.execute(
            """
            INSERT INTO functions (
                id,
                show_script_id,
                scheduled_at,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                function_id,
                str(uuid4()),
                "2030-01-01T20:00:00+00:00",
                "2030-01-01T12:00:00+00:00",
            ),
        )

        connection.execute(
            """
            INSERT INTO function_tables (
                function_id,
                table_reference
            )
            VALUES (?, ?)
            """,
            (function_id, table_reference),
        )

        return function_id

    def insert_participation(
        self,
        connection,
        function_id,
        participation_id=None,
        browser_reference="browser-1",
        table_reference="Mesa 1",
        is_current=1,
        superseded_by=None,
    ):
        participation_id = participation_id or str(uuid4())

        connection.execute(
            """
            INSERT INTO participations (
                id,
                function_id,
                browser_reference,
                table_reference,
                created_at,
                is_current,
                superseded_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                participation_id,
                function_id,
                browser_reference,
                table_reference,
                "2030-01-01T20:00:00+00:00",
                is_current,
                superseded_by,
            ),
        )

        return participation_id

    def test_rejects_invalid_timeout_values(self):
        invalid_values = [
            0,
            -1,
            -0.1,
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            False,
            "5",
            None,
            10**1000,
        ]

        for value in invalid_values:
            with self.subTest(timeout_seconds=value):
                with self.assertRaises(ValueError):
                    SQLiteDatabase(self.database_path, value)

    def test_rounds_positive_submillisecond_timeout_up_to_one_ms(self):
        database = SQLiteDatabase(
            self.database_path,
            timeout_seconds=0.0001,
        )

        with closing(database.connect()) as connection:
            busy_timeout = connection.execute(
                "PRAGMA busy_timeout"
            ).fetchone()[0]

        self.assertEqual(busy_timeout, 1)

    def test_rejects_timeout_above_sqlite_supported_limit(self):
        excessive_timeout = (
            SQLiteDatabase._MAX_BUSY_TIMEOUT_MS / 1000
        ) + 1

        with self.assertRaises(ValueError):
            SQLiteDatabase(self.database_path, excessive_timeout)

    def test_accepts_integer_timeout(self):
        database = SQLiteDatabase(
            self.database_path,
            timeout_seconds=2,
        )

        self.assertEqual(database.timeout_seconds, 2.0)
        self.assertEqual(database._busy_timeout_ms, 2000)

    def test_initialize_is_idempotent(self):
        self.database.initialize()

        with closing(self.database.connect()) as connection:
            tables = {
                row["name"]
                for row in connection.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    """
                )
            }

        self.assertTrue(
            {
                "functions",
                "function_tables",
                "participations",
                "authorizations",
                "media_assets",
                "media_asset_derivations",
                "participation_media_assets",
            }.issubset(tables)
        )

    def test_each_connection_enables_foreign_keys_and_busy_timeout(self):
        connection = self.database.connect()

        try:
            foreign_keys = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]

            busy_timeout = connection.execute(
                "PRAGMA busy_timeout"
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(foreign_keys, 1)
        self.assertEqual(busy_timeout, 5000)

    def test_rejects_two_current_participations_for_same_origin(self):
        with closing(self.database.connect()) as connection:
            function_id = self.insert_function_and_table(connection)

            self.insert_participation(connection, function_id)

            with self.assertRaises(sqlite3.IntegrityError):
                self.insert_participation(connection, function_id)

    def test_allows_replacement_with_deferred_successor_reference(self):
        with closing(self.database.connect()) as connection:
            function_id = self.insert_function_and_table(connection)

            previous_id = self.insert_participation(
                connection,
                function_id,
            )
            replacement_id = str(uuid4())

            connection.execute("BEGIN IMMEDIATE")

            connection.execute(
                """
                UPDATE participations
                SET is_current = 0, superseded_by = ?
                WHERE id = ?
                """,
                (replacement_id, previous_id),
            )

            self.insert_participation(
                connection,
                function_id,
                participation_id=replacement_id,
            )

            connection.commit()

            previous = connection.execute(
                "SELECT * FROM participations WHERE id = ?",
                (previous_id,),
            ).fetchone()

            replacement = connection.execute(
                "SELECT * FROM participations WHERE id = ?",
                (replacement_id,),
            ).fetchone()

        self.assertEqual(previous["is_current"], 0)
        self.assertEqual(previous["superseded_by"], replacement_id)
        self.assertEqual(replacement["is_current"], 1)
        self.assertIsNone(replacement["superseded_by"])

    def test_rejects_participation_for_unknown_table(self):
        with closing(self.database.connect()) as connection:
            function_id = self.insert_function_and_table(connection)

            with self.assertRaises(sqlite3.IntegrityError):
                self.insert_participation(
                    connection,
                    function_id,
                    table_reference="Mesa inexistente",
                )


if __name__ == "__main__":
    unittest.main()
