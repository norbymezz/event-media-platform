
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.domain.entities import MediaAsset


class TestMediaAsset(unittest.TestCase):
    def setUp(self):
        self.asset_id = uuid4()
        self.created_at = datetime.now(timezone.utc)

    def test_creates_valid_media_asset(self):
        source_id = uuid4()

        asset = MediaAsset(
            id=self.asset_id,
            provenance="SPECTATOR_UPLOAD",
            created_at=self.created_at,
            derived_from=(source_id,),
        )

        self.assertEqual(asset.id, self.asset_id)
        self.assertEqual(asset.provenance, "SPECTATOR_UPLOAD")
        self.assertEqual(asset.created_at, self.created_at)
        self.assertEqual(asset.derived_from, (source_id,))

    def test_derived_from_defaults_to_empty_tuple(self):
        asset = MediaAsset(
            id=self.asset_id,
            provenance="SPECTATOR_UPLOAD",
            created_at=self.created_at,
        )

        self.assertEqual(asset.derived_from, ())

    def test_allows_multiple_sources(self):
        source_ids = (uuid4(), uuid4())

        asset = MediaAsset(
            id=self.asset_id,
            provenance="VIDEO_COMPOSITION",
            created_at=self.created_at,
            derived_from=source_ids,
        )

        self.assertEqual(asset.derived_from, source_ids)

    def test_rejects_invalid_id(self):
        with self.assertRaises(TypeError):
            MediaAsset(
                id="invalid",
                provenance="SPECTATOR_UPLOAD",
                created_at=self.created_at,
            )

    def test_rejects_empty_provenance(self):
        with self.assertRaises(ValueError):
            MediaAsset(
                id=self.asset_id,
                provenance="   ",
                created_at=self.created_at,
            )

    def test_rejects_naive_datetime(self):
        with self.assertRaises(ValueError):
            MediaAsset(
                id=self.asset_id,
                provenance="SPECTATOR_UPLOAD",
                created_at=datetime.now(),
            )

    def test_rejects_non_tuple_derived_from(self):
        with self.assertRaises(TypeError):
            MediaAsset(
                id=self.asset_id,
                provenance="VIDEO_COMPOSITION",
                created_at=self.created_at,
                derived_from=[uuid4()],
            )

    def test_rejects_invalid_source_id(self):
        with self.assertRaises(TypeError):
            MediaAsset(
                id=self.asset_id,
                provenance="VIDEO_COMPOSITION",
                created_at=self.created_at,
                derived_from=("invalid",),
            )

    def test_rejects_duplicate_source_ids(self):
        source_id = uuid4()

        with self.assertRaises(ValueError):
            MediaAsset(
                id=self.asset_id,
                provenance="VIDEO_COMPOSITION",
                created_at=self.created_at,
                derived_from=(source_id, source_id),
            )

    def test_rejects_self_reference(self):
        with self.assertRaises(ValueError):
            MediaAsset(
                id=self.asset_id,
                provenance="VIDEO_COMPOSITION",
                created_at=self.created_at,
                derived_from=(self.asset_id,),
            )

    def test_is_immutable(self):
        asset = MediaAsset(
            id=self.asset_id,
            provenance="SPECTATOR_UPLOAD",
            created_at=self.created_at,
        )

        with self.assertRaises(AttributeError):
            asset.provenance = "VIDEO_COMPOSITION"


if __name__ == "__main__":
    unittest.main()
