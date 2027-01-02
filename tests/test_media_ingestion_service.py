
import unittest
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4
from fractions import Fraction

from event_media_platform.application.media_ingestion_errors import (
    MediaIngestionConflict,
)
from event_media_platform.application.media_ingestion_service import (
    MediaIngestionError,
    MediaIngestionService,
)
from event_media_platform.domain.entities import (
    MediaNormalizationJobStatus,
    NormalizationProfile,
)


class FakeMediaIngestionRepository:
    """Simula las operaciones atómicas de reserva y confirmación."""

    def __init__(self):
        self.reservations = {}
        self.assets = {}
        self.normalization_jobs = {}
        self.calls = []
        self.reserve_error = None
        self.complete_error = None
        self.release_error = None

    def reserve(
        self,
        participation_id,
        reservation_token,
        created_at,
        expires_at,
    ):
        self.calls.append(
            ("reserve", participation_id, reservation_token)
        )

        if self.reserve_error:
            raise self.reserve_error

        self.reservations[participation_id] = reservation_token

    def complete(
        self,
        participation_id,
        reservation_token,
        media_asset,
        normalization_job,
        storage_key,
        completed_at,
    ):
        self.calls.append(
            (
                "complete",
                participation_id,
                reservation_token,
                media_asset.id,
                normalization_job,
                storage_key,
            )
        )

        if self.complete_error:
            raise self.complete_error

        if self.reservations.get(participation_id) != reservation_token:
            raise MediaIngestionConflict("Reservation mismatch")

        self.assets[media_asset.id] = media_asset
        self.normalization_jobs[normalization_job.id] = normalization_job
        del self.reservations[participation_id]

    def release(self, participation_id, reservation_token):
        self.calls.append(
            ("release", participation_id, reservation_token)
        )

        if self.release_error:
            raise self.release_error

        if self.reservations.get(participation_id) == reservation_token:
            del self.reservations[participation_id]


class FakeMediaContentValidator:
    """Registra el contenido validado y permite simular errores."""

    def __init__(self, error=None):
        self.error = error
        self.validated_content = []

    def validate_stream(self, source):
        content = source.read()
        self.validated_content.append(content)

        if self.error:
            raise self.error


class FakeMediaStorage:
    """Almacenamiento en memoria con fallos configurables."""

    def __init__(self, store_error=None, delete_error=None):
        self.items = {}
        self.store_error = store_error
        self.delete_error = delete_error
        self.store_error_after_write = False
        self.deleted = []

    def store_stream(self, media_asset_id, source):
        if self.store_error and not self.store_error_after_write:
            raise self.store_error

        content = source.read()
        self.items[media_asset_id] = content

        if self.store_error:
            raise self.store_error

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


