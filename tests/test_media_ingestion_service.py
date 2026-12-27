
import unittest
from io import BytesIO
from types import SimpleNamespace
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.application.media_ingestion_service import (
    MediaIngestionError,
    MediaIngestionService,
)
from event_media_platform.domain.entities import Participation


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


class FakeMediaContentValidator:
    def __init__(self, error=None):
        self.error = error
        self.validated_content = []

    def validate(self, content):
        self.validated_content.append(content)
        if self.error:
            raise self.error

    def validate_stream(self, source):
        self.validate(source.read())


class FakeMediaStorage:
    def __init__(self, store_error=None, delete_error=None):
        self.items = {}
        self.store_error = store_error
        self.delete_error = delete_error
        self.deleted = []

    def store(self, media_asset_id, content):
        if self.store_error and not getattr(self, "store_error_after_write", False):
            raise self.store_error

        self.items[media_asset_id] = content

        if self.store_error:
            raise self.store_error

    def store_stream(self, media_asset_id, source):
        content = source.read()
        self.store(media_asset_id, content)
        import hashlib
        return SimpleNamespace(
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )

    def retrieve(self, media_asset_id):
        return self.items.get(media_asset_id)

    def delete(self, media_asset_id):
        self.deleted.append(media_asset_id)
        if self.delete_error:
            raise self.delete_error
        self.items.pop(media_asset_id, None)


class FakeMediaAssetRepository:
    def __init__(self, add_error=None, delete_error=None):
        self.items = {}
        self.add_error = add_error
        self.delete_error = delete_error
        self.deleted = []

    def add(self, media_asset):
        if self.add_error and not getattr(self, "add_error_after_write", False):
            raise self.add_error

        self.items[media_asset.id] = media_asset

        if self.add_error:
            raise self.add_error

    def get(self, media_asset_id):
        return self.items.get(media_asset_id)

    def delete(self, media_asset_id):
        self.deleted.append(media_asset_id)
        if self.delete_error:
            raise self.delete_error
        self.items.pop(media_asset_id, None)


class FakeParticipationMediaRepository:
    def __init__(self, associate_error=None, dissociate_error=None):
        self.items = set()
        self.associate_error = associate_error
        self.dissociate_error = dissociate_error
        self.dissociated = []

    def associate(self, participation_id, media_asset_id):
        if self.associate_error and not getattr(
            self, "associate_error_after_write", False
        ):
            raise self.associate_error

        self.items.add((participation_id, media_asset_id))

        if self.associate_error:
            raise self.associate_error

    def dissociate(self, participation_id, media_asset_id):
        self.dissociated.append((participation_id, media_asset_id))
        if self.dissociate_error:
            raise self.dissociate_error
        self.items.discard((participation_id, media_asset_id))


