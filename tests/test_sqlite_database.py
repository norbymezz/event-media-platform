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
                "media_normalization_jobs",
                "media_ingestion_reservations",
            }.issubset(tables)
        )

    def test_media_ingestion_reservations_constraints_and_cascade(self):
        created_at = "2030-01-01T12:00:00+00:00"
        expires_at = "2030-01-01T13:00:00+00:00"
        reservation_token = str(uuid4())

        with closing(self.database.connect()) as connection:
            function_id = self.insert_function_and_table(connection)
            participation_id = self.insert_participation(
                connection,
                function_id,
            )

            connection.execute(
                """
                INSERT INTO media_ingestion_reservations (
                    participation_id,
                    reservation_token,
                    created_at,
                    expires_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    participation_id,
                    reservation_token,
                    created_at,
                    expires_at,
                ),
            )
            connection.commit()

            self.database.initialize()

            persisted = connection.execute(
                """
                SELECT reservation_token, created_at, expires_at
                FROM media_ingestion_reservations
                WHERE participation_id = ?
                """,
                (participation_id,),
            ).fetchone()

            self.assertIsNotNone(persisted)
            self.assertEqual(persisted["reservation_token"], reservation_token)
            self.assertEqual(persisted["created_at"], created_at)
            self.assertEqual(persisted["expires_at"], expires_at)

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(media_ingestion_reservations)"
                )
            }
            self.assertTrue({
                "participation_id",
                "reservation_token",
                "created_at",
                "expires_at",
            }.issubset(columns))

            indexes = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA index_list(media_ingestion_reservations)"
                )
            }
            self.assertIn(
                "ix_media_ingestion_reservations_expiration",
                indexes,
            )

            foreign_keys = connection.execute(
                "PRAGMA foreign_key_list(media_ingestion_reservations)"
            ).fetchall()
            self.assertTrue(any(
                row["table"] == "participations"
                and row["from"] == "participation_id"
                and row["to"] == "id"
                for row in foreign_keys
            ))

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO media_ingestion_reservations (
                        participation_id,
                        reservation_token,
                        created_at,
                        expires_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        participation_id,
                        str(uuid4()),
                        created_at,
                        expires_at,
                    ),
                )

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO media_ingestion_reservations (
                        participation_id,
                        reservation_token,
                        created_at,
                        expires_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        str(uuid4()),
                        reservation_token,
                        created_at,
                        expires_at,
                    ),
                )

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO media_ingestion_reservations (
                        participation_id,
                        reservation_token,
                        created_at,
                        expires_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        participation_id,
                        "   ",
                        created_at,
                        expires_at,
                    ),
                )

            connection.execute(
                "DELETE FROM participations WHERE id = ?",
                (participation_id,),
            )

            remaining = connection.execute(
                """
                SELECT COUNT(*)
                FROM media_ingestion_reservations
                WHERE participation_id = ?
                """,
                (participation_id,),
            ).fetchone()[0]

            self.assertEqual(remaining, 0)

    def test_media_normalization_jobs_constraints_and_initialize_preserves_data(self):
        created_at = "2030-01-01T12:00:00+00:00"
        original_id = str(uuid4())
        job_id = str(uuid4())
        derived_id = str(uuid4())

        with closing(self.database.connect()) as connection:
            connection.execute(
                "INSERT INTO media_assets "
                "(id, provenance, created_at) VALUES (?, ?, ?)",
                (original_id, "SPECTATOR_UPLOAD", created_at),
            )

            def insert_job(
                *,
                job_id_value=None,
                original_id_value=original_id,
                profile_id_value="CANONICAL_VIDEO",
                profile_version_value="1.0",
                derived_id_value=None,
                status_value="PENDING",
                attempt_count_value=0,
                started_at_value=None,
                finished_at_value=None,
                lease_token_value=None,
                lease_expires_at_value=None,
                failure_reason_value=None,
                report_value=None,
            ):
                connection.execute(
                    "INSERT INTO media_normalization_jobs ("
                    "id, original_media_asset_id, profile_id, profile_version, "
                    "derived_media_asset_id, status, attempt_count, created_at, "
                    "updated_at, started_at, finished_at, lease_token, "
                    "lease_expires_at, failure_reason, validation_report_json"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        job_id_value or str(uuid4()),
                        original_id_value,
                        profile_id_value,
                        profile_version_value,
                        derived_id_value or str(uuid4()),
                        status_value,
                        attempt_count_value,
                        created_at,
                        created_at,
                        started_at_value,
                        finished_at_value,
                        lease_token_value,
                        lease_expires_at_value,
                        failure_reason_value,
                        report_value,
                    ),
                )

            insert_job(job_id_value=job_id, derived_id_value=derived_id)
            connection.commit()

            self.database.initialize()

            persisted = connection.execute(
                "SELECT id, derived_media_asset_id "
                "FROM media_normalization_jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
            self.assertIsNotNone(persisted)
            self.assertEqual(persisted["derived_media_asset_id"], derived_id)

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(media_normalization_jobs)"
                )
            }
            self.assertTrue({
                "id", "original_media_asset_id", "profile_id",
                "profile_version", "derived_media_asset_id", "status",
                "attempt_count", "created_at", "updated_at", "started_at",
                "finished_at", "lease_token", "lease_expires_at",
                "failure_reason", "validation_report_json",
            }.issubset(columns))

            indexes = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA index_list(media_normalization_jobs)"
                )
            }
            self.assertIn("ix_media_normalization_jobs_status", indexes)
            self.assertIn("ix_media_normalization_jobs_lease", indexes)

            foreign_keys = connection.execute(
                "PRAGMA foreign_key_list(media_normalization_jobs)"
            ).fetchall()
            self.assertTrue(any(
                row["table"] == "media_assets"
                and row["from"] == "original_media_asset_id"
                and row["to"] == "id"
                for row in foreign_keys
            ))

            with self.assertRaises(sqlite3.IntegrityError):
                insert_job(derived_id_value=str(uuid4()))

            with self.assertRaises(sqlite3.IntegrityError):
                insert_job(
                    profile_version_value="2.0",
                    derived_id_value=derived_id,
                )

            with self.assertRaises(sqlite3.IntegrityError):
                insert_job(
                    profile_id_value="SELF_REFERENCE",
                    derived_id_value=original_id,
                )

            with self.assertRaises(sqlite3.IntegrityError):
                insert_job(
                    original_id_value=str(uuid4()),
                    profile_id_value="UNKNOWN_ORIGINAL",
                    derived_id_value=str(uuid4()),
                )

            with self.assertRaises(sqlite3.IntegrityError):
                insert_job(
                    profile_id_value="INVALID_STATE",
                    status_value="PROCESSING",
                    attempt_count_value=1,
                    derived_id_value=str(uuid4()),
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


    def test_initialize_migrates_legacy_media_assets_without_losing_data(self):
        """Add the storage key to a legacy table without losing its rows."""
        with tempfile.TemporaryDirectory() as directory:
            legacy_path = Path(directory) / "legacy.sqlite3"

            with closing(sqlite3.connect(legacy_path)) as connection:
                connection.execute(
                    """
                    CREATE TABLE media_assets (
                        id TEXT PRIMARY KEY,
                        provenance TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO media_assets (id, provenance, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (
                        "legacy-asset",
                        "SPECTATOR_UPLOAD",
                        "2030-01-01T12:00:00+00:00",
                    ),
                )
                connection.commit()

            legacy_database = SQLiteDatabase(legacy_path)
            legacy_database.initialize()

            with closing(legacy_database.connect()) as connection:
                columns = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA table_info(media_assets)"
                    )
                }
                asset = connection.execute(
                    "SELECT * FROM media_assets WHERE id = ?",
                    ("legacy-asset",),
                ).fetchone()
                indexes = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA index_list(media_assets)"
                    )
                }

        self.assertIn("storage_key", columns)
        self.assertIsNotNone(asset)
        self.assertEqual(asset["provenance"], "SPECTATOR_UPLOAD")
        self.assertIsNone(asset["storage_key"])
        self.assertIn("uq_media_assets_storage_key", indexes)

    def test_media_asset_storage_key_is_unique_but_nullable(self):
        """Allow null keys while rejecting duplicate physical references."""
        first_id = str(uuid4())
        second_id = str(uuid4())

        with closing(self.database.connect()) as connection:
            for asset_id in (first_id, second_id):
                connection.execute(
                    """
                    INSERT INTO media_assets (
                        id, provenance, created_at, storage_key
                    )
                    VALUES (?, ?, ?, NULL)
                    """,
                    (
                        asset_id,
                        "NORMALIZED_OUTPUT",
                        "2030-01-01T12:00:00+00:00",
                    ),
                )

            connection.execute(
                "UPDATE media_assets SET storage_key = ? WHERE id = ?",
                ("attempt-storage-key", first_id),
            )

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE media_assets SET storage_key = ? WHERE id = ?",
                    ("attempt-storage-key", second_id),
                )

            second_key = connection.execute(
                "SELECT storage_key FROM media_assets WHERE id = ?",
                (second_id,),
            ).fetchone()["storage_key"]

        self.assertIsNone(second_key)

if __name__ == "__main__":
    unittest.main()
