
import hashlib
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path
from uuid import uuid4

from event_media_platform.application.media_ingestion_service import (
    MediaIngestionService,
)
from event_media_platform.application.media_normalization_service import (
    MediaNormalizationService,
)
from event_media_platform.application.media_normalization_worker import (
    MediaNormalizationWorker,
    MediaNormalizationWorkerStatus,
)
from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    MediaAsset,
    MediaNormalizationAttemptStatus,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    MediaTechnicalMetadata,
    NormalizationExecutionResult,
    NormalizationExecutionStatus,
    NormalizationProfile,
    NormalizationResult,
    NormalizationValidationStatus,
    Participation,
    VideoStreamMetadata,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_authorization_repository import (
    SQLiteAuthorizationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_function_repository import (
    SQLiteFunctionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_ingestion_repository import (
    SQLiteMediaIngestionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_media_repository import (
    SQLiteParticipationMediaRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_repository import (
    SQLiteParticipationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_asset_repository import (
    SQLiteMediaAssetRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_normalization_attempt_repository import (
    SQLiteMediaNormalizationAttemptRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_normalization_job_repository import (
    SQLiteMediaNormalizationJobRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_normalization_profile_repository import (
    SQLiteNormalizationProfileRepository,
)
from event_media_platform.infrastructure.storage.local_file_media_storage import (
    LocalFileMediaStorage,
)


class DeterministicMediaNormalizer:
    """Simula una transformación conservando el contrato técnico."""

    def __init__(
        self,
        source_metadata: MediaTechnicalMetadata,
        output_metadata: MediaTechnicalMetadata,
        output_content: bytes,
    ) -> None:
        self.source_metadata = source_metadata
        self.output_metadata = output_metadata
        self.output_content = output_content
        self.failure_reason = None
        self.on_normalize = None

    def normalize(self, source, destination, profile):
        source.read()

        if self.on_normalize is not None:
            self.on_normalize()

        if self.failure_reason is not None:
            return NormalizationExecutionResult(
                status=NormalizationExecutionStatus.FAILED,
                failure_reason=self.failure_reason,
            )

        destination.write(self.output_content)

        return NormalizationExecutionResult(
            status=NormalizationExecutionStatus.COMPLETED,
            normalization_result=NormalizationResult(
                source_metadata=self.source_metadata,
                output_metadata=self.output_metadata,
            ),
        )


class AcceptingMediaContentValidator:
    """Validador determinista para las pruebas de integración."""

    def validate_stream(self, source) -> None:
        source.read()


class MediaNormalizationWorkerIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)

        self.database = SQLiteDatabase(root / "test.sqlite3")
        self.database.initialize()

        self.assets = SQLiteMediaAssetRepository(self.database)
        self.jobs = SQLiteMediaNormalizationJobRepository(self.database)
        self.attempts = SQLiteMediaNormalizationAttemptRepository(
            self.database
        )
        self.profiles = SQLiteNormalizationProfileRepository(
            self.database
        )
        self.storage = LocalFileMediaStorage(root / "media")

        self.now = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)

        self.profile = NormalizationProfile(
            profile_id="CANONICAL_VIDEO",
            version="1.0",
            container="mp4",
            video_codec="h264",
            pixel_format="yuv420p",
            bit_depth=8,
            max_width=1920,
            max_height=1080,
            max_frame_rate=Fraction(30, 1),
            audio_codec="aac",
            audio_sample_rate_hz=48000,
        )
        self.profiles.create_if_absent(self.profile)

        self.source_metadata = MediaTechnicalMetadata(
            container="mov",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="hevc",
                width=1920,
                height=1080,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
                pixel_format="yuv420p",
                bit_depth=8,
                sample_aspect_ratio_numerator=1,
                sample_aspect_ratio_denominator=1,
            ),
            audio=AudioStreamMetadata(
                codec="pcm_s16le",
                sample_rate_hz=44100,
            ),
        )

        self.output_metadata = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="h264",
                width=1280,
                height=720,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
                pixel_format="yuv420p",
                bit_depth=8,
                sample_aspect_ratio_numerator=1,
                sample_aspect_ratio_denominator=1,
            ),
            audio=AudioStreamMetadata(
                codec="aac",
                sample_rate_hz=48000,
            ),
        )

        self.original_content = b"original-video-content"
        self.derived_content = b"normalized-video-content"

        self.original_asset = MediaAsset(
            id=uuid4(),
            provenance="spectator_upload",
            created_at=self.now,
        )
        self.assets.add(self.original_asset)
        self.storage.store(
            self.original_asset.id,
            self.original_content,
        )

        self.job = MediaNormalizationJob(
            id=uuid4(),
            original_media_asset_id=self.original_asset.id,
            profile_id=self.profile.profile_id,
            profile_version=self.profile.version,
            derived_media_asset_id=uuid4(),
            status=MediaNormalizationJobStatus.PENDING,
            attempt_count=0,
            created_at=self.now,
            updated_at=self.now,
        )
        self.jobs.create_if_absent(self.job)

        self.normalizer = DeterministicMediaNormalizer(
            self.source_metadata,
            self.output_metadata,
            self.derived_content,
        )
        service = MediaNormalizationService(self.normalizer)

        self.lease_token = uuid4()

        self.worker = MediaNormalizationWorker(
            self.jobs,
            self.profiles,
            self.storage,
            service,
            lease_duration=timedelta(minutes=10),
            clock=lambda: self.now,
            token_factory=lambda: self.lease_token,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_worker_completes_job_using_real_sqlite_and_file_storage(
        self,
    ) -> None:
        result = self.worker.run(self.job.id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.COMPLETED,
        )
        self.assertEqual(result.attempt_number, 1)
        self.assertIsNotNone(result.validation_report)

        persisted_job = self.jobs.get(self.job.id)

        self.assertEqual(
            persisted_job.status,
            MediaNormalizationJobStatus.COMPLETED,
        )
        self.assertEqual(persisted_job.attempt_count, 1)
        self.assertIsNone(persisted_job.lease_token)
        self.assertIsNone(persisted_job.lease_expires_at)
        self.assertEqual(
            persisted_job.validation_report,
            result.validation_report,
        )

        derived_asset = self.assets.get(
            self.job.derived_media_asset_id
        )

        self.assertIsNotNone(derived_asset)
        self.assertEqual(
            derived_asset.derived_from,
            (self.original_asset.id,),
        )
        self.assertEqual(
            derived_asset.technical_metadata,
            self.output_metadata,
        )
        self.assertEqual(
            derived_asset.normalization_profile_id,
            self.profile.profile_id,
        )
        self.assertEqual(
            derived_asset.normalization_profile_version,
            self.profile.version,
        )

        storage_key = self.assets.get_storage_key(
            self.job.derived_media_asset_id
        )
        self.assertIsNotNone(storage_key)

        stored_content = self.storage.retrieve_by_key(storage_key)

        self.assertEqual(stored_content, self.derived_content)

        expected_hash = hashlib.sha256(
            self.derived_content
        ).hexdigest()

        attempts = self.attempts.get_by_job(self.job.id)

        self.assertEqual(len(attempts), 1)

        attempt = attempts[0]

        self.assertEqual(attempt.attempt_number, 1)
        self.assertEqual(attempt.lease_token, self.lease_token)
        self.assertEqual(
            attempt.status,
            MediaNormalizationAttemptStatus.COMPLETED,
        )
        self.assertIsNotNone(attempt.finished_at)
        self.assertEqual(attempt.storage_key, storage_key)
        self.assertEqual(
            attempt.size_bytes,
            len(self.derived_content),
        )
        self.assertEqual(attempt.sha256, expected_hash)
        self.assertEqual(
            attempt.validation_report,
            result.validation_report,
        )

        self.assertEqual(
            self.storage.retrieve(self.original_asset.id),
            self.original_content,
        )

    def test_worker_retries_failed_job_and_completes_second_attempt(
        self,
    ) -> None:
        first_token = self.lease_token
        failure_reason = "Simulated normalization failure"

        self.normalizer.failure_reason = failure_reason

        first_result = self.worker.run(self.job.id)

        self.assertEqual(
            first_result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )

        failed_job = self.jobs.get(self.job.id)

        self.assertEqual(
            failed_job.status,
            MediaNormalizationJobStatus.FAILED,
        )
        self.assertEqual(failed_job.attempt_count, 1)
        self.assertEqual(failed_job.failure_reason, failure_reason)
        self.assertIsNone(failed_job.lease_token)

        first_attempt = self.attempts.get_by_job(self.job.id)[0]

        self.assertEqual(
            first_attempt.status,
            MediaNormalizationAttemptStatus.FAILED,
        )
        self.assertEqual(first_attempt.lease_token, first_token)
        self.assertEqual(
            first_attempt.failure_reason,
            failure_reason,
        )

        self.normalizer.failure_reason = None
        self.lease_token = uuid4()
        second_token = self.lease_token

        second_result = self.worker.run(self.job.id)

        self.assertEqual(
            second_result.status,
            MediaNormalizationWorkerStatus.COMPLETED,
        )
        self.assertEqual(second_result.attempt_number, 2)

        completed_job = self.jobs.get(self.job.id)

        self.assertEqual(
            completed_job.status,
            MediaNormalizationJobStatus.COMPLETED,
        )
        self.assertEqual(completed_job.attempt_count, 2)
        self.assertIsNone(completed_job.failure_reason)

        attempts = self.attempts.get_by_job(self.job.id)

        self.assertEqual(len(attempts), 2)
        self.assertEqual(
            tuple(item.attempt_number for item in attempts),
            (1, 2),
        )
        self.assertEqual(
            tuple(item.status for item in attempts),
            (
                MediaNormalizationAttemptStatus.FAILED,
                MediaNormalizationAttemptStatus.COMPLETED,
            ),
        )
        self.assertEqual(attempts[0].lease_token, first_token)
        self.assertEqual(attempts[1].lease_token, second_token)

        derived_asset = self.assets.get(
            self.job.derived_media_asset_id
        )
        self.assertIsNotNone(derived_asset)

        storage_key = self.assets.get_storage_key(
            self.job.derived_media_asset_id
        )
        self.assertEqual(
            self.storage.retrieve_by_key(storage_key),
            self.derived_content,
        )

        self.assertEqual(
            self.storage.retrieve(self.original_asset.id),
            self.original_content,
        )

    def test_worker_does_not_complete_job_after_lease_expires(
        self,
    ) -> None:
        initial_time = self.now

        def expire_lease_during_normalization():
            self.now = initial_time + timedelta(minutes=11)

        self.normalizer.on_normalize = expire_lease_during_normalization

        result = self.worker.run(self.job.id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.LEASE_LOST,
        )

        persisted_job = self.jobs.get(self.job.id)

        self.assertEqual(
            persisted_job.status,
            MediaNormalizationJobStatus.PROCESSING,
        )
        self.assertEqual(persisted_job.attempt_count, 1)
        self.assertEqual(persisted_job.lease_token, self.lease_token)

        self.assertIsNone(
            self.assets.get(self.job.derived_media_asset_id)
        )
        self.assertIsNone(
            self.assets.get_storage_key(
                self.job.derived_media_asset_id
            )
        )

        attempts = self.attempts.get_by_job(self.job.id)

        self.assertEqual(len(attempts), 1)
        self.assertEqual(
            attempts[0].status,
            MediaNormalizationAttemptStatus.PROCESSING,
        )

        self.assertEqual(
            self.storage.retrieve(self.original_asset.id),
            self.original_content,
        )

    def test_worker_persists_non_compliant_result_without_failing_job(
        self,
    ) -> None:
        non_compliant_video = replace(
            self.output_metadata.video,
            codec="hevc",
        )
        self.normalizer.output_metadata = replace(
            self.output_metadata,
            video=non_compliant_video,
        )

        result = self.worker.run(self.job.id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.COMPLETED,
        )
        self.assertIsNotNone(result.validation_report)
        self.assertEqual(
            result.validation_report.status,
            NormalizationValidationStatus.NON_COMPLIANT,
        )

        persisted_job = self.jobs.get(self.job.id)

        self.assertEqual(
            persisted_job.status,
            MediaNormalizationJobStatus.COMPLETED,
        )
        self.assertEqual(
            persisted_job.validation_report.status,
            NormalizationValidationStatus.NON_COMPLIANT,
        )
        self.assertIsNone(persisted_job.failure_reason)

        derived_asset = self.assets.get(
            self.job.derived_media_asset_id
        )

        self.assertIsNotNone(derived_asset)
        self.assertEqual(
            derived_asset.technical_metadata.video.codec,
            "hevc",
        )

        storage_key = self.assets.get_storage_key(
            self.job.derived_media_asset_id
        )
        self.assertIsNotNone(storage_key)
        self.assertEqual(
            self.storage.retrieve_by_key(storage_key),
            self.derived_content,
        )

        attempts = self.attempts.get_by_job(self.job.id)

        self.assertEqual(len(attempts), 1)
        self.assertEqual(
            attempts[0].status,
            MediaNormalizationAttemptStatus.COMPLETED,
        )
        self.assertEqual(
            attempts[0].validation_report.status,
            NormalizationValidationStatus.NON_COMPLIANT,
        )

    def test_ingested_media_is_normalized_by_worker_end_to_end(
        self,
    ) -> None:
        function_id = uuid4()
        function_repository = SQLiteFunctionRepository(self.database)

        function_repository.provision(
            function_id=function_id,
            show_script_id=str(uuid4()),
            scheduled_at=datetime(
                2030, 1, 1, 20, 0, tzinfo=timezone.utc
            ),
            table_references=("Mesa 1",),
        )

        participation = Participation(
            id=uuid4(),
            function_id=function_id,
            browser_reference="integration-browser",
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
        )

        participation_repository = SQLiteParticipationRepository(
            self.database
        )
        self.assertTrue(
            participation_repository.create_if_absent(participation)
        )

        authorization_repository = SQLiteAuthorizationRepository(
            self.database
        )
        authorization_repository.record(
            participation_id=participation.id,
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
            recorded_at=datetime.now(timezone.utc),
        )

        participation_media_repository = (
            SQLiteParticipationMediaRepository(self.database)
        )

        ingestion_repository = SQLiteMediaIngestionRepository(
            self.database
        )
        ingestion_service = MediaIngestionService(
            ingestion_repository=ingestion_repository,
            validator=AcceptingMediaContentValidator(),
            storage=self.storage,
            normalization_profile=self.profile,
        )

        ingested_asset = ingestion_service.ingest(
            participation.id,
            self.original_content,
        )

        # La ingesta debe persistir el original y su asociación.
        persisted_original = self.assets.get(ingested_asset.id)

        self.assertIsNotNone(persisted_original)
        self.assertEqual(
            persisted_original.provenance,
            "SPECTATOR_UPLOAD",
        )
        self.assertEqual(
            self.storage.retrieve(ingested_asset.id),
            self.original_content,
        )
        self.assertEqual(
            participation_media_repository.list_media_asset_ids(
                participation.id
            ),
            [ingested_asset.id],
        )

        # El job debe existir en SQLite antes de ejecutar el worker.
        pending_job = self.jobs.get_by_identity(
            ingested_asset.id,
            self.profile.profile_id,
            self.profile.version,
        )

        self.assertIsNotNone(pending_job)
        self.assertEqual(
            pending_job.original_media_asset_id,
            ingested_asset.id,
        )
        self.assertEqual(
            pending_job.status,
            MediaNormalizationJobStatus.PENDING,
        )
        self.assertEqual(pending_job.attempt_count, 0)
        self.assertEqual(
            pending_job.profile_id,
            self.profile.profile_id,
        )
        self.assertEqual(
            pending_job.profile_version,
            self.profile.version,
        )

        # El worker utiliza un reloj posterior al de creación del job.
        self.now = datetime.now(timezone.utc)

        result = self.worker.run(pending_job.id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.COMPLETED,
        )
        self.assertEqual(result.attempt_number, 1)

        completed_job = self.jobs.get(pending_job.id)

        self.assertIsNotNone(completed_job)
        self.assertEqual(
            completed_job.status,
            MediaNormalizationJobStatus.COMPLETED,
        )
        self.assertEqual(completed_job.attempt_count, 1)
        self.assertIsNone(completed_job.lease_token)
        self.assertIsNotNone(completed_job.validation_report)

        # El derivado debe quedar persistido con su relación de origen.
        derived_asset = self.assets.get(
            pending_job.derived_media_asset_id
        )

        self.assertIsNotNone(derived_asset)
        self.assertEqual(
            derived_asset.derived_from,
            (ingested_asset.id,),
        )
        self.assertEqual(
            derived_asset.technical_metadata,
            self.output_metadata,
        )
        self.assertEqual(
            derived_asset.normalization_profile_id,
            self.profile.profile_id,
        )
        self.assertEqual(
            derived_asset.normalization_profile_version,
            self.profile.version,
        )

        storage_key = self.assets.get_storage_key(
            derived_asset.id
        )

        self.assertIsNotNone(storage_key)
        self.assertEqual(
            self.storage.retrieve_by_key(storage_key),
            self.derived_content,
        )

        # La normalización no debe modificar ni eliminar el original.
        self.assertEqual(
            self.storage.retrieve(ingested_asset.id),
            self.original_content,
        )

        attempts = self.attempts.get_by_job(pending_job.id)

        self.assertEqual(len(attempts), 1)
        self.assertEqual(
            attempts[0].status,
            MediaNormalizationAttemptStatus.COMPLETED,
        )
        self.assertEqual(attempts[0].attempt_number, 1)
        self.assertEqual(
            attempts[0].lease_token,
            self.lease_token,
        )


if __name__ == "__main__":
    unittest.main()
