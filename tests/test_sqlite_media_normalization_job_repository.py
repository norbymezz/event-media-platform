import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.domain.entities import (
    MediaAsset,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    MediaNormalizationAttemptStatus,
    NormalizationJobClaim,
    MediaTechnicalMetadata,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationValidationReport,
    VideoStreamMetadata,
    AudioStreamMetadata,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_media_asset_repository import (
    SQLiteMediaAssetRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_normalization_job_repository import (
    SQLiteMediaNormalizationJobRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_normalization_attempt_repository import (
    SQLiteMediaNormalizationAttemptRepository,
)


class SQLiteMediaNormalizationJobRepositoryTests(unittest.TestCase):
    """Tests for SQLite persistence of media normalization jobs."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()

        self.asset_repository = SQLiteMediaAssetRepository(self.database)
        self.repository = SQLiteMediaNormalizationJobRepository(self.database)
        self.attempt_repository = SQLiteMediaNormalizationAttemptRepository(self.database)
        self.original_asset = MediaAsset(
            id=uuid4(),
            provenance="spectator_upload",
            created_at=datetime.now(timezone.utc),
        )
        self.asset_repository.add(self.original_asset)

        self.now = datetime.now(timezone.utc)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_job(self, **overrides) -> MediaNormalizationJob:
        values = {
            "id": uuid4(),
            "original_media_asset_id": self.original_asset.id,
            "profile_id": "CANONICAL_VIDEO",
            "profile_version": "1.0",
            "derived_media_asset_id": uuid4(),
            "status": MediaNormalizationJobStatus.PENDING,
            "attempt_count": 0,
            "created_at": self.now,
            "updated_at": self.now,
        }
        values.update(overrides)
        return MediaNormalizationJob(**values)

    def make_derived_asset(
        self,
        job: MediaNormalizationJob,
        *,
        profile_id: str | None = None,
    ) -> MediaAsset:
        """Build a normalized asset associated with the supplied job."""
        metadata = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
            ),
            audio=AudioStreamMetadata(
                codec="aac",
                sample_rate_hz=48000,
            ),
        )
        return MediaAsset(
            id=job.derived_media_asset_id,
            provenance="SYSTEM_GENERATED",
            created_at=self.now,
            derived_from=(job.original_media_asset_id,),
            technical_metadata=metadata,
            normalization_profile_id=profile_id or job.profile_id,
            normalization_profile_version=job.profile_version,
        )

    def make_report(
        self,
        job: MediaNormalizationJob,
        *,
        check_status: NormalizationCheckStatus = NormalizationCheckStatus.PASS,
    ) -> NormalizationValidationReport:
        """Build a validation report matching the supplied job profile."""
        return NormalizationValidationReport(
            profile_id=job.profile_id,
            profile_version=job.profile_version,
            checks=(
                NormalizationCheck(
                    criterion_id="VIDEO_CODEC",
                    status=check_status,
                    expected="h264",
                    observed="h264",
                ),
            ),
        )

    def test_create_if_absent_persists_pending_job(self) -> None:
        job = self.make_job()

        created = self.repository.create_if_absent(job)

        self.assertEqual(created, job)
        self.assertEqual(self.repository.get(job.id), job)

    def test_create_if_absent_returns_existing_job_for_same_identity(self) -> None:
        first_job = self.make_job()
        second_job = self.make_job()

        self.repository.create_if_absent(first_job)
        returned = self.repository.create_if_absent(second_job)

        self.assertEqual(returned, first_job)
        self.assertEqual(self.repository.get(first_job.id), first_job)
        self.assertIsNone(self.repository.get(second_job.id))

    def test_get_by_identity_returns_matching_job(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        returned = self.repository.get_by_identity(
            job.original_media_asset_id,
            job.profile_id,
            job.profile_version,
        )

        self.assertEqual(returned, job)

    def test_get_unknown_job_returns_none(self) -> None:
        self.assertIsNone(self.repository.get(uuid4()))

    def test_get_by_identity_unknown_job_returns_none(self) -> None:
        self.assertIsNone(
            self.repository.get_by_identity(
                self.original_asset.id,
                "UNKNOWN_PROFILE",
                "1.0",
            )
        )

    def test_claim_pending_job_creates_first_attempt(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)
        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        lease_expires_at = claimed_at + timedelta(minutes=5)

        claimed = self.repository.claim(
            job.id,
            token,
            claimed_at,
            lease_expires_at,
        )

        self.assertIsInstance(claimed, NormalizationJobClaim)
        self.assertEqual(
            claimed.job.status,
            MediaNormalizationJobStatus.PROCESSING,
        )
        self.assertEqual(claimed.job.attempt_count, 1)
        self.assertEqual(claimed.job.lease_token, token)
        self.assertEqual(claimed.job.started_at, claimed_at)
        self.assertEqual(claimed.job.updated_at, claimed_at)
        self.assertEqual(claimed.job.lease_expires_at, lease_expires_at)
        self.assertEqual(
            claimed.job.derived_media_asset_id,
            job.derived_media_asset_id,
        )

        self.assertEqual(
            claimed.attempt.status,
            MediaNormalizationAttemptStatus.PROCESSING,
        )
        self.assertEqual(claimed.attempt.attempt_number, 1)
        self.assertEqual(claimed.attempt.lease_token, token)
        self.assertEqual(claimed.attempt.started_at, claimed_at)
        self.assertEqual(
            claimed.attempt.lease_expires_at,
            lease_expires_at,
        )
        self.assertEqual(
            self.attempt_repository.get(claimed.attempt.id),
            claimed.attempt,
        )
        self.assertEqual(
            self.attempt_repository.get_by_job(job.id),
            (claimed.attempt,),
        )

    def test_claim_rejects_processing_job_with_unexpired_lease(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        first_token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        expiration = claimed_at + timedelta(minutes=5)
        self.repository.claim(
            job.id,
            first_token,
            claimed_at,
            expiration,
        )

        second_claim = self.repository.claim(
            job.id,
            uuid4(),
            claimed_at + timedelta(minutes=1),
            claimed_at + timedelta(minutes=6),
        )

        self.assertIsNone(second_claim)
        current = self.repository.get(job.id)
        self.assertEqual(current.lease_token, first_token)
        self.assertEqual(current.attempt_count, 1)

    def test_claim_reclaims_processing_job_after_lease_expiration(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        first_token = uuid4()
        first_claimed_at = self.now + timedelta(seconds=1)
        expiration = first_claimed_at + timedelta(minutes=5)
        first_claim = self.repository.claim(
            job.id,
            first_token,
            first_claimed_at,
            expiration,
        )
        self.assertIsNotNone(first_claim)

        second_token = uuid4()
        second_claimed_at = expiration
        second_expiration = second_claimed_at + timedelta(minutes=5)
        second_claim = self.repository.claim(
            job.id,
            second_token,
            second_claimed_at,
            second_expiration,
        )

        self.assertIsInstance(second_claim, NormalizationJobClaim)
        self.assertEqual(second_claim.job.attempt_count, 2)
        self.assertEqual(second_claim.job.lease_token, second_token)
        self.assertEqual(second_claim.job.started_at, second_claimed_at)
        self.assertEqual(second_claim.job.updated_at, second_claimed_at)
        self.assertEqual(
            second_claim.job.derived_media_asset_id,
            job.derived_media_asset_id,
        )

        expired_attempt = self.attempt_repository.get(
            first_claim.attempt.id
        )
        self.assertEqual(
            expired_attempt.status,
            MediaNormalizationAttemptStatus.LEASE_EXPIRED,
        )
        self.assertEqual(expired_attempt.finished_at, expiration)

        self.assertEqual(
            second_claim.attempt.status,
            MediaNormalizationAttemptStatus.PROCESSING,
        )
        self.assertEqual(second_claim.attempt.attempt_number, 2)
        self.assertEqual(
            self.attempt_repository.get_by_job(job.id),
            (expired_attempt, second_claim.attempt),
        )

    def test_claim_retries_failed_job(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        first_token = uuid4()
        first_claimed_at = self.now + timedelta(seconds=1)
        first_expiration = first_claimed_at + timedelta(minutes=5)
        first_claim = self.repository.claim(
            job.id,
            first_token,
            first_claimed_at,
            first_expiration,
        )
        self.assertIsNotNone(first_claim)

        failed_at = first_claimed_at + timedelta(minutes=2)
        self.assertTrue(
            self.repository.fail(
                job.id,
                first_token,
                "First execution failed",
                failed_at,
            )
        )

        failed_attempt = self.attempt_repository.get(
            first_claim.attempt.id
        )
        self.assertEqual(
            failed_attempt.status,
            MediaNormalizationAttemptStatus.FAILED,
        )
        self.assertEqual(failed_attempt.finished_at, failed_at)
        self.assertEqual(
            failed_attempt.failure_reason,
            "First execution failed",
        )

        second_token = uuid4()
        second_claimed_at = failed_at + timedelta(seconds=1)
        second_claim = self.repository.claim(
            job.id,
            second_token,
            second_claimed_at,
            second_claimed_at + timedelta(minutes=5),
        )

        self.assertIsInstance(second_claim, NormalizationJobClaim)
        self.assertEqual(second_claim.job.attempt_count, 2)
        self.assertIsNone(second_claim.job.failure_reason)
        self.assertIsNone(second_claim.job.finished_at)
        self.assertEqual(
            second_claim.job.derived_media_asset_id,
            job.derived_media_asset_id,
        )
        self.assertEqual(second_claim.attempt.attempt_number, 2)
        self.assertEqual(
            second_claim.attempt.status,
            MediaNormalizationAttemptStatus.PROCESSING,
        )
        self.assertEqual(
            self.attempt_repository.get_by_job(job.id),
            (failed_attempt, second_claim.attempt),
        )

    def test_claim_unknown_job_returns_none(self) -> None:
        result = self.repository.claim(
            uuid4(),
            uuid4(),
            self.now,
            self.now + timedelta(minutes=5),
        )

        self.assertIsNone(result)

    def test_fail_processing_job_records_failure(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        claimed = self.repository.claim(
            job.id,
            token,
            claimed_at,
            claimed_at + timedelta(minutes=5),
        )
        self.assertIsNotNone(claimed)

        finished_at = claimed_at + timedelta(minutes=2)
        result = self.repository.fail(
            job.id,
            token,
            "Error de normalización",
            finished_at,
        )

        self.assertTrue(result)
        failed = self.repository.get(job.id)
        self.assertEqual(failed.status, MediaNormalizationJobStatus.FAILED)
        self.assertEqual(failed.attempt_count, 1)
        self.assertEqual(failed.failure_reason, "Error de normalización")
        self.assertEqual(failed.finished_at, finished_at)
        self.assertEqual(failed.updated_at, finished_at)
        self.assertIsNone(failed.lease_token)
        self.assertIsNone(failed.lease_expires_at)
        self.assertIsNone(failed.validation_report)

        failed_attempt = self.attempt_repository.get(
            claimed.attempt.id
        )
        self.assertEqual(
            failed_attempt.status,
            MediaNormalizationAttemptStatus.FAILED,
        )
        self.assertEqual(failed_attempt.finished_at, finished_at)
        self.assertEqual(
            failed_attempt.failure_reason,
            "Error de normalización",
        )

    def test_fail_rejects_stale_lease_token_without_changes(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        first_token = uuid4()
        first_claimed_at = self.now + timedelta(seconds=1)
        expiration = first_claimed_at + timedelta(minutes=5)
        self.repository.claim(
            job.id,
            first_token,
            first_claimed_at,
            expiration,
        )

        current_token = uuid4()
        self.repository.claim(
            job.id,
            current_token,
            expiration,
            expiration + timedelta(minutes=5),
        )
        before = self.repository.get(job.id)

        result = self.repository.fail(
            job.id,
            first_token,
            "Fallo de una ejecución obsoleta",
            expiration + timedelta(minutes=1),
        )

        self.assertFalse(result)
        self.assertEqual(self.repository.get(job.id), before)

    def test_fail_rejects_lease_expiring_at_finished_at_without_changes(
        self,
    ) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        expiration = claimed_at + timedelta(minutes=5)
        self.repository.claim(
            job.id, token, claimed_at, expiration
        )
        before = self.repository.get(job.id)

        result = self.repository.fail(
            job.id,
            token,
            "Fallo al vencer el lease",
            expiration,
        )

        self.assertFalse(result)
        self.assertEqual(self.repository.get(job.id), before)

    def test_fail_rejects_expired_lease_without_changes(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        expiration = claimed_at + timedelta(minutes=5)
        self.repository.claim(
            job.id, token, claimed_at, expiration
        )
        before = self.repository.get(job.id)

        result = self.repository.fail(
            job.id,
            token,
            "Fallo despues del vencimiento",
            expiration + timedelta(seconds=1),
        )

        self.assertFalse(result)
        self.assertEqual(self.repository.get(job.id), before)

    def test_fail_unknown_job_returns_false(self) -> None:
        result = self.repository.fail(
            uuid4(),
            uuid4(),
            "Error de normalización",
            self.now + timedelta(seconds=1),
        )

        self.assertFalse(result)

    def test_fail_pending_job_returns_false_without_changes(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)
        before = self.repository.get(job.id)

        result = self.repository.fail(
            job.id,
            uuid4(),
            "Error de normalización",
            self.now + timedelta(seconds=1),
        )

        self.assertFalse(result)
        self.assertEqual(self.repository.get(job.id), before)
    def test_complete_persists_derived_asset_and_validation_report(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        claimed = self.repository.claim(
            job.id,
            token,
            claimed_at,
            claimed_at + timedelta(minutes=5),
        )
        self.assertIsNotNone(claimed)

        derived_asset = self.make_derived_asset(job)
        report = self.make_report(job)
        finished_at = claimed_at + timedelta(minutes=2)

        result = self.repository.complete(
            job.id,
            token,
            derived_asset,
            report,
            finished_at,
            "test-normalization-key-1",
            1234,
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )

        self.assertTrue(result)
        completed = self.repository.get(job.id)
        self.assertEqual(
            completed.status,
            MediaNormalizationJobStatus.COMPLETED,
        )
        self.assertEqual(completed.attempt_count, 1)
        self.assertEqual(completed.finished_at, finished_at)
        self.assertEqual(completed.updated_at, finished_at)
        self.assertIsNone(completed.lease_token)
        self.assertIsNone(completed.lease_expires_at)
        self.assertIsNone(completed.failure_reason)
        self.assertEqual(completed.validation_report, report)
        self.assertEqual(
            self.asset_repository.get(derived_asset.id),
            derived_asset,
        )
        self.assertEqual(
            self.asset_repository.get_storage_key(derived_asset.id),
            "test-normalization-key-1",
        )

        completed_attempt = self.attempt_repository.get(
            claimed.attempt.id
        )
        self.assertEqual(
            completed_attempt.status,
            MediaNormalizationAttemptStatus.COMPLETED,
        )
        self.assertEqual(completed_attempt.finished_at, finished_at)
        self.assertEqual(
            completed_attempt.validation_report,
            report,
        )
        self.assertEqual(
            completed_attempt.storage_key,
            "test-normalization-key-1",
        )
        self.assertEqual(completed_attempt.size_bytes, 1234)
        self.assertEqual(
            completed_attempt.sha256,
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )

    def test_complete_accepts_non_compliant_report(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        self.repository.claim(
            job.id,
            token,
            claimed_at,
            claimed_at + timedelta(minutes=5),
        )

        report = self.make_report(
            job,
            check_status=NormalizationCheckStatus.FAIL,
        )
        result = self.repository.complete(
            job.id,
            token,
            self.make_derived_asset(job),
            report,
            claimed_at + timedelta(minutes=1),
            "test-normalization-key-2",
            1234,
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )

        self.assertTrue(result)
        completed = self.repository.get(job.id)
        self.assertEqual(
            completed.validation_report.status.value,
            "NON_COMPLIANT",
        )

    def test_complete_rejects_stale_lease_token_without_changes(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        old_token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        expiration = claimed_at + timedelta(minutes=5)
        self.repository.claim(
            job.id,
            old_token,
            claimed_at,
            expiration,
        )

        current_token = uuid4()
        self.repository.claim(
            job.id,
            current_token,
            expiration,
            expiration + timedelta(minutes=5),
        )
        before = self.repository.get(job.id)

        result = self.repository.complete(
            job.id,
            old_token,
            self.make_derived_asset(job),
            self.make_report(job),
            expiration + timedelta(minutes=1),
            "test-normalization-key-3",
            1234,
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )

        self.assertFalse(result)
        self.assertEqual(self.repository.get(job.id), before)
        self.assertIsNone(
            self.asset_repository.get(job.derived_media_asset_id)
        )

    def test_complete_unknown_job_returns_false(self) -> None:
        job = self.make_job()

        result = self.repository.complete(
            job.id,
            uuid4(),
            self.make_derived_asset(job),
            self.make_report(job),
            self.now + timedelta(seconds=1),
            "test-normalization-key-4",
            1234,
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )

        self.assertFalse(result)
        self.assertIsNone(
            self.asset_repository.get(job.derived_media_asset_id)
        )

    def test_complete_rejects_duplicate_storage_key_without_changes(self) -> None:
        first_job = self.make_job()
        self.repository.create_if_absent(first_job)

        first_token = uuid4()
        first_claimed_at = self.now + timedelta(seconds=1)
        self.assertIsNotNone(
            self.repository.claim(
                first_job.id,
                first_token,
                first_claimed_at,
                first_claimed_at + timedelta(minutes=5),
            )
        )

        first_asset = self.make_derived_asset(first_job)
        storage_key = "duplicate-normalization-key"

        self.assertTrue(
            self.repository.complete(
                first_job.id,
                first_token,
                first_asset,
                self.make_report(first_job),
                first_claimed_at + timedelta(minutes=1),
                storage_key,
                1234,
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            )
        )

        second_original_asset = MediaAsset(
            id=uuid4(),
            provenance="spectator_upload",
            created_at=self.now,
        )
        self.asset_repository.add(second_original_asset)

        second_job = self.make_job(
            original_media_asset_id=second_original_asset.id
        )
        self.repository.create_if_absent(second_job)

        second_token = uuid4()
        second_claimed_at = self.now + timedelta(seconds=2)
        self.assertIsNotNone(
            self.repository.claim(
                second_job.id,
                second_token,
                second_claimed_at,
                second_claimed_at + timedelta(minutes=5),
            )
        )

        before = self.repository.get(second_job.id)
        second_asset = self.make_derived_asset(second_job)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.complete(
                second_job.id,
                second_token,
                second_asset,
                self.make_report(second_job),
                second_claimed_at + timedelta(minutes=1),
                storage_key,
                1234,
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            )

        self.assertEqual(self.repository.get(second_job.id), before)
        self.assertIsNone(self.asset_repository.get(second_asset.id))
        self.assertEqual(
            self.asset_repository.get_storage_key(first_asset.id),
            storage_key,
        )

    def test_complete_rejects_invalid_storage_keys_without_changes(self) -> None:
        invalid_keys = (
            ("", ValueError),
            ("   ", ValueError),
            (" invalid-key ", ValueError),
            (None, TypeError),
            (123, TypeError),
        )

        for storage_key, expected_exception in invalid_keys:
            with self.subTest(storage_key=storage_key):
                job = self.make_job()
                self.repository.create_if_absent(job)

                token = uuid4()
                claimed_at = self.now + timedelta(seconds=1)
                self.repository.claim(
                    job.id,
                    token,
                    claimed_at,
                    claimed_at + timedelta(minutes=5),
                )

                before = self.repository.get(job.id)
                derived_asset = self.make_derived_asset(job)

                with self.assertRaises(expected_exception):
                    self.repository.complete(
                        job.id,
                        token,
                        derived_asset,
                        self.make_report(job),
                        claimed_at + timedelta(minutes=1),
                        storage_key,
                        1234,
                        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                    )

                self.assertEqual(self.repository.get(job.id), before)
                self.assertIsNone(
                    self.asset_repository.get(derived_asset.id)
                )
    def test_complete_pending_job_returns_false_without_changes(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)
        before = self.repository.get(job.id)

        result = self.repository.complete(
            job.id,
            uuid4(),
            self.make_derived_asset(job),
            self.make_report(job),
            self.now + timedelta(seconds=1),
            "test-normalization-key-5",
            1234,
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )

        self.assertFalse(result)
        self.assertEqual(self.repository.get(job.id), before)
        self.assertIsNone(
            self.asset_repository.get(job.derived_media_asset_id)
        )

    def test_complete_rejects_derived_asset_with_different_profile(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        self.repository.claim(
            job.id,
            token,
            claimed_at,
            claimed_at + timedelta(minutes=5),
        )
        before = self.repository.get(job.id)

        invalid_asset = self.make_derived_asset(
            job,
            profile_id="OTHER_PROFILE",
        )

        with self.assertRaises(ValueError):
            self.repository.complete(
                job.id,
                token,
                invalid_asset,
                self.make_report(job),
                claimed_at + timedelta(minutes=1),
                "test-normalization-key-6",
                1234,
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            )

        self.assertEqual(self.repository.get(job.id), before)
        self.assertIsNone(
            self.asset_repository.get(job.derived_media_asset_id)
        )

    def test_complete_rejects_report_for_different_profile(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        self.repository.claim(
            job.id,
            token,
            claimed_at,
            claimed_at + timedelta(minutes=5),
        )
        before = self.repository.get(job.id)

        invalid_report = NormalizationValidationReport(
            profile_id="OTHER_PROFILE",
            profile_version=job.profile_version,
            checks=(
                NormalizationCheck(
                    criterion_id="VIDEO_CODEC",
                    status=NormalizationCheckStatus.PASS,
                ),
            ),
        )

        with self.assertRaises(ValueError):
            self.repository.complete(
                job.id,
                token,
                self.make_derived_asset(job),
                invalid_report,
                claimed_at + timedelta(minutes=1),
                "test-normalization-key-7",
                1234,
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            )

        self.assertEqual(self.repository.get(job.id), before)
        self.assertIsNone(
            self.asset_repository.get(job.derived_media_asset_id)
        )

    def test_complete_rejects_expired_lease_without_changes(self) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        expiration = claimed_at + timedelta(minutes=5)
        self.repository.claim(
            job.id,
            token,
            claimed_at,
            expiration,
        )
        before = self.repository.get(job.id)

        result = self.repository.complete(
            job.id,
            token,
            self.make_derived_asset(job),
            self.make_report(job),
            expiration,
            "test-normalization-key-8",
            1234,
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )

        self.assertFalse(result)
        self.assertEqual(self.repository.get(job.id), before)
        self.assertIsNone(
            self.asset_repository.get(job.derived_media_asset_id)
        )

    def test_complete_rolls_back_asset_and_job_when_derivation_insert_fails(
        self,
    ) -> None:
        job = self.make_job()
        self.repository.create_if_absent(job)

        token = uuid4()
        claimed_at = self.now + timedelta(seconds=1)
        expiration = claimed_at + timedelta(minutes=5)
        self.repository.claim(
            job.id,
            token,
            claimed_at,
            expiration,
        )
        before = self.repository.get(job.id)

        derived_asset = self.make_derived_asset(job)
        missing_source_id = uuid4()
        invalid_asset = MediaAsset(
            id=derived_asset.id,
            provenance=derived_asset.provenance,
            created_at=derived_asset.created_at,
            derived_from=(
                derived_asset.derived_from[0],
                missing_source_id,
            ),
            technical_metadata=derived_asset.technical_metadata,
            normalization_profile_id=derived_asset.normalization_profile_id,
            normalization_profile_version=(
                derived_asset.normalization_profile_version
            ),
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.complete(
                job.id,
                token,
                invalid_asset,
                self.make_report(job),
                claimed_at + timedelta(minutes=1),
                "test-normalization-key-9",
                1234,
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            )

        self.assertEqual(self.repository.get(job.id), before)
        self.assertIsNone(
            self.asset_repository.get(job.derived_media_asset_id)
        )
        self.assertIsNone(
            self.asset_repository.get_storage_key(invalid_asset.id)
        )

if __name__ == "__main__":
    unittest.main()