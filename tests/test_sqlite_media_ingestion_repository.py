import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.application.media_ingestion_errors import (
    MediaIngestionConflict,
)
from event_media_platform.domain.entities import (
    MediaAsset,
    MediaNormalizationJob,
    MediaNormalizationJobStatus,
    Participation,
)
from event_media_platform.infrastructure.persistence.sqlite_authorization_repository import (
    SQLiteAuthorizationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_function_repository import (
    SQLiteFunctionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_asset_repository import (
    SQLiteMediaAssetRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_ingestion_repository import (
    SQLiteMediaIngestionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_repository import (
    SQLiteParticipationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_media_repository import (
    SQLiteParticipationMediaRepository,
)


class SQLiteMediaIngestionRepositoryTests(unittest.TestCase):
    """Tests for atomic spectator media ingestion persistence."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()

        self.function_id = uuid4()
        function_repository = SQLiteFunctionRepository(self.database)
        function_repository.provision(
            function_id=self.function_id,
            show_script_id=str(uuid4()),
            scheduled_at=datetime(
                2030, 1, 1, 20, 0, tzinfo=timezone.utc
            ),
            table_references=("Mesa 1",),
        )

        self.participations = SQLiteParticipationRepository(self.database)
        self.authorizations = SQLiteAuthorizationRepository(self.database)
        self.media_assets = SQLiteMediaAssetRepository(self.database)
        self.participation_media = SQLiteParticipationMediaRepository(
            self.database
        )
        self.repository = SQLiteMediaIngestionRepository(self.database)

        self.participation = Participation(
            id=uuid4(),
            function_id=self.function_id,
            browser_reference="browser-1",
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
        )
        self.assertTrue(
            self.participations.create_if_absent(self.participation)
        )

        self.now = datetime.now(timezone.utc)
        self.token = uuid4()
        self.asset = self._make_asset()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _make_asset(
        self,
        provenance: str = "SPECTATOR_UPLOAD",
    ) -> MediaAsset:
        return MediaAsset(
            id=uuid4(),
            provenance=provenance,
            created_at=datetime.now(timezone.utc),
        )

    def _make_normalization_job(
        self,
        asset: MediaAsset,
    ) -> MediaNormalizationJob:
        return MediaNormalizationJob(
            id=uuid4(),
            original_media_asset_id=asset.id,
            profile_id="TEST_VIDEO",
            profile_version="1.0",
            derived_media_asset_id=uuid4(),
            status=MediaNormalizationJobStatus.PENDING,
            attempt_count=0,
            created_at=self.now,
            updated_at=self.now,
        )

    def _grant_delivery(self, granted: bool = True) -> None:
        self.authorizations.record(
            participation_id=self.participation.id,
            purpose="INDIVIDUAL_DELIVERY",
            granted=granted,
            recorded_at=self.now,
        )

    def _reserve(
        self,
        token=None,
        created_at=None,
        expires_at=None,
    ) -> None:
        created_at = created_at or self.now
        expires_at = expires_at or created_at + timedelta(minutes=60)

        self.repository.reserve(
            participation_id=self.participation.id,
            reservation_token=token or self.token,
            created_at=created_at,
            expires_at=expires_at,
        )

    def _complete(
        self,
        token=None,
        asset=None,
        completed_at=None,
        storage_key=None,
    ) -> None:
        asset = asset or self.asset
        self.normalization_job = self._make_normalization_job(asset)

        self.repository.complete(
            participation_id=self.participation.id,
            reservation_token=token or self.token,
            media_asset=asset,
            normalization_job=self.normalization_job,
            storage_key=storage_key or str(asset.id),
            completed_at=completed_at or self.now + timedelta(minutes=1),
        )

    def _reservation(self):
        with closing(self.database.connect()) as connection:
            return connection.execute(
                """
                SELECT reservation_token, created_at, expires_at
                FROM media_ingestion_reservations
                WHERE participation_id = ?
                """,
                (str(self.participation.id),),
            ).fetchone()

    def test_reserve_requires_delivery_authorization(self) -> None:
        with self.assertRaises(MediaIngestionConflict):
            self._reserve()

        self.assertIsNone(self._reservation())

    def test_reserve_rejects_latest_denial(self) -> None:
        self._grant_delivery(True)
        self._grant_delivery(False)

        with self.assertRaises(MediaIngestionConflict):
            self._reserve()

        self.assertIsNone(self._reservation())

    def test_reserve_accepts_latest_grant_after_denial(self) -> None:
        self._grant_delivery(False)
        self._grant_delivery(True)

        self._reserve()

        reservation = self._reservation()
        self.assertIsNotNone(reservation)
        self.assertEqual(
            reservation["reservation_token"],
            str(self.token),
        )

    def test_reserve_rejects_superseded_participation(self) -> None:
        self._grant_delivery()

        replacement = Participation(
            id=uuid4(),
            function_id=self.function_id,
            browser_reference=self.participation.browser_reference,
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
        )
        self.assertTrue(
            self.participations.replace_current(
                self.participation.id,
                replacement,
            )
        )

        with self.assertRaises(MediaIngestionConflict):
            self._reserve()

        self.assertIsNone(self._reservation())

    def test_reserve_rejects_an_unexpired_reservation(self) -> None:
        self._grant_delivery()
        self._reserve()

        with self.assertRaises(MediaIngestionConflict):
            self._reserve(token=uuid4())

        self.assertEqual(
            self._reservation()["reservation_token"],
            str(self.token),
        )

    def test_reserve_replaces_an_expired_reservation(self) -> None:
        self._grant_delivery()
        self._reserve(
            created_at=self.now - timedelta(minutes=2),
            expires_at=self.now - timedelta(seconds=1),
        )

        replacement_token = uuid4()
        self._reserve(
            token=replacement_token,
            created_at=self.now,
        )

        self.assertEqual(
            self._reservation()["reservation_token"],
            str(replacement_token),
        )

    def test_reserve_rejects_existing_spectator_original(self) -> None:
        self._grant_delivery()

        existing_asset = self._make_asset()
        self.media_assets.add(existing_asset)
        self.participation_media.associate(
            self.participation.id,
            existing_asset.id,
        )

        with self.assertRaises(MediaIngestionConflict):
            self._reserve()

        self.assertIsNone(self._reservation())

    def test_reserve_allows_existing_non_spectator_asset(self) -> None:
        """Only spectator originals prevent another ingestion."""
        self._grant_delivery()

        existing_asset = self._make_asset(provenance="NORMALIZED")
        self.media_assets.add(existing_asset)
        self.participation_media.associate(
            self.participation.id,
            existing_asset.id,
        )

        self._reserve()

        reservation = self._reservation()
        self.assertIsNotNone(reservation)
        self.assertEqual(
            reservation["reservation_token"],
            str(self.token),
        )

    def test_complete_persists_asset_association_and_releases_reservation(
        self,
    ) -> None:
        self._grant_delivery()
        self._reserve()

        self._complete()

        persisted = self.media_assets.get(self.asset.id)
        self.assertIsNotNone(persisted)
        self.assertEqual(persisted.provenance, "SPECTATOR_UPLOAD")
        self.assertEqual(
            self.participation_media.list_media_asset_ids(
                self.participation.id
            ),
            [self.asset.id],
        )
        self.assertIsNone(self._reservation())

        with closing(self.database.connect()) as connection:
            row = connection.execute(
                """
                SELECT storage_key
                FROM media_assets
                WHERE id = ?
                """,
                (str(self.asset.id),),
            ).fetchone()

        self.assertEqual(row["storage_key"], str(self.asset.id))
        with closing(self.database.connect()) as connection:
            job_row = connection.execute(
                """
                SELECT
                    id,
                    original_media_asset_id,
                    profile_id,
                    profile_version,
                    derived_media_asset_id,
                    status,
                    attempt_count,
                    created_at,
                    updated_at
                FROM media_normalization_jobs
                WHERE id = ?
                """,
                (str(self.normalization_job.id),),
            ).fetchone()

        self.assertIsNotNone(job_row)
        self.assertEqual(
            job_row["original_media_asset_id"],
            str(self.asset.id),
        )
        self.assertEqual(job_row["profile_id"], "TEST_VIDEO")
        self.assertEqual(job_row["profile_version"], "1.0")
        self.assertEqual(job_row["status"], "PENDING")
        self.assertEqual(job_row["attempt_count"], 0)
        self.assertEqual(
            job_row["created_at"],
            job_row["updated_at"],
        )

    def test_complete_rejects_revoked_authorization(self) -> None:
        self._grant_delivery(True)
        self._reserve()
        self._grant_delivery(False)

        with self.assertRaises(MediaIngestionConflict):
            self._complete()

        self.assertIsNone(self.media_assets.get(self.asset.id))
        self.assertIsNotNone(self._reservation())

    def test_complete_rejects_superseded_participation(self) -> None:
        self._grant_delivery()
        self._reserve()

        replacement = Participation(
            id=uuid4(),
            function_id=self.function_id,
            browser_reference=self.participation.browser_reference,
            table_reference="Mesa 1",
            created_at=datetime.now(timezone.utc),
        )
        self.assertTrue(
            self.participations.replace_current(
                self.participation.id,
                replacement,
            )
        )

        with self.assertRaises(MediaIngestionConflict):
            self._complete()

        self.assertIsNone(self.media_assets.get(self.asset.id))
        self.assertIsNotNone(self._reservation())

    def test_complete_rejects_wrong_reservation_token(self) -> None:
        self._grant_delivery()
        self._reserve()

        with self.assertRaises(MediaIngestionConflict):
            self._complete(token=uuid4())

        self.assertIsNone(self.media_assets.get(self.asset.id))
        self.assertIsNotNone(self._reservation())

    def test_complete_rejects_expired_reservation(self) -> None:
        self._grant_delivery()
        self._reserve(
            expires_at=self.now + timedelta(seconds=30),
        )

        with self.assertRaises(MediaIngestionConflict):
            self._complete(
                completed_at=self.now + timedelta(seconds=31),
            )

        self.assertIsNone(self.media_assets.get(self.asset.id))
        self.assertIsNotNone(self._reservation())

    def test_complete_rejects_reservation_at_exact_expiration_time(self) -> None:
        self._grant_delivery()
        expires_at = self.now + timedelta(seconds=30)
        self._reserve(expires_at=expires_at)

        with self.assertRaises(MediaIngestionConflict):
            self._complete(completed_at=expires_at)

        self.assertIsNone(self.media_assets.get(self.asset.id))
        self.assertIsNotNone(self._reservation())

    def test_complete_rejects_original_associated_after_reservation(self) -> None:
        self._grant_delivery()
        self._reserve()

        existing_asset = self._make_asset()
        self.media_assets.add(existing_asset)
        self.participation_media.associate(
            self.participation.id,
            existing_asset.id,
        )

        with self.assertRaises(MediaIngestionConflict):
            self._complete()

        self.assertIsNone(self.media_assets.get(self.asset.id))
        self.assertEqual(
            self.participation_media.list_media_asset_ids(
                self.participation.id
            ),
            [existing_asset.id],
        )
        self.assertIsNotNone(self._reservation())

    def test_complete_rolls_back_all_database_changes_on_failure(
        self,
    ) -> None:
        self._grant_delivery()
        self._reserve()

        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                CREATE TRIGGER reject_ingestion_association
                BEFORE INSERT ON participation_media_assets
                BEGIN
                    SELECT RAISE(ABORT, 'simulated association failure');
                END;
                """
            )

        with self.assertRaises(sqlite3.IntegrityError):
            self._complete()

        self.assertIsNone(self.media_assets.get(self.asset.id))
        with closing(self.database.connect()) as connection:
            job_row = connection.execute(
                """
                SELECT id
                FROM media_normalization_jobs
                WHERE id = ?
                """,
                (str(self.normalization_job.id),),
            ).fetchone()

        self.assertIsNone(job_row)
        self.assertEqual(
            self.participation_media.list_media_asset_ids(
                self.participation.id
            ),
            [],
        )
        self.assertIsNotNone(self._reservation())

    def test_release_only_removes_matching_reservation(self) -> None:
        self._grant_delivery()
        self._reserve()

        self.repository.release(
            self.participation.id,
            uuid4(),
        )
        self.assertIsNotNone(self._reservation())

        self.repository.release(
            self.participation.id,
            self.token,
        )
        self.assertIsNone(self._reservation())

    def test_complete_rejects_non_spectator_provenance(self) -> None:
        self._grant_delivery()
        self._reserve()

        invalid_asset = self._make_asset(provenance="NORMALIZED")

        with self.assertRaises(ValueError):
            self._complete(asset=invalid_asset)

        self.assertIsNone(self.media_assets.get(invalid_asset.id))
        self.assertIsNotNone(self._reservation())

    def test_complete_rejects_storage_key_not_matching_asset_id(
        self,
    ) -> None:
        self._grant_delivery()
        self._reserve()

        with self.assertRaises(ValueError):
            self._complete(storage_key=str(uuid4()))

        self.assertIsNone(self.media_assets.get(self.asset.id))
        self.assertIsNotNone(self._reservation())


if __name__ == "__main__":
    unittest.main()
