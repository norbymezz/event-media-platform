import unittest
from datetime import datetime
from uuid import UUID

from event_media_platform.application.ports import (
    MediaNormalizationJobRepository,
)
from event_media_platform.domain.entities import (
    MediaAsset,
    MediaNormalizationJob,
    NormalizationJobClaim,
    NormalizationValidationReport,
)


class CompleteRepositoryContract:
    """Structural test double exposing the complete repository interface."""

    def create_if_absent(
        self,
        job: MediaNormalizationJob,
    ) -> MediaNormalizationJob:
        return job

    def get(self, job_id: UUID) -> MediaNormalizationJob | None:
        return None

    def get_by_identity(
        self,
        original_media_asset_id: UUID,
        profile_id: str,
        profile_version: str,
    ) -> MediaNormalizationJob | None:
        return None

    def claim(
        self,
        job_id: UUID,
        lease_token: UUID,
        claimed_at: datetime,
        lease_expires_at: datetime,
    ) -> NormalizationJobClaim | None:
        return None

    def complete(
        self,
        job_id: UUID,
        lease_token: UUID,
        derived_media_asset: MediaAsset,
        validation_report: NormalizationValidationReport,
        finished_at: datetime,
        storage_key: str,
        size_bytes: int,
        sha256: str,
    ) -> bool:
        return False

    def fail(
        self,
        job_id: UUID,
        lease_token: UUID,
        failure_reason: str,
        finished_at: datetime,
    ) -> bool:
        return False


class IncompleteRepositoryContract:
    """Intentionally incomplete implementation used by the contract test."""

    def get(self, job_id: UUID) -> MediaNormalizationJob | None:
        return None


class MediaNormalizationJobRepositoryContractTests(unittest.TestCase):
    """Verify structural compatibility with the repository protocol."""

    def test_complete_implementation_satisfies_protocol(self):
        repository = CompleteRepositoryContract()

        self.assertIsInstance(
            repository,
            MediaNormalizationJobRepository,
        )

    def test_incomplete_implementation_does_not_satisfy_protocol(self):
        repository = IncompleteRepositoryContract()

        self.assertNotIsInstance(
            repository,
            MediaNormalizationJobRepository,
        )


if __name__ == "__main__":
    unittest.main()