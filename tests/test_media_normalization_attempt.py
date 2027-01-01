import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from event_media_platform.domain.entities import (
    MediaNormalizationAttempt,
    MediaNormalizationAttemptStatus,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationJobClaim,
    NormalizationValidationReport,
)


class TestMediaNormalizationAttempt(unittest.TestCase):
    def setUp(self):
        self.started_at = datetime.now(timezone.utc)
        self.lease_expires_at = self.started_at + timedelta(minutes=5)
        self.finished_at = self.started_at + timedelta(minutes=2)

        self.job_id = uuid4()
        self.lease_token = uuid4()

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

    def make_attempt(self, **overrides):
        values = {
            "id": uuid4(),
            "job_id": self.job_id,
            "attempt_number": 1,
            "lease_token": self.lease_token,
            "started_at": self.started_at,
            "lease_expires_at": self.lease_expires_at,
            "status": MediaNormalizationAttemptStatus.PROCESSING,
        }
        values.update(overrides)
        return MediaNormalizationAttempt(**values)

    def storage_metadata(self):
        return {
            "storage_key": "normalized/job-attempt.mp4",
            "size_bytes": 1024,
            "sha256": "a" * 64,
        }

    def test_processing_attempt_is_valid(self):
        attempt = self.make_attempt()

        self.assertEqual(
            attempt.status,
            MediaNormalizationAttemptStatus.PROCESSING,
        )

    def test_attempt_number_must_be_positive(self):
        with self.assertRaises(ValueError):
            self.make_attempt(attempt_number=0)

    def test_attempt_number_rejects_boolean(self):
        with self.assertRaises(TypeError):
            self.make_attempt(attempt_number=True)

    def test_lease_expiration_must_follow_start(self):
        with self.assertRaises(ValueError):
            self.make_attempt(lease_expires_at=self.started_at)

    def test_timestamps_must_be_timezone_aware(self):
        with self.assertRaises(ValueError):
            self.make_attempt(
                started_at=datetime(2026, 1, 1),
            )

    def test_finished_at_cannot_precede_start(self):
        with self.assertRaises(ValueError):
            self.make_attempt(
                status=MediaNormalizationAttemptStatus.FAILED,
                finished_at=self.started_at - timedelta(seconds=1),
                failure_reason="Execution failed",
            )

    def test_storage_metadata_must_be_complete(self):
        with self.assertRaises(ValueError):
            self.make_attempt(storage_key="normalized/file.mp4")

    def test_storage_size_must_be_non_negative_integer(self):
        with self.assertRaises(ValueError):
            self.make_attempt(
                **{
                    **self.storage_metadata(),
                    "size_bytes": -1,
                }
            )

    def test_storage_size_rejects_boolean(self):
        with self.assertRaises(TypeError):
            self.make_attempt(
                **{
                    **self.storage_metadata(),
                    "size_bytes": True,
                }
            )

    def test_sha256_must_contain_64_hexadecimal_characters(self):
        with self.assertRaises(ValueError):
            self.make_attempt(
                **{
                    **self.storage_metadata(),
                    "sha256": "invalid",
                }
            )

    def test_completed_attempt_requires_report_and_storage_metadata(self):
        attempt = self.make_attempt(
            status=MediaNormalizationAttemptStatus.COMPLETED,
            finished_at=self.finished_at,
            validation_report=self.report,
            **self.storage_metadata(),
        )

        self.assertEqual(
            attempt.status,
            MediaNormalizationAttemptStatus.COMPLETED,
        )

    def test_completed_attempt_requires_storage_metadata(self):
        with self.assertRaises(ValueError):
            self.make_attempt(
                status=MediaNormalizationAttemptStatus.COMPLETED,
                finished_at=self.finished_at,
                validation_report=self.report,
            )

    def test_completed_attempt_requires_report(self):
        with self.assertRaises(ValueError):
            self.make_attempt(
                status=MediaNormalizationAttemptStatus.COMPLETED,
                finished_at=self.finished_at,
                **self.storage_metadata(),
            )

    def test_failed_attempt_requires_failure_reason(self):
        with self.assertRaises(ValueError):
            self.make_attempt(
                status=MediaNormalizationAttemptStatus.FAILED,
                finished_at=self.finished_at,
            )

    def test_failed_attempt_accepts_storage_metadata(self):
        attempt = self.make_attempt(
            status=MediaNormalizationAttemptStatus.FAILED,
            finished_at=self.finished_at,
            failure_reason="Normalization failed",
            **self.storage_metadata(),
        )

        self.assertEqual(
            attempt.status,
            MediaNormalizationAttemptStatus.FAILED,
        )

    def test_lease_expired_attempt_accepts_optional_metadata(self):
        attempt = self.make_attempt(
            status=MediaNormalizationAttemptStatus.LEASE_EXPIRED,
            finished_at=self.finished_at,
        )

        self.assertIsNone(attempt.storage_key)

    def test_lease_expired_attempt_can_contain_storage_metadata(self):
        attempt = self.make_attempt(
            status=MediaNormalizationAttemptStatus.LEASE_EXPIRED,
            finished_at=self.finished_at,
            **self.storage_metadata(),
        )

        self.assertEqual(
            attempt.storage_key,
            "normalized/job-attempt.mp4",
        )

    def make_processing_job(self, **overrides):
        values = {
            "id": self.job_id,
            "original_media_asset_id": uuid4(),
            "profile_id": "CANONICAL_VIDEO",
            "profile_version": "1.0",
            "derived_media_asset_id": uuid4(),
            "status": MediaNormalizationJobStatus.PROCESSING,
            "attempt_count": 1,
            "created_at": self.started_at - timedelta(seconds=1),
            "updated_at": self.started_at,
            "started_at": self.started_at,
            "lease_token": self.lease_token,
            "lease_expires_at": self.lease_expires_at,
        }
        values.update(overrides)
        return MediaNormalizationJob(**values)

    def test_claim_accepts_matching_processing_job_and_attempt(self):
        job = self.make_processing_job()
        attempt = self.make_attempt()

        claim = NormalizationJobClaim(job=job, attempt=attempt)

        self.assertIs(claim.job, job)
        self.assertIs(claim.attempt, attempt)

    def test_claim_rejects_different_job_id(self):
        job = self.make_processing_job()
        attempt = self.make_attempt(job_id=uuid4())

        with self.assertRaises(ValueError):
            NormalizationJobClaim(job=job, attempt=attempt)

    def test_claim_rejects_different_attempt_number(self):
        job = self.make_processing_job()
        attempt = self.make_attempt(attempt_number=2)

        with self.assertRaises(ValueError):
            NormalizationJobClaim(job=job, attempt=attempt)

    def test_claim_rejects_different_lease_token(self):
        job = self.make_processing_job()
        attempt = self.make_attempt(lease_token=uuid4())

        with self.assertRaises(ValueError):
            NormalizationJobClaim(job=job, attempt=attempt)

    def test_claim_rejects_different_start_time(self):
        job = self.make_processing_job()
        attempt = self.make_attempt(
            started_at=self.started_at + timedelta(seconds=1),
        )

        with self.assertRaises(ValueError):
            NormalizationJobClaim(job=job, attempt=attempt)


if __name__ == "__main__":
    unittest.main()
