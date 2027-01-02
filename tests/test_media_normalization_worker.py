
import unittest
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from event_media_platform.application.media_normalization_worker import (
    MediaNormalizationWorker,
    MediaNormalizationWorkerStatus,
)
from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    MediaAsset,
    MediaNormalizationAttempt,
    MediaNormalizationAttemptStatus,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    MediaNormalizationResult,
    MediaTechnicalMetadata,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationExecutionResult,
    NormalizationExecutionStatus,
    NormalizationJobClaim,
    NormalizationProfile,
    NormalizationResult,
    NormalizationValidationReport,
    VideoStreamMetadata,
)


class TestMediaNormalizationWorker(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
        self.lease_duration = timedelta(minutes=10)

        self.job_id = uuid4()
        self.original_asset_id = uuid4()
        self.derived_asset_id = uuid4()
        self.lease_token = uuid4()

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

        self.output_metadata = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="h264",
                width=1280,
                height=720,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
                pixel_format="yuv420p",
                bit_depth=8,
            ),
            audio=AudioStreamMetadata(
                codec="aac",
                sample_rate_hz=48000,
            ),
        )

        self.source_metadata = MediaTechnicalMetadata(
            container="mov",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="hevc",
                width=1920,
                height=1080,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
                pixel_format="yuv420p",
                bit_depth=8,
            ),
            audio=AudioStreamMetadata(
                codec="pcm_s16le",
                sample_rate_hz=44100,
            ),
        )

        self.normalization_result = NormalizationResult(
            source_metadata=self.source_metadata,
            output_metadata=self.output_metadata,
        )

        self.compliant_report = NormalizationValidationReport(
            profile_id=self.profile.profile_id,
            profile_version=self.profile.version,
            checks=(
                NormalizationCheck(
                    criterion_id="container",
                    status=NormalizationCheckStatus.PASS,
                    expected="mp4",
                    observed="mp4",
                ),
            ),
        )

        self.non_compliant_report = NormalizationValidationReport(
            profile_id=self.profile.profile_id,
            profile_version=self.profile.version,
            checks=(
                NormalizationCheck(
                    criterion_id="container",
                    status=NormalizationCheckStatus.FAIL,
                    expected="mp4",
                    observed="avi",
                    reason="El contenedor no coincide con el perfil.",
                ),
            ),
        )

        self.job = MediaNormalizationJob(
            id=self.job_id,
            original_media_asset_id=self.original_asset_id,
            profile_id=self.profile.profile_id,
            profile_version=self.profile.version,
            derived_media_asset_id=self.derived_asset_id,
            status=MediaNormalizationJobStatus.PROCESSING,
            attempt_count=1,
            created_at=self.now,
            updated_at=self.now,
            started_at=self.now,
            lease_token=self.lease_token,
            lease_expires_at=self.now + self.lease_duration,
        )

        self.attempt = MediaNormalizationAttempt(
            id=uuid4(),
            job_id=self.job_id,
            attempt_number=1,
            lease_token=self.lease_token,
            started_at=self.now,
            lease_expires_at=self.now + self.lease_duration,
            status=MediaNormalizationAttemptStatus.PROCESSING,
        )

        self.claim = NormalizationJobClaim(
            job=self.job,
            attempt=self.attempt,
        )

        self.jobs = Mock()
        self.jobs.claim.return_value = self.claim
        self.jobs.complete.return_value = True
        self.jobs.fail.return_value = True

        self.profiles = Mock()
        self.profiles.get.return_value = self.profile

        self.source = BytesIO(b"original-video-content")

        self.storage = Mock()
        self.storage.open_read.return_value = self.source

        self.receipt = SimpleNamespace(
            storage_key="attempts/job-attempt.mp4",
            size_bytes=1234,
            sha256="a" * 64,
        )

        def store_attempt(job_id, lease_token, source):
            content = source.read()
            self.assertEqual(content, b"normalized-video-content")
            return self.receipt

        self.storage.store_attempt.side_effect = store_attempt

        self.normalization = Mock()
        self.normalization.normalize.side_effect = (
            self.successful_normalization
        )

        self.worker = MediaNormalizationWorker(
            self.jobs,
            self.profiles,
            self.storage,
            self.normalization,
            lease_duration=self.lease_duration,
            clock=lambda: self.now,
            token_factory=lambda: self.lease_token,
        )

    def successful_normalization(
        self,
        source,
        destination,
        profile,
    ):
        destination.write(b"normalized-video-content")

        return MediaNormalizationResult(
            execution=NormalizationExecutionResult(
                status=NormalizationExecutionStatus.COMPLETED,
                normalization_result=self.normalization_result,
            ),
            validation_report=self.compliant_report,
        )

    def test_returns_not_claimed_when_job_cannot_be_claimed(self):
        self.jobs.claim.return_value = None

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.NOT_CLAIMED,
        )
        self.assertIsNone(result.attempt_number)
        self.profiles.get.assert_not_called()
        self.storage.open_read.assert_not_called()
        self.jobs.complete.assert_not_called()
        self.jobs.fail.assert_not_called()

    def test_completes_successful_normalization(self):
        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.COMPLETED,
        )
        self.assertEqual(result.attempt_number, 1)
        self.assertIs(result.validation_report, self.compliant_report)

        self.jobs.claim.assert_called_once_with(
            self.job_id,
            self.lease_token,
            self.now,
            self.now + self.lease_duration,
        )

        self.profiles.get.assert_called_once_with(
            self.profile.profile_id,
            self.profile.version,
        )

        self.normalization.normalize.assert_called_once()
        self.storage.store_attempt.assert_called_once()
        self.jobs.complete.assert_called_once()
        self.jobs.fail.assert_not_called()
        self.storage.delete_by_key.assert_not_called()

        derived_asset = self.jobs.complete.call_args.args[2]

        self.assertIsInstance(derived_asset, MediaAsset)
        self.assertEqual(derived_asset.id, self.derived_asset_id)
        self.assertEqual(
            derived_asset.derived_from,
            (self.original_asset_id,),
        )
        self.assertEqual(
            derived_asset.normalization_profile_id,
            self.profile.profile_id,
        )
        self.assertEqual(
            derived_asset.normalization_profile_version,
            self.profile.version,
        )

        self.assertTrue(self.source.closed)

    def test_completes_non_compliant_result_without_converting_it_to_failure(
        self,
    ):
        def normalize_non_compliant(source, destination, profile):
            destination.write(b"normalized-video-content")

            return MediaNormalizationResult(
                execution=NormalizationExecutionResult(
                    status=NormalizationExecutionStatus.COMPLETED,
                    normalization_result=self.normalization_result,
                ),
                validation_report=self.non_compliant_report,
            )

        self.normalization.normalize.side_effect = normalize_non_compliant

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.COMPLETED,
        )
        self.assertIs(
            result.validation_report,
            self.non_compliant_report,
        )

        self.jobs.complete.assert_called_once()
        self.assertIs(
            self.jobs.complete.call_args.args[3],
            self.non_compliant_report,
        )
        self.jobs.fail.assert_not_called()
        self.storage.delete_by_key.assert_not_called()

    def test_fails_when_profile_does_not_exist(self):
        self.profiles.get.return_value = None

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )
        self.assertIn("perfil", result.failure_reason)

        self.storage.open_read.assert_not_called()
        self.storage.store_attempt.assert_not_called()
        self.jobs.complete.assert_not_called()
        self.jobs.fail.assert_called_once()
        self.storage.delete_by_key.assert_not_called()

    def test_fails_when_original_asset_is_missing(self):
        self.storage.open_read.return_value = None

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )
        self.assertIn("original", result.failure_reason)

        self.normalization.normalize.assert_not_called()
        self.storage.store_attempt.assert_not_called()
        self.jobs.complete.assert_not_called()
        self.jobs.fail.assert_called_once()

    def test_fails_when_normalization_execution_fails(self):
        self.normalization.normalize.side_effect = None
        self.normalization.normalize.return_value = (
            MediaNormalizationResult(
                execution=NormalizationExecutionResult(
                    status=NormalizationExecutionStatus.FAILED,
                    failure_reason="FFmpeg terminó con error.",
                ),
            )
        )

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )
        self.assertIn("FFmpeg", result.failure_reason)

        self.storage.store_attempt.assert_not_called()
        self.jobs.complete.assert_not_called()
        self.jobs.fail.assert_called_once()
        self.storage.delete_by_key.assert_not_called()

    def test_fails_and_records_exception_from_normalization(self):
        self.normalization.normalize.side_effect = RuntimeError(
            "Error técnico de prueba."
        )

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )
        self.assertIn("Error técnico de prueba", result.failure_reason)

        self.storage.store_attempt.assert_not_called()
        self.jobs.complete.assert_not_called()
        self.jobs.fail.assert_called_once()

    def test_cleans_attempt_file_when_lease_is_lost(self):
        self.jobs.complete.return_value = False

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.LEASE_LOST,
        )
        self.assertIn("lease", result.failure_reason)

        self.storage.store_attempt.assert_called_once()
        self.jobs.complete.assert_called_once()
        self.jobs.fail.assert_not_called()
        self.storage.delete_by_key.assert_called_once_with(
            self.receipt.storage_key
        )

    def test_returns_lease_lost_when_failure_cannot_be_recorded(self):
        self.profiles.get.return_value = None
        self.jobs.fail.return_value = False

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.LEASE_LOST,
        )
        self.assertIsNotNone(result.failure_reason)
        self.jobs.fail.assert_called_once()

    def test_cleans_attempt_file_when_completion_raises(self):
        self.jobs.complete.side_effect = RuntimeError(
            "Error de persistencia."
        )

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )
        self.assertIn("Error de persistencia", result.failure_reason)

        self.storage.delete_by_key.assert_called_once_with(
            self.receipt.storage_key
        )
        self.jobs.fail.assert_called_once()

    def test_preserves_lease_lost_when_attempt_cleanup_raises(self):
        self.jobs.complete.return_value = False
        self.storage.delete_by_key.side_effect = RuntimeError(
            "No se pudo eliminar el archivo."
        )

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.LEASE_LOST,
        )
        self.assertIn("lease", result.failure_reason)
        self.assertIn(
            "No se pudo eliminar el archivo",
            result.failure_reason,
        )

        self.storage.delete_by_key.assert_called_once_with(
            self.receipt.storage_key
        )
        self.jobs.fail.assert_not_called()

    def test_preserves_completion_and_cleanup_errors(self):
        self.jobs.complete.side_effect = RuntimeError(
            "Error de persistencia."
        )
        self.storage.delete_by_key.side_effect = RuntimeError(
            "Error al eliminar el archivo."
        )

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )
        self.assertIn("Error de persistencia", result.failure_reason)
        self.assertIn(
            "Error al eliminar el archivo",
            result.failure_reason,
        )

        self.storage.delete_by_key.assert_called_once_with(
            self.receipt.storage_key
        )
        self.jobs.fail.assert_called_once()

        failure_reason = self.jobs.fail.call_args.args[2]

        self.assertIn("Error de persistencia", failure_reason)
        self.assertIn(
            "Error al eliminar el archivo",
            failure_reason,
        )

    def test_cleans_attempt_file_when_clock_fails_before_completion(self):
        clock = Mock(
            side_effect=[
                self.now,
                RuntimeError("Error del reloj."),
                self.now,
            ]
        )
        self.worker._clock = clock

        result = self.worker.run(self.job_id)

        self.assertEqual(
            result.status,
            MediaNormalizationWorkerStatus.FAILED,
        )
        self.assertIn("Error del reloj", result.failure_reason)

        self.storage.store_attempt.assert_called_once()
        self.jobs.complete.assert_not_called()
        self.storage.delete_by_key.assert_called_once_with(
            self.receipt.storage_key
        )
        self.jobs.fail.assert_called_once()

        self.assertEqual(clock.call_count, 3)
        self.assertEqual(
            self.jobs.fail.call_args.args[3],
            self.now,
        )

    def test_propagates_exception_when_failure_cannot_be_recorded(self):
        self.profiles.get.return_value = None
        self.jobs.fail.side_effect = RuntimeError(
            "Error al persistir el fallo."
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Error al persistir el fallo",
        ):
            self.worker.run(self.job_id)

        self.jobs.fail.assert_called_once()
        self.jobs.complete.assert_not_called()
        self.storage.delete_by_key.assert_not_called()


if __name__ == "__main__":
    unittest.main()
