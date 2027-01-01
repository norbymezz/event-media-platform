import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.domain.entities import (
    MediaAsset,
    MediaNormalizationAttemptStatus,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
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


class SQLiteMediaNormalizationAttemptRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()

        self.asset_repository = SQLiteMediaAssetRepository(self.database)
        self.job_repository = SQLiteMediaNormalizationJobRepository(
            self.database
        )
        self.attempt_repository = SQLiteMediaNormalizationAttemptRepository(
            self.database
        )

        self.original_asset = MediaAsset(
            id=uuid4(),
            provenance="spectator_upload",
            created_at=datetime.now(timezone.utc),
        )
        self.asset_repository.add(self.original_asset)
        self.now = datetime.now(timezone.utc)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_job(self) -> MediaNormalizationJob:
        return MediaNormalizationJob(
            id=uuid4(),
            original_media_asset_id=self.original_asset.id,
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            derived_media_asset_id=uuid4(),
            status=MediaNormalizationJobStatus.PENDING,
            attempt_count=0,
            created_at=self.now,
            updated_at=self.now,
        )

    def test_get_returns_attempt_and_unknown_id_returns_none(self) -> None:
        job = self.make_job()
        self.job_repository.create_if_absent(job)

        claimed = self.job_repository.claim(
            job.id,
            uuid4(),
            self.now + timedelta(seconds=1),
            self.now + timedelta(minutes=5),
        )
        self.assertIsNotNone(claimed)

        self.assertEqual(
            self.attempt_repository.get(claimed.attempt.id),
            claimed.attempt,
        )
        self.assertIsNone(self.attempt_repository.get(uuid4()))

    def test_get_by_job_returns_attempts_in_attempt_number_order(self) -> None:
        job = self.make_job()
        self.job_repository.create_if_absent(job)

        first_started = self.now + timedelta(seconds=1)
        first_claim = self.job_repository.claim(
            job.id,
            uuid4(),
            first_started,
            first_started + timedelta(minutes=5),
        )
        self.assertIsNotNone(first_claim)

        first_finished = first_started + timedelta(minutes=1)
        self.assertTrue(
            self.job_repository.fail(
                job.id,
                first_claim.attempt.lease_token,
                "First attempt failed",
                first_finished,
            )
        )

        second_started = first_finished + timedelta(seconds=1)
        second_claim = self.job_repository.claim(
            job.id,
            uuid4(),
            second_started,
            second_started + timedelta(minutes=5),
        )
        self.assertIsNotNone(second_claim)

        second_finished = second_started + timedelta(minutes=1)
        self.assertTrue(
            self.job_repository.fail(
                job.id,
                second_claim.attempt.lease_token,
                "Second attempt failed",
                second_finished,
            )
        )

        attempts = self.attempt_repository.get_by_job(job.id)
        self.assertEqual(
            tuple(item.attempt_number for item in attempts),
            (1, 2),
        )
        self.assertEqual(
            tuple(item.status for item in attempts),
            (
                MediaNormalizationAttemptStatus.FAILED,
                MediaNormalizationAttemptStatus.FAILED,
            ),
        )

    def test_get_by_unknown_job_returns_empty_tuple(self) -> None:
        self.assertEqual(
            self.attempt_repository.get_by_job(uuid4()),
            (),
        )


if __name__ == "__main__":
    unittest.main()