class MediaIngestionServiceTests(unittest.TestCase):
    def setUp(self):
        self.participation_id = uuid4()
        self.content = b"original video content"

        self.repository = FakeMediaIngestionRepository()
        self.validator = FakeMediaContentValidator()
        self.storage = FakeMediaStorage()

        self.normalization_profile = NormalizationProfile(
            profile_id="TEST_VIDEO",
            version="1.0",
            container="mp4",
            video_codec="h264",
            pixel_format="yuv420p",
            bit_depth=8,
            max_width=1920,
            max_height=1080,
            max_frame_rate=Fraction(30, 1),
        )

        self.service = MediaIngestionService(
            ingestion_repository=self.repository,
            validator=self.validator,
            storage=self.storage,
            normalization_profile=self.normalization_profile,
        )

    def test_ingests_and_confirms_original_video(self):
        media_asset = self.service.ingest(
            self.participation_id,
            self.content,
        )

        self.assertEqual(media_asset.provenance, "SPECTATOR_UPLOAD")
        self.assertEqual(media_asset.derived_from, ())
        self.assertEqual(
            self.storage.retrieve(media_asset.id),
            self.content,
        )
        self.assertEqual(
            self.repository.assets[media_asset.id],
            media_asset,
        )
        self.assertNotIn(
            self.participation_id,
            self.repository.reservations,
        )
        self.assertEqual(
            self.validator.validated_content,
            [self.content],
        )

        reserve_call, complete_call = self.repository.calls

        self.assertEqual(reserve_call[0], "reserve")
        self.assertEqual(complete_call[0], "complete")
        self.assertEqual(complete_call[3], media_asset.id)
        self.assertEqual(complete_call[5], str(media_asset.id))

        normalization_job = complete_call[4]

        self.assertEqual(
            self.repository.normalization_jobs[normalization_job.id],
            normalization_job,
        )
        self.assertEqual(
            normalization_job.original_media_asset_id,
            media_asset.id,
        )
        self.assertEqual(
            normalization_job.profile_id,
            self.normalization_profile.profile_id,
        )
        self.assertEqual(
            normalization_job.profile_version,
            self.normalization_profile.version,
        )
        self.assertEqual(
            normalization_job.status,
            MediaNormalizationJobStatus.PENDING,
        )
        self.assertEqual(normalization_job.attempt_count, 0)
        self.assertEqual(
            normalization_job.created_at,
            normalization_job.updated_at,
        )
        self.assertIsNone(normalization_job.started_at)
        self.assertIsNone(normalization_job.finished_at)

    def test_ingests_repositionable_stream(self):
        source = BytesIO(self.content)
        source.seek(5)

        media_asset = self.service.ingest_stream(
            self.participation_id,
            source,
        )

        self.assertEqual(
            self.storage.retrieve(media_asset.id),
            self.content,
        )
        self.assertEqual(
            self.validator.validated_content,
            [self.content],
        )

    def test_rejects_non_seekable_stream_before_reserving(self):
        class NonSeekableStream:
            def read(self, size=-1):
                return b"video"

        with self.assertRaisesRegex(ValueError, "seekable"):
            self.service.ingest_stream(
                self.participation_id,
                NonSeekableStream(),
            )

        self.assertEqual(self.repository.calls, [])
        self.assertEqual(self.validator.validated_content, [])
        self.assertEqual(self.storage.items, {})

    def test_rejects_non_bytes_content(self):
        with self.assertRaises(TypeError):
            self.service.ingest(
                self.participation_id,
                "not bytes",
            )

        self.assertEqual(self.repository.calls, [])

    def test_reservation_conflict_prevents_processing(self):
        self.repository.reserve_error = MediaIngestionConflict(
            "Reservation occupied"
        )

        with self.assertRaises(MediaIngestionConflict):
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        self.assertEqual(self.validator.validated_content, [])
        self.assertEqual(self.storage.items, {})
        self.assertEqual(
            [call[0] for call in self.repository.calls],
            ["reserve"],
        )

    def test_releases_reservation_when_video_validation_fails(self):
        self.validator.error = ValueError("Invalid video")

        with self.assertRaisesRegex(ValueError, "Invalid video"):
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        self.assertEqual(self.storage.items, {})
        self.assertEqual(
            [call[0] for call in self.repository.calls],
            ["reserve", "release"],
        )
        self.assertEqual(self.repository.reservations, {})

    def test_wraps_storage_failure_and_releases_reservation(self):
        self.storage.store_error = OSError("Storage failure")

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        error = context.exception

        self.assertIsInstance(error.cause, OSError)
        self.assertEqual(error.compensation_errors, ())
        self.assertEqual(len(self.storage.deleted), 1)
        self.assertEqual(self.repository.reservations, {})
        self.assertEqual(
            [call[0] for call in self.repository.calls],
            ["reserve", "release"],
        )

    def test_removes_partial_storage_when_store_fails_after_write(self):
        self.storage.store_error = OSError("Partial storage failure")
        self.storage.store_error_after_write = True

        with self.assertRaises(MediaIngestionError):
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        self.assertEqual(self.storage.items, {})
        self.assertEqual(len(self.storage.deleted), 1)
        self.assertEqual(self.repository.reservations, {})

    def test_compensates_when_atomic_completion_fails(self):
        self.repository.complete_error = RuntimeError(
            "Database failure"
        )

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        error = context.exception

        self.assertIsInstance(error.cause, RuntimeError)
        self.assertEqual(error.compensation_errors, ())
        self.assertEqual(self.storage.items, {})
        self.assertEqual(self.repository.assets, {})
        self.assertEqual(self.repository.reservations, {})
        self.assertEqual(len(self.storage.deleted), 1)
        self.assertEqual(
            [call[0] for call in self.repository.calls],
            ["reserve", "complete", "release"],
        )

    def test_conflict_during_completion_is_propagated(self):
        self.repository.complete_error = MediaIngestionConflict(
            "Authorization revoked"
        )

        with self.assertRaises(MediaIngestionConflict):
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        self.assertEqual(self.storage.items, {})
        self.assertEqual(self.repository.assets, {})
        self.assertEqual(self.repository.reservations, {})
        self.assertEqual(len(self.storage.deleted), 1)
        self.assertEqual(
            [call[0] for call in self.repository.calls],
            ["reserve", "complete", "release"],
        )

    def test_compensation_attempts_release_when_storage_deletion_fails(self):
        self.repository.complete_error = RuntimeError(
            "Database failure"
        )
        self.storage.delete_error = OSError("Storage cleanup failure")

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        error = context.exception

        self.assertIsInstance(error.cause, RuntimeError)
        self.assertEqual(len(error.compensation_errors), 1)
        self.assertIsInstance(error.compensation_errors[0], OSError)

        self.assertEqual(
            [call[0] for call in self.repository.calls],
            ["reserve", "complete", "release"],
        )
        self.assertEqual(self.repository.reservations, {})

    def test_records_multiple_compensation_failures(self):
        self.repository.complete_error = RuntimeError(
            "Database failure"
        )
        self.storage.delete_error = OSError("Storage cleanup failure")
        self.repository.release_error = OSError("Reservation cleanup failure")

        with self.assertRaises(MediaIngestionError) as context:
            self.service.ingest(
                self.participation_id,
                self.content,
            )

        error = context.exception

        self.assertIsInstance(error.cause, RuntimeError)
        self.assertEqual(len(error.compensation_errors), 2)
        self.assertIsInstance(error.compensation_errors[0], OSError)
        self.assertIsInstance(error.compensation_errors[1], OSError)

        self.assertEqual(
            [call[0] for call in self.repository.calls],
            ["reserve", "complete", "release"],
        )


if __name__ == "__main__":
    unittest.main()
