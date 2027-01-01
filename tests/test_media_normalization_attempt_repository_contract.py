import unittest
from uuid import UUID

from event_media_platform.application.ports import (
    MediaNormalizationAttemptRepository,
)
from event_media_platform.domain.entities import MediaNormalizationAttempt


class CompleteAttemptRepository:
    """Structural test double exposing the complete repository interface."""

    def get(
        self,
        attempt_id: UUID,
    ) -> MediaNormalizationAttempt | None:
        return None

    def get_by_job(
        self,
        job_id: UUID,
    ) -> tuple[MediaNormalizationAttempt, ...]:
        return ()


class IncompleteAttemptRepository:
    """Intentionally incomplete repository implementation."""

    def get(
        self,
        attempt_id: UUID,
    ) -> MediaNormalizationAttempt | None:
        return None


class MediaNormalizationAttemptRepositoryContractTests(unittest.TestCase):
    def test_complete_implementation_satisfies_protocol(self):
        repository = CompleteAttemptRepository()

        self.assertIsInstance(
            repository,
            MediaNormalizationAttemptRepository,
        )

    def test_incomplete_implementation_does_not_satisfy_protocol(self):
        repository = IncompleteAttemptRepository()

        self.assertNotIsInstance(
            repository,
            MediaNormalizationAttemptRepository,
        )


if __name__ == "__main__":
    unittest.main()
