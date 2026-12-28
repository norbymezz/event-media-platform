import unittest
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.application.media_delivery_service import (
    MediaDeliveryNotFound,
    MediaDeliveryService,
)
from event_media_platform.domain.entities import MediaAsset, Participation


class FakeParticipationRepository:
    def __init__(self, participation=None):
        self.items = {}
        if participation is not None:
            self.items[participation.id] = participation

    def get(self, participation_id):
        return self.items.get(participation_id)


class FakeAuthorizationService:
    def __init__(self, granted=True):
        self.granted = granted
        self.calls = []

    def is_granted(self, participation_id, purpose):
        self.calls.append((participation_id, purpose))
        return self.granted


class FakeMediaAssetRepository:
    def __init__(self):
        self.items = {}

    def get(self, media_asset_id):
        return self.items.get(media_asset_id)


class FakeParticipationMediaRepository:
    def __init__(self):
        self.items = {}

    def list_media_asset_ids(self, participation_id):
        return self.items.get(participation_id, [])


class FakeMediaStorage:
    def __init__(self):
        self.items = {}
        self.retrieve_calls = []

    def retrieve(self, media_asset_id):
        self.retrieve_calls.append(media_asset_id)
        return self.items.get(media_asset_id)


class MediaDeliveryServiceTests(unittest.TestCase):
    def setUp(self):
        self.participation = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-test",
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
        )
        self.media_asset = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=datetime.now(timezone.utc),
        )
        self.content = b"original video content"

        self.participations = FakeParticipationRepository(
            self.participation
        )
        self.authorizations = FakeAuthorizationService()
        self.media_assets = FakeMediaAssetRepository()
        self.media_assets.items[self.media_asset.id] = self.media_asset

        self.participation_media = FakeParticipationMediaRepository()
        self.participation_media.items[self.participation.id] = [
            self.media_asset.id
        ]

        self.storage = FakeMediaStorage()
        self.storage.items[self.media_asset.id] = self.content

        self.service = MediaDeliveryService(
            participations=self.participations,
            authorizations=self.authorizations,
            media_assets=self.media_assets,
            participation_media=self.participation_media,
            storage=self.storage,
        )

    def test_retrieves_associated_original_with_individual_consent(self):
        content = self.service.retrieve(
            self.participation.id,
            self.media_asset.id,
        )

        self.assertEqual(content, self.content)
        self.assertEqual(
            self.authorizations.calls,
            [(self.participation.id, "INDIVIDUAL_DELIVERY")],
        )
        self.assertEqual(
            self.storage.retrieve_calls,
            [self.media_asset.id],
        )

    def test_rejects_nonexistent_participation(self):
        with self.assertRaises(MediaDeliveryNotFound):
            self.service.retrieve(uuid4(), self.media_asset.id)

        self.assertEqual(self.storage.retrieve_calls, [])

    def test_rejects_non_current_participation(self):
        self.participation = replace(
            self.participation,
            is_current=False,
            superseded_by=uuid4(),
        )
        self.participations.items[self.participation.id] = self.participation

        with self.assertRaises(PermissionError):
            self.service.retrieve(
                self.participation.id,
                self.media_asset.id,
            )

        self.assertEqual(self.storage.retrieve_calls, [])

    def test_rejects_without_individual_delivery_consent(self):
        self.authorizations.granted = False

        with self.assertRaises(PermissionError):
            self.service.retrieve(
                self.participation.id,
                self.media_asset.id,
            )

        self.assertEqual(self.storage.retrieve_calls, [])

    def test_rejects_asset_not_associated_with_participation(self):
        self.participation_media.items[self.participation.id] = []

        with self.assertRaises(MediaDeliveryNotFound):
            self.service.retrieve(
                self.participation.id,
                self.media_asset.id,
            )

        self.assertEqual(self.storage.retrieve_calls, [])

    def test_rejects_missing_asset_metadata(self):
        self.media_assets.items.clear()

        with self.assertRaises(MediaDeliveryNotFound):
            self.service.retrieve(
                self.participation.id,
                self.media_asset.id,
            )

        self.assertEqual(self.storage.retrieve_calls, [])

    def test_rejects_missing_stored_content(self):
        self.storage.items.clear()

        with self.assertRaises(MediaDeliveryNotFound):
            self.service.retrieve(
                self.participation.id,
                self.media_asset.id,
            )

    def test_does_not_require_technical_metadata(self):
        self.assertIsNone(self.media_asset.technical_metadata)

        content = self.service.retrieve(
            self.participation.id,
            self.media_asset.id,
        )

        self.assertEqual(content, self.content)


if __name__ == "__main__":
    unittest.main()