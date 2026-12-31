import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from event_media_platform.domain.entities import NormalizationProfile
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_normalization_profile_repository import (
    SQLiteNormalizationProfileRepository,
)


class SQLiteNormalizationProfileRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"

        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()

        self.repository = SQLiteNormalizationProfileRepository(
            self.database
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_profile(
        self,
        *,
        profile_id: str = "standard",
        version: str = "1",
        max_width: int = 1920,
        audio_codec: str | None = "aac",
        audio_sample_rate_hz: int | None = 48000,
    ) -> NormalizationProfile:
        return NormalizationProfile(
            profile_id=profile_id,
            version=version,
            container="mp4",
            video_codec="h264",
            pixel_format="yuv420p",
            bit_depth=8,
            max_width=max_width,
            max_height=1080,
            max_frame_rate=Fraction(30000, 1001),
            audio_codec=audio_codec,
            audio_sample_rate_hz=audio_sample_rate_hz,
            orientation_policy="Aplicar la orientación indicada por los metadatos de origen",
            scaling_policy="Conservar relación de aspecto, sin ampliación artificial",
        )

    def test_create_and_get_profile(self) -> None:
        profile = self.make_profile()

        created = self.repository.create_if_absent(profile)
        retrieved = self.repository.get("standard", "1")

        self.assertEqual(created, profile)
        self.assertEqual(retrieved, profile)

    def test_get_unknown_profile_returns_none(self) -> None:
        self.assertIsNone(self.repository.get("unknown", "1"))

    def test_create_identical_profile_is_idempotent(self) -> None:
        profile = self.make_profile()

        first = self.repository.create_if_absent(profile)
        second = self.repository.create_if_absent(profile)

        self.assertEqual(first, profile)
        self.assertEqual(second, profile)

    def test_different_configuration_for_same_identity_raises_value_error(
        self,
    ) -> None:
        original = self.make_profile(max_width=1920)
        conflicting = self.make_profile(max_width=1280)

        self.repository.create_if_absent(original)

        with self.assertRaises(ValueError):
            self.repository.create_if_absent(conflicting)

        self.assertEqual(
            self.repository.get("standard", "1"),
            original,
        )

    def test_different_versions_can_coexist(self) -> None:
        first_version = self.make_profile(version="1", max_width=1920)
        second_version = self.make_profile(version="2", max_width=1280)

        self.repository.create_if_absent(first_version)
        self.repository.create_if_absent(second_version)

        self.assertEqual(
            self.repository.get("standard", "1"),
            first_version,
        )
        self.assertEqual(
            self.repository.get("standard", "2"),
            second_version,
        )

    def test_fraction_is_preserved_exactly(self) -> None:
        profile = self.make_profile()

        self.repository.create_if_absent(profile)
        retrieved = self.repository.get("standard", "1")

        self.assertIsNotNone(retrieved)
        self.assertEqual(
            retrieved.max_frame_rate,
            Fraction(30000, 1001),
        )
        self.assertEqual(
            retrieved.max_frame_rate.numerator,
            30000,
        )
        self.assertEqual(
            retrieved.max_frame_rate.denominator,
            1001,
        )

    def test_optional_audio_fields_are_preserved(self) -> None:
        profile = self.make_profile(
            audio_codec=None,
            audio_sample_rate_hz=None,
        )

        self.repository.create_if_absent(profile)
        retrieved = self.repository.get("standard", "1")

        self.assertEqual(retrieved, profile)
        self.assertIsNone(retrieved.audio_codec)
        self.assertIsNone(retrieved.audio_sample_rate_hz)

    def test_profile_survives_database_reinitialization(self) -> None:
        profile = self.make_profile()
        self.repository.create_if_absent(profile)

        reopened_database = SQLiteDatabase(self.database_path)
        reopened_database.initialize()
        reopened_repository = SQLiteNormalizationProfileRepository(
            reopened_database
        )

        self.assertEqual(
            reopened_repository.get("standard", "1"),
            profile,
        )


if __name__ == "__main__":
    unittest.main()
