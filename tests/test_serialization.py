
import json
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.domain.entities import (
    Authorization,
    MediaAsset,
    Participation,
)
from event_media_platform.infrastructure.serialization import (
    authorization_from_dict,
    authorization_to_dict,
    media_asset_from_dict,
    media_asset_to_dict,
    participation_from_dict,
    participation_to_dict,
)


class TestSerialization(unittest.TestCase):
    def setUp(self):
        self.timestamp = datetime(
            2026, 12, 25, 18, 30, tzinfo=timezone.utc
        )

    def assert_json_round_trip(self, entity, to_dict, from_dict):
        serialized = to_dict(entity)

        # Verifica que la representación sea JSON válido.
        encoded = json.dumps(serialized)
        decoded = json.loads(encoded)

        restored = from_dict(decoded)

        self.assertEqual(restored, entity)

    def test_participation_round_trip(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            created_at=self.timestamp,
            table_reference="Mesa 12",
        )

        self.assert_json_round_trip(
            entity, participation_to_dict, participation_from_dict
        )

    def test_participation_with_null_table_reference(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            created_at=self.timestamp,
        )

        serialized = participation_to_dict(entity)

        self.assertIsNone(serialized["table_reference"])
        self.assertEqual(
            participation_from_dict(serialized),
            entity,
        )

    def test_authorization_round_trip(self):
        entity = Authorization(
            id=uuid4(),
            participation_id=uuid4(),
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
            recorded_at=self.timestamp,
        )

        self.assert_json_round_trip(
            entity, authorization_to_dict, authorization_from_dict
        )

    def test_media_asset_round_trip(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="VIDEO_COMPOSITION",
            created_at=self.timestamp,
            derived_from=(uuid4(), uuid4()),
        )

        self.assert_json_round_trip(
            entity, media_asset_to_dict, media_asset_from_dict
        )

    def test_media_asset_without_sources(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=self.timestamp,
        )

        serialized = media_asset_to_dict(entity)

        self.assertEqual(serialized["derived_from"], [])
        self.assertEqual(media_asset_from_dict(serialized), entity)

    def test_serialized_values_use_json_types(self):
        participation = Participation(
            id=uuid4(),
            function_id=uuid4(),
            created_at=self.timestamp,
        )

        serialized = participation_to_dict(participation)

        self.assertIsInstance(serialized["id"], str)
        self.assertIsInstance(serialized["function_id"], str)
        self.assertIsInstance(serialized["created_at"], str)


if __name__ == "__main__":
    unittest.main()
