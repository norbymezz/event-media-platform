import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    MediaAsset,
    MediaTechnicalMetadata,
    VideoStreamMetadata,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_media_asset_repository import (
    SQLiteMediaAssetRepository,
)


class SQLiteMediaAssetRepositoryTests(unittest.TestCase):
    """Tests for SQLite persistence of media assets and derivations."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()
        self.repository = SQLiteMediaAssetRepository(self.database)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_asset(
        self,
        *,
        asset_id=None,
        derived_from=(),
        technical_metadata=None,
        provenance="spectator_upload",
    ) -> MediaAsset:
        return MediaAsset(
            id=asset_id or uuid4(),
            provenance=provenance,
            created_at=datetime(2026, 12, 27, 15, 30, tzinfo=timezone.utc),
            derived_from=tuple(derived_from),
            technical_metadata=technical_metadata,
        )

    def make_technical_metadata(self) -> MediaTechnicalMetadata:
        """Build representative video and audio technical metadata."""
        return MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
            ),
            audio=AudioStreamMetadata(
                codec="aac",
                sample_rate_hz=48000,
            ),
        )

    def test_add_and_get_asset_without_technical_metadata(self) -> None:
        asset = self.make_asset()

        self.repository.add(asset)

        self.assertEqual(self.repository.get(asset.id), asset)

    def test_roundtrip_preserves_video_and_audio_metadata(self) -> None:
        asset = self.make_asset(
            technical_metadata=self.make_technical_metadata()
        )

        self.repository.add(asset)

        self.assertEqual(self.repository.get(asset.id), asset)

    def test_roundtrip_preserves_derivation_order(self) -> None:
        first_source = self.make_asset()
        second_source = self.make_asset()
        derived_asset = self.make_asset(
            derived_from=(second_source.id, first_source.id)
        )

        self.repository.add(first_source)
        self.repository.add(second_source)
        self.repository.add(derived_asset)

        retrieved = self.repository.get(derived_asset.id)

        self.assertIsNotNone(retrieved)
        self.assertEqual(
            retrieved.derived_from,
            (second_source.id, first_source.id),
        )

    def test_get_unknown_asset_returns_none(self) -> None:
        self.assertIsNone(self.repository.get(uuid4()))

    def test_delete_removes_asset_and_its_derivation_relations(self) -> None:
        source = self.make_asset()
        derived = self.make_asset(derived_from=(source.id,))

        self.repository.add(source)
        self.repository.add(derived)

        self.repository.delete(derived.id)

        self.assertIsNone(self.repository.get(derived.id))

        with closing(self.database.connect()) as connection:
            relation_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM media_asset_derivations
                WHERE media_asset_id = ?
                """,
                (str(derived.id),),
            ).fetchone()[0]

        self.assertEqual(relation_count, 0)

    def test_add_with_unknown_source_rolls_back_asset_insertion(self) -> None:
        asset = self.make_asset(derived_from=(uuid4(),))

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.add(asset)

        self.assertIsNone(self.repository.get(asset.id))

    def test_delete_source_with_derived_asset_is_rejected(self) -> None:
        source = self.make_asset()
        derived = self.make_asset(derived_from=(source.id,))

        self.repository.add(source)
        self.repository.add(derived)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.delete(source.id)

        self.assertIsNotNone(self.repository.get(source.id))
        self.assertIsNotNone(self.repository.get(derived.id))

    def test_duplicate_id_does_not_replace_existing_asset(self) -> None:
        asset_id = uuid4()
        original = self.make_asset(
            asset_id=asset_id,
            provenance="original_upload",
        )
        duplicate = self.make_asset(
            asset_id=asset_id,
            provenance="replacement_upload",
        )

        self.repository.add(original)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.add(duplicate)

        self.assertEqual(self.repository.get(asset_id), original)

    def test_add_rejects_invalid_entity_type(self) -> None:
        with self.assertRaises(TypeError):
            self.repository.add("not a media asset")

    def test_get_rejects_invalid_identifier_type(self) -> None:
        with self.assertRaises(TypeError):
            self.repository.get("not-a-uuid")

    def test_get_storage_key_returns_none_for_missing_or_unassigned_assets(self) -> None:
        asset = self.make_asset()
        self.repository.add(asset)

        self.assertIsNone(self.repository.get_storage_key(asset.id))
        self.assertIsNone(self.repository.get_storage_key(uuid4()))

    def test_get_storage_key_returns_persisted_storage_reference(self) -> None:
        asset = self.make_asset()
        storage_key = "attempt-storage-key"
        self.repository.add(asset)

        with closing(self.database.connect()) as connection:
            connection.execute(
                "UPDATE media_assets SET storage_key = ? WHERE id = ?",
                (storage_key, str(asset.id)),
            )

        self.assertEqual(
            self.repository.get_storage_key(asset.id),
            storage_key,
        )

    def test_get_storage_key_rejects_invalid_identifier_type(self) -> None:
        with self.assertRaises(TypeError):
            self.repository.get_storage_key("not-a-uuid")

    def test_delete_rejects_invalid_identifier_type(self) -> None:
        with self.assertRaises(TypeError):
            self.repository.delete("not-a-uuid")


if __name__ == "__main__":
    unittest.main()
