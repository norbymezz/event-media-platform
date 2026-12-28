import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.domain.entities import MediaAsset
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_media_asset_repository import (
    SQLiteMediaAssetRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_media_repository import (
    SQLiteParticipationMediaRepository,
)


class SQLiteParticipationMediaRepositoryTests(unittest.TestCase):
    """Tests for SQLite participation-to-media-asset associations."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()

        self.repository = SQLiteParticipationMediaRepository(self.database)
        self.media_repository = SQLiteMediaAssetRepository(self.database)

        self.function_id = uuid4()
        self.participation_id = uuid4()

        self._create_participation(self.participation_id)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _create_participation(self, participation_id) -> None:
        """Insert the shared function and table, then create a participation."""
        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO functions (
                    id,
                    show_script_id,
                    scheduled_at,
                    created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    str(self.function_id),
                    str(uuid4()),
                    "2030-01-01T20:00:00+00:00",
                    "2030-01-01T12:00:00+00:00",
                ),
            )

            connection.execute(
                """
                INSERT OR IGNORE INTO function_tables (
                    function_id,
                    table_reference
                )
                VALUES (?, ?)
                """,
                (str(self.function_id), "Mesa 1"),
            )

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
                VALUES (?, ?, ?, ?, ?, 1, NULL)
                """,
                (
                    str(participation_id),
                    str(self.function_id),
                    f"browser-{participation_id}",
                    "Mesa 1",
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def _make_asset(self) -> MediaAsset:
        """Create and persist a media asset for association tests."""
        asset = MediaAsset(
            id=uuid4(),
            provenance="spectator_upload",
            created_at=datetime.now(timezone.utc),
        )
        self.media_repository.add(asset)
        return asset

    def _association_exists(
        self,
        participation_id,
        media_asset_id,
    ) -> bool:
        with closing(self.database.connect()) as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM participation_media_assets
                WHERE participation_id = ?
                  AND media_asset_id = ?
                """,
                (str(participation_id), str(media_asset_id)),
            ).fetchone()

        return row is not None

    def test_associate_existing_participation_and_asset(self) -> None:
        asset = self._make_asset()

        self.repository.associate(self.participation_id, asset.id)

        self.assertTrue(
            self._association_exists(self.participation_id, asset.id)
        )

    def test_associate_rejects_unknown_participation(self) -> None:
        asset = self._make_asset()
        unknown_participation_id = uuid4()

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.associate(
                unknown_participation_id,
                asset.id,
            )

        self.assertFalse(
            self._association_exists(
                unknown_participation_id,
                asset.id,
            )
        )

    def test_associate_rejects_unknown_media_asset(self) -> None:
        unknown_asset_id = uuid4()

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.associate(
                self.participation_id,
                unknown_asset_id,
            )

        self.assertFalse(
            self._association_exists(
                self.participation_id,
                unknown_asset_id,
            )
        )

    def test_duplicate_association_is_idempotent(self) -> None:
        asset = self._make_asset()

        self.repository.associate(self.participation_id, asset.id)
        self.repository.associate(self.participation_id, asset.id)

        with closing(self.database.connect()) as connection:
            count = connection.execute(
                """
                SELECT COUNT(*)
                FROM participation_media_assets
                WHERE participation_id = ?
                  AND media_asset_id = ?
                """,
                (str(self.participation_id), str(asset.id)),
            ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_asset_can_be_associated_with_multiple_participations(self) -> None:
        asset = self._make_asset()
        second_participation_id = uuid4()
        self._create_participation(second_participation_id)

        self.repository.associate(self.participation_id, asset.id)
        self.repository.associate(second_participation_id, asset.id)

        self.assertTrue(
            self._association_exists(self.participation_id, asset.id)
        )
        self.assertTrue(
            self._association_exists(second_participation_id, asset.id)
        )

    def test_participation_can_be_associated_with_multiple_assets(self) -> None:
        first_asset = self._make_asset()
        second_asset = self._make_asset()

        self.repository.associate(self.participation_id, first_asset.id)
        self.repository.associate(self.participation_id, second_asset.id)

        self.assertTrue(
            self._association_exists(self.participation_id, first_asset.id)
        )
        self.assertTrue(
            self._association_exists(self.participation_id, second_asset.id)
        )

    def test_dissociate_removes_existing_association(self) -> None:
        asset = self._make_asset()
        self.repository.associate(self.participation_id, asset.id)

        self.repository.dissociate(self.participation_id, asset.id)

        self.assertFalse(
            self._association_exists(self.participation_id, asset.id)
        )

    def test_dissociate_missing_association_is_harmless(self) -> None:
        asset = self._make_asset()

        self.repository.dissociate(self.participation_id, asset.id)

        self.assertFalse(
            self._association_exists(self.participation_id, asset.id)
        )

    def test_deleting_participation_cascades_association(self) -> None:
        asset = self._make_asset()
        self.repository.associate(self.participation_id, asset.id)

        with closing(self.database.connect()) as connection:
            connection.execute(
                "DELETE FROM participations WHERE id = ?",
                (str(self.participation_id),),
            )

        self.assertFalse(
            self._association_exists(self.participation_id, asset.id)
        )
        self.assertIsNotNone(self.media_repository.get(asset.id))

    def test_deleting_media_asset_cascades_association(self) -> None:
        asset = self._make_asset()
        self.repository.associate(self.participation_id, asset.id)

        self.media_repository.delete(asset.id)

        self.assertFalse(
            self._association_exists(self.participation_id, asset.id)
        )

    def test_associate_rejects_invalid_identifier_types(self) -> None:
        asset = self._make_asset()

        with self.assertRaises(TypeError):
            self.repository.associate("not-a-uuid", asset.id)

        with self.assertRaises(TypeError):
            self.repository.associate(self.participation_id, "not-a-uuid")

    def test_dissociate_rejects_invalid_identifier_types(self) -> None:
        asset = self._make_asset()

        with self.assertRaises(TypeError):
            self.repository.dissociate("not-a-uuid", asset.id)

        with self.assertRaises(TypeError):
            self.repository.dissociate(self.participation_id, "not-a-uuid")

    def test_list_media_asset_ids_returns_empty_list(self) -> None:
        self.assertEqual(
            self.repository.list_media_asset_ids(self.participation_id),
            [],
        )

    def test_list_media_asset_ids_returns_associations_in_stable_order(self) -> None:
        assets = [self._make_asset() for _ in range(3)]
        expected_ids = sorted((asset.id for asset in assets), key=str)
        for asset in assets:
            self.repository.associate(self.participation_id, asset.id)
        self.assertEqual(
            self.repository.list_media_asset_ids(self.participation_id),
            expected_ids,
        )

    def test_list_media_asset_ids_rejects_invalid_identifier_type(self) -> None:
        with self.assertRaises(TypeError):
            self.repository.list_media_asset_ids("not-a-uuid")


if __name__ == "__main__":
    unittest.main()