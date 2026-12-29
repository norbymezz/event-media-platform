import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from event_media_platform.domain.entities import (
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationValidationReport,
)


class TestMediaNormalizationJob(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.started_at = self.now + timedelta(seconds=1)
        self.finished_at = self.now + timedelta(seconds=3)

        self.original_id = uuid4()
        self.derived_id = uuid4()

        self.report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                NormalizationCheck(
                    criterion_id="container",
                    status=NormalizationCheckStatus.PASS,
                ),
            ),
        )

    def make_job(self, **overrides):
        values = {
            "id": uuid4(),
            "original_media_asset_id": self.original_id,
            "profile_id": "CANONICAL_VIDEO",
            "profile_version": "1.0",
            "derived_media_asset_id": self.derived_id,
            "status": MediaNormalizationJobStatus.PENDING,
            "attempt_count": 0,
            "created_at": self.now,
            "updated_at": self.now,
        }
        values.update(overrides)
        return MediaNormalizationJob(**values)

    def test_pending_job_is_valid(self):
        job = self.make_job()

        self.assertEqual(
            job.status,
            MediaNormalizationJobStatus.PENDING,
        )
        self.assertEqual(job.attempt_count, 0)
        self.assertIsNone(job.lease_token)

    def test_processing_job_requires_lease(self):
        token = uuid4()

        job = self.make_job(
            status=MediaNormalizationJobStatus.PROCESSING,
            attempt_count=1,
            started_at=self.started_at,
            updated_at=self.started_at,
            lease_token=token,
            lease_expires_at=self.started_at + timedelta(minutes=5),
        )

        self.assertEqual(job.lease_token, token)

    def test_processing_job_requires_expiration_after_start(self):
        with self.assertRaises(ValueError):
            self.make_job(
                status=MediaNormalizationJobStatus.PROCESSING,
                attempt_count=1,
                started_at=self.started_at,
                updated_at=self.started_at,
                lease_token=uuid4(),
                lease_expires_at=self.started_at,
            )

    def test_processing_updated_at_cannot_precede_start(self):
        with self.assertRaises(ValueError):
            self.make_job(
                status=MediaNormalizationJobStatus.PROCESSING,
                attempt_count=1,
                started_at=self.started_at,
                updated_at=self.now,
                lease_token=uuid4(),
                lease_expires_at=self.started_at + timedelta(minutes=5),
            )

    def test_processing_lease_must_expire_after_updated_at(self):
        with self.assertRaises(ValueError):
            self.make_job(
                status=MediaNormalizationJobStatus.PROCESSING,
                attempt_count=1,
                started_at=self.started_at,
                updated_at=self.started_at + timedelta(minutes=5),
                lease_token=uuid4(),
                lease_expires_at=self.started_at + timedelta(minutes=5),
            )

    def test_failed_job_requires_failure_reason(self):
        with self.assertRaises(ValueError):
            self.make_job(
                status=MediaNormalizationJobStatus.FAILED,
                attempt_count=1,
                started_at=self.started_at,
                finished_at=self.finished_at,
                updated_at=self.finished_at,
            )

    def test_failed_job_is_valid_with_failure_reason(self):
        job = self.make_job(
            status=MediaNormalizationJobStatus.FAILED,
            attempt_count=1,
            started_at=self.started_at,
            finished_at=self.finished_at,
            updated_at=self.finished_at,
            failure_reason="FFmpeg terminó con error",
        )

        self.assertEqual(
            job.status,
            MediaNormalizationJobStatus.FAILED,
        )

    def test_completed_job_requires_validation_report(self):
        with self.assertRaises(ValueError):
            self.make_job(
                status=MediaNormalizationJobStatus.COMPLETED,
                attempt_count=1,
                started_at=self.started_at,
                finished_at=self.finished_at,
                updated_at=self.finished_at,
            )

    def test_completed_job_accepts_non_compliant_report(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                NormalizationCheck(
                    criterion_id="container",
                    status=NormalizationCheckStatus.FAIL,
                    expected="mp4",
                    observed="avi",
                ),
            ),
        )

        job = self.make_job(
            status=MediaNormalizationJobStatus.COMPLETED,
            attempt_count=1,
            started_at=self.started_at,
            finished_at=self.finished_at,
            updated_at=self.finished_at,
            validation_report=report,
        )

        self.assertEqual(job.validation_report, report)

    def test_pending_job_cannot_have_attempts(self):
        with self.assertRaises(ValueError):
            self.make_job(attempt_count=1)

    def test_processing_job_cannot_have_finished_at(self):
        with self.assertRaises(ValueError):
            self.make_job(
                status=MediaNormalizationJobStatus.PROCESSING,
                attempt_count=1,
                started_at=self.started_at,
                finished_at=self.finished_at,
                updated_at=self.finished_at,
                lease_token=uuid4(),
                lease_expires_at=self.started_at + timedelta(minutes=5),
            )

    def test_terminal_job_cannot_keep_lease(self):
        with self.assertRaises(ValueError):
            self.make_job(
                status=MediaNormalizationJobStatus.FAILED,
                attempt_count=1,
                started_at=self.started_at,
                finished_at=self.finished_at,
                updated_at=self.finished_at,
                lease_token=uuid4(),
                failure_reason="Error de ejecución",
            )

    def test_derived_asset_must_differ_from_original(self):
        with self.assertRaises(ValueError):
            self.make_job(
                derived_media_asset_id=self.original_id,
            )

    def test_timestamps_must_be_timezone_aware(self):
        with self.assertRaises(ValueError):
            self.make_job(
                created_at=datetime(2026, 1, 1),
            )

    def test_updated_at_cannot_precede_created_at(self):
        with self.assertRaises(ValueError):
            self.make_job(
                updated_at=self.now - timedelta(seconds=1),
            )

    def test_attempt_count_rejects_boolean(self):
        with self.assertRaises(TypeError):
            self.make_job(attempt_count=True)


if __name__ == "__main__":
    unittest.main()