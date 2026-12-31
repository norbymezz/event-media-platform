
import json
import unittest
from datetime import datetime, timezone
from fractions import Fraction
from uuid import uuid4

from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    Authorization,
    MediaAsset,
    MediaTechnicalMetadata,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationProfile,
    NormalizationValidationReport,
    NormalizationValidationStatus,
    Participation,
    VideoStreamMetadata,
)
from event_media_platform.infrastructure.serialization import (
    authorization_from_dict,
    authorization_to_dict,
    media_asset_from_dict,
    media_asset_to_dict,
    normalization_check_from_dict,
    normalization_check_to_dict,
    normalization_profile_from_dict,
    normalization_profile_to_dict,
    normalization_validation_report_from_dict,
    normalization_validation_report_to_dict,
    participation_from_dict,
    participation_to_dict,
    video_stream_metadata_from_dict,
    video_stream_metadata_to_dict,
)


class TestSerialization(unittest.TestCase):
    def setUp(self):
        self.timestamp = datetime(
            2026, 12, 25, 18, 30, tzinfo=timezone.utc
        )

    def assert_json_round_trip(self, entity, to_dict, from_dict):
        serialized = to_dict(entity)

        # Verifica que la representación sea JSON válido.
        encoded = json.dumps(serialized)
        decoded = json.loads(encoded)

        restored = from_dict(decoded)

        self.assertEqual(restored, entity)

    def test_normalization_profile_round_trip(self):
        profile = NormalizationProfile(
            profile_id="CANONICAL_VIDEO",
            version="1.0",
            container="mp4",
            video_codec="h264",
            pixel_format="yuv420p",
            bit_depth=8,
            max_width=1920,
            max_height=1080,
            max_frame_rate=Fraction(30000, 1001),
            audio_codec="aac",
            audio_sample_rate_hz=48000,
        )

        serialized = normalization_profile_to_dict(profile)

        self.assertEqual(
            serialized["max_frame_rate_numerator"], 30000
        )
        self.assertEqual(
            serialized["max_frame_rate_denominator"], 1001
        )

        self.assert_json_round_trip(
            profile,
            normalization_profile_to_dict,
            normalization_profile_from_dict,
        )

    def test_normalization_profile_without_audio_round_trip(self):
        profile = NormalizationProfile(
            profile_id="VIDEO_ONLY",
            version="1.0",
            container="mp4",
            video_codec="h264",
            pixel_format="yuv420p",
            bit_depth=8,
            max_width=1920,
            max_height=1080,
            max_frame_rate=Fraction(30, 1),
        )

        serialized = normalization_profile_to_dict(profile)

        self.assertIsNone(serialized["audio_codec"])
        self.assertIsNone(serialized["audio_sample_rate_hz"])

        self.assert_json_round_trip(
            profile,
            normalization_profile_to_dict,
            normalization_profile_from_dict,
        )

    def test_participation_round_trip(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
        )

        self.assert_json_round_trip(
            entity, participation_to_dict, participation_from_dict
        )

    def test_superseded_participation_round_trip(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
            is_current=False,
            superseded_by=uuid4(),
        )

        self.assert_json_round_trip(
            entity, participation_to_dict, participation_from_dict
        )

    def test_participation_serializes_current_state(self):
        entity = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
        )

        serialized = participation_to_dict(entity)

        self.assertTrue(serialized["is_current"])
        self.assertIsNone(serialized["superseded_by"])

    def test_authorization_round_trip(self):
        entity = Authorization(
            id=uuid4(),
            participation_id=uuid4(),
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
            recorded_at=self.timestamp,
            decision_sequence=1,
        )

        self.assert_json_round_trip(
            entity, authorization_to_dict, authorization_from_dict
        )

    def test_media_asset_round_trip(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="VIDEO_COMPOSITION",
            created_at=self.timestamp,
            derived_from=(uuid4(), uuid4()),
        )

        self.assert_json_round_trip(
            entity, media_asset_to_dict, media_asset_from_dict
        )

    def test_media_asset_without_sources(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=self.timestamp,
        )

        serialized = media_asset_to_dict(entity)

        self.assertEqual(serialized["derived_from"], [])
        self.assertEqual(media_asset_from_dict(serialized), entity)

    def test_serialized_values_use_json_types(self):
        participation = Participation(
            id=uuid4(),
            function_id=uuid4(),
            browser_reference="browser-reference-123",
            table_reference="Mesa 12",
            created_at=self.timestamp,
        )

        serialized = participation_to_dict(participation)

        self.assertIsInstance(serialized["id"], str)
        self.assertIsInstance(serialized["function_id"], str)
        self.assertIsInstance(serialized["created_at"], str)

    def test_media_asset_with_technical_metadata_round_trip(self):
        metadata = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
                pixel_format="yuv420p",
                bit_depth=8,
                display_rotation_degrees=0,
            ),
            audio=AudioStreamMetadata(
                codec="aac",
                sample_rate_hz=48000,
            ),
        )

        entity = MediaAsset(
            id=uuid4(),
            provenance="SYSTEM_GENERATED",
            created_at=self.timestamp,
            derived_from=(uuid4(),),
            technical_metadata=metadata,
            normalization_profile_id="standard-video",
            normalization_profile_version="1.0",
        )

        self.assert_json_round_trip(
            entity, media_asset_to_dict, media_asset_from_dict
        )

    def test_media_asset_with_video_only_metadata(self):
        metadata = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=30.0,
            video=VideoStreamMetadata(
                codec="h264",
                width=1280,
                height=720,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
            ),
        )

        entity = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=self.timestamp,
            technical_metadata=metadata,
        )

        restored = media_asset_from_dict(media_asset_to_dict(entity))

        self.assertEqual(restored, entity)
        self.assertIsNotNone(restored.technical_metadata.video)
        self.assertIsNone(restored.technical_metadata.audio)

    def test_media_technical_metadata_rejects_missing_video(self):
        with self.assertRaises(TypeError):
            MediaTechnicalMetadata(
                container="mp4",
                duration_seconds=30.0,
                video=None,
            )

    def test_media_asset_without_technical_metadata(self):
        entity = MediaAsset(
            id=uuid4(),
            provenance="SPECTATOR_UPLOAD",
            created_at=self.timestamp,
        )

        serialized = media_asset_to_dict(entity)

        self.assertIsNone(serialized["technical_metadata"])
        self.assertIsNone(serialized["normalization_profile_version"])
        self.assertEqual(media_asset_from_dict(serialized), entity)

    def test_normalized_media_asset_requires_source_asset(self):
        metadata = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=30.0,
            video=VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
            ),
        )

        with self.assertRaisesRegex(ValueError, "derivar de al menos un activo"):
            MediaAsset(
                id=uuid4(),
                provenance="SYSTEM_GENERATED",
                created_at=self.timestamp,
                technical_metadata=metadata,
                normalization_profile_id="standard-video",
                normalization_profile_version="1.0",
            )


    def test_video_metadata_with_unknown_pixel_format_and_bit_depth(self):
        metadata = VideoStreamMetadata(
            codec="h264",
            width=1920,
            height=1080,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
        )

        self.assertIsNone(metadata.pixel_format)
        self.assertIsNone(metadata.bit_depth)
        self.assertEqual(metadata.display_rotation_degrees, 0)

        serialized = media_asset_to_dict(
            MediaAsset(
                id=uuid4(),
                provenance="SPECTATOR_UPLOAD",
                created_at=self.timestamp,
                technical_metadata=MediaTechnicalMetadata(
                    container="mp4",
                    duration_seconds=10.0,
                    video=metadata,
                ),
            )
        )

        restored = media_asset_from_dict(serialized)

        self.assertEqual(
            restored.technical_metadata.video,
            metadata,
        )

    def test_video_metadata_preserves_display_rotation(self):
        metadata = VideoStreamMetadata(
            codec="h264",
            width=1920,
            height=1080,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
            pixel_format="yuv420p",
            bit_depth=8,
            display_rotation_degrees=90,
        )

        self.assertEqual(metadata.display_rotation_degrees, 90)

    def test_video_metadata_rejects_invalid_rotation(self):
        with self.assertRaises(ValueError):
            VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
                display_rotation_degrees=45,
            )

    def test_video_metadata_rejects_invalid_bit_depth(self):
        with self.assertRaises(ValueError):
            VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
                bit_depth=0,
            )

    def test_video_metadata_with_sample_aspect_ratio(self):
        metadata = VideoStreamMetadata(
            codec="h264",
            width=1440,
            height=1080,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
            sample_aspect_ratio_numerator=4,
            sample_aspect_ratio_denominator=3,
        )

        self.assertEqual(metadata.sample_aspect_ratio_numerator, 4)
        self.assertEqual(metadata.sample_aspect_ratio_denominator, 3)

    def test_video_metadata_allows_unknown_sample_aspect_ratio(self):
        metadata = VideoStreamMetadata(
            codec="h264",
            width=1920,
            height=1080,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
        )

        self.assertIsNone(metadata.sample_aspect_ratio_numerator)
        self.assertIsNone(metadata.sample_aspect_ratio_denominator)

    def test_video_metadata_rejects_incomplete_sample_aspect_ratio(self):
        with self.assertRaises(ValueError):
            VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
                sample_aspect_ratio_numerator=4,
            )

    def test_video_metadata_rejects_invalid_sample_aspect_ratio(self):
        with self.assertRaises(ValueError):
            VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
                sample_aspect_ratio_numerator=0,
                sample_aspect_ratio_denominator=1,
            )

    def test_video_metadata_rejects_non_integer_sample_aspect_ratio(self):
        with self.assertRaises(TypeError):
            VideoStreamMetadata(
                codec="h264",
                width=1920,
                height=1080,
                frame_rate_numerator=30,
                frame_rate_denominator=1,
                sample_aspect_ratio_numerator=4.0,
                sample_aspect_ratio_denominator=3,
            )

    def test_video_metadata_round_trip_with_sample_aspect_ratio(self):
        metadata = VideoStreamMetadata(
            codec="h264",
            width=720,
            height=576,
            frame_rate_numerator=25,
            frame_rate_denominator=1,
            sample_aspect_ratio_numerator=16,
            sample_aspect_ratio_denominator=15,
        )

        serialized = video_stream_metadata_to_dict(metadata)
        restored = video_stream_metadata_from_dict(serialized)

        self.assertEqual(
            serialized["sample_aspect_ratio_numerator"], 16
        )
        self.assertEqual(
            serialized["sample_aspect_ratio_denominator"], 15
        )
        self.assertEqual(restored, metadata)

    def test_video_metadata_round_trip_with_unknown_sample_aspect_ratio(self):
        metadata = VideoStreamMetadata(
            codec="h264",
            width=1920,
            height=1080,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
        )

        serialized = video_stream_metadata_to_dict(metadata)
        restored = video_stream_metadata_from_dict(serialized)

        self.assertIsNone(
            serialized["sample_aspect_ratio_numerator"]
        )
        self.assertIsNone(
            serialized["sample_aspect_ratio_denominator"]
        )
        self.assertEqual(restored, metadata)

    def test_video_metadata_deserializes_legacy_data_without_sample_aspect_ratio(
        self,
    ):
        legacy_data = {
            "codec": "h264",
            "width": 1920,
            "height": 1080,
            "frame_rate_numerator": 30,
            "frame_rate_denominator": 1,
        }

        restored = video_stream_metadata_from_dict(legacy_data)

        self.assertIsNone(
            restored.sample_aspect_ratio_numerator
        )
        self.assertIsNone(
            restored.sample_aspect_ratio_denominator
        )
        self.assertEqual(restored.display_rotation_degrees, 0)

    def test_normalization_check_round_trip(self):
        check = NormalizationCheck(
            criterion_id="VIDEO_CODEC",
            status=NormalizationCheckStatus.INDETERMINATE,
            expected="h264",
            observed=None,
            reason="No se pudo determinar el codec.",
        )

        serialized = normalization_check_to_dict(check)
        restored = normalization_check_from_dict(
            json.loads(json.dumps(serialized))
        )

        self.assertEqual(restored, check)
        self.assertEqual(serialized["status"], "INDETERMINATE")

    def test_normalization_validation_report_round_trip(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                NormalizationCheck(
                    criterion_id="VIDEO_CODEC",
                    status=NormalizationCheckStatus.PASS,
                    expected="h264",
                    observed="h264",
                ),
                NormalizationCheck(
                    criterion_id="PIXEL_FORMAT",
                    status=NormalizationCheckStatus.FAIL,
                    expected="yuv420p",
                    observed="yuv422p",
                    reason="El formato no coincide con el perfil.",
                ),
                NormalizationCheck(
                    criterion_id="AUDIO_SAMPLE_RATE",
                    status=NormalizationCheckStatus.NOT_APPLICABLE,
                    expected=None,
                    observed=None,
                    reason="No corresponde a este flujo.",
                ),
            ),
        )

        serialized = normalization_validation_report_to_dict(report)

        self.assertNotIn("status", serialized)
        self.assertEqual(len(serialized["checks"]), 3)

        restored = normalization_validation_report_from_dict(
            json.loads(json.dumps(serialized))
        )

        self.assertEqual(restored, report)
        self.assertEqual(
            restored.status,
            NormalizationValidationStatus.NON_COMPLIANT,
        )

    def test_normalization_report_recalculates_indeterminate_status(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                NormalizationCheck(
                    criterion_id="VIDEO_CODEC",
                    status=NormalizationCheckStatus.PASS,
                ),
                NormalizationCheck(
                    criterion_id="AUDIO_CODEC",
                    status=NormalizationCheckStatus.INDETERMINATE,
                    reason="No se pudo inspeccionar el audio.",
                ),
            ),
        )

        restored = normalization_validation_report_from_dict(
            json.loads(
                json.dumps(normalization_validation_report_to_dict(report))
            )
        )

        self.assertEqual(
            restored.status,
            NormalizationValidationStatus.INDETERMINATE,
        )

    def test_normalization_report_recalculates_compliant_status(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                NormalizationCheck(
                    criterion_id="VIDEO_CODEC",
                    status=NormalizationCheckStatus.PASS,
                ),
                NormalizationCheck(
                    criterion_id="AUDIO_CODEC",
                    status=NormalizationCheckStatus.NOT_APPLICABLE,
                    reason="El perfil no exige audio.",
                ),
            ),
        )

        restored = normalization_validation_report_from_dict(
            json.loads(
                json.dumps(normalization_validation_report_to_dict(report))
            )
        )

        self.assertEqual(
            restored.status,
            NormalizationValidationStatus.COMPLIANT,
        )


if __name__ == "__main__":
    unittest.main()