class MediaIngestionServiceTests(unittest.TestCase):
    def setUp(self):
        self.participation = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-test",
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
        )
        self.content = b"original video content"

        self.participations = FakeParticipationRepository(
            self.participation
        )
        self.authorizations = FakeAuthorizationService()
        self.validator = FakeMediaContentValidator()
        self.storage = FakeMediaStorage()
        self.media_assets = FakeMediaAssetRepository()
        self.participation_media = FakeParticipationMediaRepository()

        self.service = MediaIngestionService(
            self.participations,
            self.authorizations,
            self.validator,
            self.storage,
            self.media_assets,
            self.participation_media,
        )

    def test_ingests_and_associates_original_video(self):
        media_asset = self.service.ingest(
            self.participation.id,
            self.content,
        )

        self.assertEqual(media_asset.provenance, "SPECTATOR_UPLOAD")
        self.assertEqual(media_asset.derived_from, ())
        self.assertEqual(
            self.storage.retrieve(media_asset.id),
            self.content,
        )
        self.assertEqual(
            self.media_assets.get(media_asset.id),
            media_asset,
        )
        self.assertIn(
            (self.participation.id, media_asset.id),
            self.participation_media.items,
        )
        self.assertEqual(
            self.authorizations.calls,
            [(self.participation.id, "INDIVIDUAL_DELIVERY")],
        )
        self.assertEqual(self.validator.validated_content, [self.content])

    def test_ingests_repositionable_stream(self):
        source = BytesIO(self.content)
        source.seek(5)

        media_asset = self.service.ingest_stream(
            self.participation.id,
            source,
        )

        self.assertEqual(self.storage.retrieve(media_asset.id), self.content)
        self.assertEqual(self.validator.validated_content, [self.content])

    def test_rejects_non_seekable_stream_before_processing(self):
        class NonSeekableStream:
            def read(self, size=-1):
                return b"video"

        with self.assertRaisesRegex(ValueError, "seekable"):
            self.service.ingest_stream(
                self.participation.id,
                NonSeekableStream(),
            )

        self.assertEqual(self.validator.validated_content, [])
        self.assertEqual(self.storage.items, {})

    def test_rejects_nonexistent_participation(self):
        with self.assertRaisesRegex(
            ValueError,
            "Participation does not exist",
        ):
            self.service.ingest(uuid4(), self.content)

        self.assertEqual(self.validator.validated_content, [])
        self.assertEqual(self.storage.items, {})

    def test_rejects_without_individual_delivery_authorization(self):
        self.authorizations.granted = False

        with self.assertRaisesRegex(
            PermissionError,
            "Individual delivery is not authorized",
        ):
            self.service.ingest(
                self.participation.id,
                self.content,
            )

        self.assertEqual(self.validator.validated_content, [])
        self.assertEqual(self.storage.items, {})

    def test_rejects_invalid_video_before_storage(self):
        self.validator.error = ValueError("Invalid video")

        with self.assertRaisesRegex(ValueError, "Invalid video"):
            self.service.ingest(
                self.participation.id,
                self.content,
            )

        self.assertEqual(self.storage.items, {})
        self.assertEqual(self.media_assets.items, {})

    def test_compensates_when_storage_fails(self):
        self.storage.store_error = OSError("Storage failure")

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation.id,
                self.content,
            )

        error = context.exception
        self.assertIsInstance(error.cause, OSError)
        self.assertEqual(error.compensation_errors, ())
        self.assertEqual(len(self.storage.deleted), 1)
        self.assertEqual(self.media_assets.items, {})

    def test_removes_stored_file_when_asset_registration_fails(self):
        self.media_assets.add_error = RuntimeError("Registration failure")

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation.id,
                self.content,
            )

        error = context.exception
        self.assertIsInstance(error.cause, RuntimeError)
        self.assertEqual(error.compensation_errors, ())
        self.assertEqual(self.storage.items, {})
        self.assertEqual(len(self.storage.deleted), 1)

    def test_removes_asset_and_file_when_association_fails(self):
        self.participation_media.associate_error = RuntimeError(
            "Association failure"
        )

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation.id,
                self.content,
            )

        error = context.exception
        self.assertIsInstance(error.cause, RuntimeError)
        self.assertEqual(error.compensation_errors, ())
        self.assertEqual(self.participation_media.items, set())
        self.assertEqual(self.media_assets.items, {})
        self.assertEqual(self.storage.items, {})
        self.assertEqual(len(self.participation_media.dissociated), 1)
        self.assertEqual(len(self.media_assets.deleted), 1)
        self.assertEqual(len(self.storage.deleted), 1)

    def test_stops_compensation_when_asset_deletion_fails(self):
        self.participation_media.associate_error = RuntimeError(
            "Association failure"
        )
        self.media_assets.delete_error = OSError("Asset cleanup failure")
        self.storage.delete_error = OSError("Storage cleanup failure")

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation.id,
                self.content,
            )

        error = context.exception

        self.assertIsInstance(error.cause, RuntimeError)
        self.assertEqual(len(error.compensation_errors), 1)
        self.assertIsInstance(error.compensation_errors[0], OSError)

        self.assertEqual(self.participation_media.items, set())
        self.assertEqual(len(self.media_assets.items), 1)
        self.assertEqual(len(self.storage.items), 1)

        # No se intenta eliminar el archivo si no se pudo eliminar el registro.
        self.assertEqual(self.storage.deleted, [])

    def test_removes_partial_storage_when_store_fails_after_write(self):
        self.storage.store_error = OSError("Partial storage failure")
        self.storage.store_error_after_write = True

        with self.assertRaises(MediaIngestionError):
            self.service.ingest(self.participation.id, self.content)

        self.assertEqual(self.storage.items, {})
        self.assertEqual(len(self.storage.deleted), 1)
        self.assertEqual(self.media_assets.items, {})

    def test_removes_partial_registration_when_add_fails_after_write(self):
        self.media_assets.add_error = RuntimeError(
            "Partial registration failure"
        )
        self.media_assets.add_error_after_write = True

        with self.assertRaises(MediaIngestionError):
            self.service.ingest(self.participation.id, self.content)

        self.assertEqual(self.media_assets.items, {})
        self.assertEqual(self.storage.items, {})
        self.assertEqual(len(self.media_assets.deleted), 1)
        self.assertEqual(len(self.storage.deleted), 1)

    def test_removes_partial_association_when_associate_fails_after_write(self):
        self.participation_media.associate_error = RuntimeError(
            "Partial association failure"
        )
        self.participation_media.associate_error_after_write = True

        with self.assertRaises(MediaIngestionError):
            self.service.ingest(self.participation.id, self.content)

        self.assertEqual(self.participation_media.items, set())
        self.assertEqual(self.media_assets.items, {})
        self.assertEqual(self.storage.items, {})
        self.assertEqual(len(self.participation_media.dissociated), 1)
        self.assertEqual(len(self.media_assets.deleted), 1)
        self.assertEqual(len(self.storage.deleted), 1)

    def test_stops_compensation_when_dissociation_fails(self):
        self.participation_media.associate_error = RuntimeError(
            "Association failure"
        )
        self.participation_media.associate_error_after_write = True
        self.participation_media.dissociate_error = OSError(
            "Dissociation failure"
        )

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation.id,
                self.content,
            )

        error = context.exception

        self.assertEqual(len(error.compensation_errors), 1)
        self.assertIsInstance(error.compensation_errors[0], OSError)

        # Se conservan el registro y el archivo porque la asociación sigue vigente.
        self.assertEqual(len(self.participation_media.items), 1)
        self.assertEqual(len(self.media_assets.items), 1)
        self.assertEqual(len(self.storage.items), 1)

        self.assertEqual(self.media_assets.deleted, [])
        self.assertEqual(self.storage.deleted, [])


    def test_rejects_superseded_participation_before_processing(self):
        superseded = Participation(
            id=self.participation.id,
            function_id=self.participation.function_id,
            browser_reference=self.participation.browser_reference,
            table_reference=self.participation.table_reference,
            created_at=self.participation.created_at,
            is_current=False,
            superseded_by=uuid4(),
        )
        self.participations.items[superseded.id] = superseded

        with self.assertRaisesRegex(
            PermissionError,
            "Participation is not current",
        ):
            self.service.ingest(superseded.id, self.content)

        self.assertEqual(self.authorizations.calls, [])
        self.assertEqual(self.validator.validated_content, [])
        self.assertEqual(self.storage.items, {})
        self.assertEqual(self.media_assets.items, {})


if __name__ == "__main__":
    unittest.main()
