
import json
import unittest
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

from jsonschema import Draft202012Validator, FormatChecker

from event_media_platform.domain.entities import (
    Authorization,
    MediaAsset,
    Participation,
)
from event_media_platform.infrastructure.serialization import (
    authorization_to_dict,
    media_asset_to_dict,
    participation_to_dict,
)


SCHEMA_DIR = (
    Path(__file__).resolve().parent.parent
    / "contracts"
    / "json-schema"
)


class TestContractCompatibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.format_checker = FormatChecker()
        cls.validators = {}

        for filename in (
            "participation.schema.json",
            "authorization.schema.json",
            "media-asset.schema.json",
        ):
            schema = json.loads(
                (SCHEMA_DIR / filename).read_text(encoding="utf-8")
            )
            Draft202012Validator.check_schema(schema)

            cls.validators[filename] = Draft202012Validator(
                schema,
                format_checker=cls.format_checker,
            )

    def assert_contract_valid(self, filename, data):
        self.validators[filename].validate(data)

    def setUp(self):
        self.timestamp = datetime.now(timezone.utc)

    def test_current_participation_contract(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
        )

        self.assert_contract_valid(
            "participation.schema.json",
            participation_to_dict(entity),
        )

    def test_superseded_participation_contract(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
            is_current=False,
            superseded_by=uuid4(),
        )

        self.assert_contract_valid(
            "participation.schema.json",
            participation_to_dict(entity),
        )

    def test_current_participation_with_successor_is_invalid(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
        )

        data = participation_to_dict(entity)
        data["superseded_by"] = str(uuid4())

        self.assertFalse(
            self.validators["participation.schema.json"].is_valid(data)
        )

    def test_superseded_participation_without_successor_is_invalid(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
            is_current=False,
            superseded_by=uuid4(),
        )

        data = participation_to_dict(entity)
        data["superseded_by"] = None

        self.assertFalse(
            self.validators["participation.schema.json"].is_valid(data)
        )

    def test_participation_rejects_whitespace_only_references(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
        )

        data = participation_to_dict(entity)

        for field in ("browser_reference", "table_reference"):
            with self.subTest(field=field):
                invalid_data = dict(data)
                invalid_data[field] = "   "

                self.assertFalse(
                    self.validators["participation.schema.json"].is_valid(
                        invalid_data
                    )
                )

    def test_authorization_granted(self):
        entity = Authorization(
            id=uuid4(),
            participation_id=uuid4(),
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
            recorded_at=self.timestamp,
            decision_sequence=1,
        )

        self.assert_contract_valid(
            "authorization.schema.json",
            authorization_to_dict(entity),
        )

    def test_authorization_denied(self):
        entity = Authorization(
            id=uuid4(),
            participation_id=uuid4(),
            purpose="INDIVIDUAL_DELIVERY",
            granted=False,
            recorded_at=self.timestamp,
            decision_sequence=1,
        )

        self.assert_contract_valid(
            "authorization.schema.json",
            authorization_to_dict(entity),
        )

    def test_media_asset_without_sources(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=self.timestamp,
        )

        self.assert_contract_valid(
            "media-asset.schema.json",
            media_asset_to_dict(entity),
        )

    def test_normalized_media_asset_contract(self):
        data = self.build_media_asset_data_with_video_metadata()
        data["provenance"] = "NORMALIZED_VIDEO"
        data["normalization_profile_id"] = "standard-video"
        data["normalization_profile_version"] = "1.0"
        data["derived_from"] = [str(uuid4())]

        self.assert_contract_valid("media-asset.schema.json", data)

    def test_normalization_profile_id_without_version_is_invalid(self):
        data = self.build_media_asset_data_with_video_metadata()
        data["normalization_profile_id"] = "standard-video"
        data["derived_from"] = [str(uuid4())]

        self.assertFalse(
            self.validators["media-asset.schema.json"].is_valid(data)
        )

    def test_normalization_profile_version_without_id_is_invalid(self):
        data = self.build_media_asset_data_with_video_metadata()
        data["normalization_profile_version"] = "1.0"
        data["derived_from"] = [str(uuid4())]

        self.assertFalse(
            self.validators["media-asset.schema.json"].is_valid(data)
        )

    def test_normalized_media_asset_requires_technical_metadata(self):
        data = self.build_media_asset_data_with_video_metadata()
        data["normalization_profile_id"] = "standard-video"
        data["normalization_profile_version"] = "1.0"
        data["derived_from"] = [str(uuid4())]
        del data["technical_metadata"]

        self.assertFalse(
            self.validators["media-asset.schema.json"].is_valid(data)
        )

    def test_normalized_media_asset_requires_source_asset(self):
        data = self.build_media_asset_data_with_video_metadata()
        data["normalization_profile_id"] = "standard-video"
        data["normalization_profile_version"] = "1.0"
        data["derived_from"] = []

        self.assertFalse(
            self.validators["media-asset.schema.json"].is_valid(data)
        )

    def test_media_asset_with_sources(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="VIDEO_COMPOSITION",
            created_at=self.timestamp,
            derived_from=(uuid4(), uuid4()),
        )

        self.assert_contract_valid(
            "media-asset.schema.json",
            media_asset_to_dict(entity),
        )


    def build_media_asset_data_with_video_metadata(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=self.timestamp,
        )

        data = media_asset_to_dict(entity)
        data["technical_metadata"] = {
            "container": "mp4",
            "duration_seconds": 10.0,
            "video": {
                "codec": "h264",
                "width": 1920,
                "height": 1080,
                "frame_rate_numerator": 30,
                "frame_rate_denominator": 1,
                "pixel_format": "yuv420p",
                "bit_depth": 8,
                "display_rotation_degrees": 0,
                "sample_aspect_ratio_numerator": None,
                "sample_aspect_ratio_denominator": None,
            },
            "audio": None,
        }
        return data

    def test_video_metadata_without_sample_aspect_ratio(self):
        data = self.build_media_asset_data_with_video_metadata()
        video = data["technical_metadata"]["video"]
        del video["sample_aspect_ratio_numerator"]
        del video["sample_aspect_ratio_denominator"]

        self.assert_contract_valid("media-asset.schema.json", data)

    def test_video_metadata_with_null_sample_aspect_ratio(self):
        data = self.build_media_asset_data_with_video_metadata()

        self.assert_contract_valid("media-asset.schema.json", data)

    def test_video_metadata_with_sample_aspect_ratio(self):
        data = self.build_media_asset_data_with_video_metadata()
        video = data["technical_metadata"]["video"]
        video["sample_aspect_ratio_numerator"] = 16
        video["sample_aspect_ratio_denominator"] = 15

        self.assert_contract_valid("media-asset.schema.json", data)

    def test_video_metadata_rejects_only_sample_aspect_ratio_numerator(self):
        data = self.build_media_asset_data_with_video_metadata()
        video = data["technical_metadata"]["video"]
        video["sample_aspect_ratio_numerator"] = 16
        del video["sample_aspect_ratio_denominator"]

        self.assertFalse(
            self.validators["media-asset.schema.json"].is_valid(data)
        )

    def test_video_metadata_rejects_mixed_null_and_integer_sample_aspect_ratio(self):
        data = self.build_media_asset_data_with_video_metadata()
        video = data["technical_metadata"]["video"]
        video["sample_aspect_ratio_numerator"] = 16

        self.assertFalse(
            self.validators["media-asset.schema.json"].is_valid(data)
        )

    def test_video_metadata_rejects_non_positive_sample_aspect_ratio(self):
        data = self.build_media_asset_data_with_video_metadata()
        video = data["technical_metadata"]["video"]
        video["sample_aspect_ratio_numerator"] = 0
        video["sample_aspect_ratio_denominator"] = 15

        self.assertFalse(
            self.validators["media-asset.schema.json"].is_valid(data)
        )



if __name__ == "__main__":
    unittest.main()
