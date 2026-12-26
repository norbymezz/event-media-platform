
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

    def test_participation_with_table_reference(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            created_at=self.timestamp,
            table_reference="Mesa 12",
        )

        self.assert_contract_valid(
            "participation.schema.json",
            participation_to_dict(entity),
        )

    def test_participation_with_null_table_reference(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            created_at=self.timestamp,
        )

        self.assert_contract_valid(
            "participation.schema.json",
            participation_to_dict(entity),
        )

    def test_authorization_granted(self):
        entity = Authorization(
            id=uuid4(),
            participation_id=uuid4(),
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
            recorded_at=self.timestamp,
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


if __name__ == "__main__":
    unittest.main()
