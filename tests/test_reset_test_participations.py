import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.storage.local_file_media_storage import (
    LocalFileMediaStorage,
)
from event_media_platform.tools.reset_test_participations import (
    ResetSafetyError,
    build_reset_plan,
    execute_reset,
)


class ResetTestParticipationsTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = SQLiteDatabase(self.root / "test.sqlite3")
        self.database.initialize()
        self.storage = LocalFileMediaStorage(self.root / "media")

        self.function_id = uuid4()
        self.other_function_id = uuid4()

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                INSERT INTO functions (
                    id, show_script_id, scheduled_at, created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    str(self.function_id),
                    "script-test",
                    "2030-01-01T20:00:00+00:00",
                    "2030-01-01T00:00:00+00:00",
                ),
            )
            connection.execute(
                """
                INSERT INTO functions (
                    id, show_script_id, scheduled_at, created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    str(self.other_function_id),
                    "script-other",
                    "2030-01-02T20:00:00+00:00",
                    "2030-01-02T00:00:00+00:00",
                ),
            )

            for function_id in (
                self.function_id,
                self.other_function_id,
            ):
                connection.execute(
                    """
                    INSERT INTO function_tables (
                        function_id, table_reference
                    )
                    VALUES (?, ?)
                    """,
                    (str(function_id), "Mesa 1"),
                )

    def tearDown(self):
        self.temp_dir.cleanup()

    def add_participation(self, function_id, participation_id=None):
        participation_id = participation_id or uuid4()

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                INSERT INTO participations (
                    id, function_id, browser_reference,
                    table_reference, created_at, is_current,
                    superseded_by
                )
                VALUES (?, ?, ?, ?, ?, 1, NULL)
                """,
                (
                    str(participation_id),
                    str(function_id),
                    f"browser-{participation_id}",
                    "Mesa 1",
                    "2030-01-01T00:00:00+00:00",
                ),
            )

        return participation_id

    def add_asset(self, participation_id, asset_id=None):
        asset_id = asset_id or uuid4()

        self.storage.store(asset_id, b"test-media")

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                INSERT INTO media_assets (
                    id, provenance, created_at, storage_key
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    str(asset_id),
                    "SPECTATOR_UPLOAD",
                    "2030-01-01T00:00:00+00:00",
                    str(asset_id),
                ),
            )
            connection.execute(
                """
                INSERT INTO participation_media_assets (
                    participation_id, media_asset_id
                )
                VALUES (?, ?)
                """,
                (str(participation_id), str(asset_id)),
            )

        return asset_id

    def test_preview_does_not_modify_database_or_storage(self):
        participation_id = self.add_participation(self.function_id)
        asset_id = self.add_asset(participation_id)

        plan = build_reset_plan(self.database, self.function_id)

        self.assertEqual(plan.participation_count, 1)
        self.assertEqual(plan.asset_count, 1)
        self.assertEqual(plan.file_count, 1)
        self.assertIsNotNone(self.storage.retrieve(asset_id))

        with closing(self.database.connect()) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM participations"
            ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_reset_removes_target_participation_and_asset(self):
        participation_id = self.add_participation(self.function_id)
        asset_id = self.add_asset(participation_id)

        plan, pending = execute_reset(
            self.database,
            self.storage,
            self.function_id,
        )

        self.assertEqual(plan.participation_count, 1)
        self.assertEqual(plan.asset_count, 1)
        self.assertEqual(pending, ())
        self.assertIsNone(self.storage.retrieve(asset_id))

        with closing(self.database.connect()) as connection:
            participation_count = connection.execute(
                "SELECT COUNT(*) FROM participations"
            ).fetchone()[0]
            asset_count = connection.execute(
                "SELECT COUNT(*) FROM media_assets"
            ).fetchone()[0]
            function_count = connection.execute(
                "SELECT COUNT(*) FROM functions"
            ).fetchone()[0]

        self.assertEqual(participation_count, 0)
        self.assertEqual(asset_count, 0)
        self.assertEqual(function_count, 2)

    def test_reset_preserves_other_function_data(self):
        target_participation = self.add_participation(self.function_id)
        other_participation = self.add_participation(
            self.other_function_id
        )

        self.add_asset(target_participation)
        other_asset = self.add_asset(other_participation)

        execute_reset(
            self.database,
            self.storage,
            self.function_id,
        )

        with closing(self.database.connect()) as connection:
            remaining = connection.execute(
                """
                SELECT id
                FROM participations
                """
            ).fetchall()

        self.assertEqual(
            [row["id"] for row in remaining],
            [str(other_participation)],
        )
        self.assertIsNotNone(self.storage.retrieve(other_asset))

    def test_reset_aborts_when_asset_is_shared(self):
        target_participation = self.add_participation(self.function_id)
        other_participation = self.add_participation(
            self.other_function_id
        )

        asset_id = self.add_asset(target_participation)

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                INSERT INTO participation_media_assets (
                    participation_id, media_asset_id
                )
                VALUES (?, ?)
                """,
                (str(other_participation), str(asset_id)),
            )

        with self.assertRaises(ResetSafetyError):
            execute_reset(
                self.database,
                self.storage,
                self.function_id,
            )

        self.assertIsNotNone(self.storage.retrieve(asset_id))

        with closing(self.database.connect()) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM participations"
            ).fetchone()[0]

        self.assertEqual(count, 2)

    def test_reset_aborts_when_normalization_job_is_processing(self):
        participation_id = self.add_participation(self.function_id)
        original_id = self.add_asset(participation_id)
        derived_id = uuid4()

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                INSERT INTO media_assets (
                    id, provenance, created_at, storage_key
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    str(derived_id),
                    "NORMALIZED",
                    "2030-01-01T00:00:00+00:00",
                    str(derived_id),
                ),
            )
            connection.execute(
                """
                INSERT INTO media_normalization_jobs (
                    id, original_media_asset_id, profile_id,
                    profile_version, derived_media_asset_id,
                    status, attempt_count, created_at, updated_at,
                    started_at, lease_token, lease_expires_at
                )
                VALUES (?, ?, ?, ?, ?, 'PROCESSING', 1, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    str(original_id),
                    "test-profile",
                    "1",
                    str(derived_id),
                    "2030-01-01T00:00:00+00:00",
                    "2030-01-01T00:00:00+00:00",
                    "2030-01-01T00:00:00+00:00",
                    str(uuid4()),
                    "2030-01-01T01:00:00+00:00",
                ),
            )

        with self.assertRaises(ResetSafetyError):
            build_reset_plan(self.database, self.function_id)

    def test_physical_delete_failure_is_reported_after_commit(self):
        participation_id = self.add_participation(self.function_id)
        asset_id = self.add_asset(participation_id)

        with patch.object(
            LocalFileMediaStorage,
            "delete_by_key",
            side_effect=PermissionError("locked"),
        ):
            plan, pending = execute_reset(
                self.database,
                self.storage,
                self.function_id,
            )

        self.assertEqual(plan.asset_count, 1)
        self.assertEqual(pending, (str(asset_id),))

        with closing(self.database.connect()) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM participations"
            ).fetchone()[0]

        self.assertEqual(count, 0)
        self.assertIsNotNone(self.storage.retrieve(asset_id))


if __name__ == "__main__":
    unittest.main()
