
import unittest
from dataclasses import FrozenInstanceError
from fractions import Fraction

from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    MediaTechnicalMetadata,
    NormalizationExecutionResult,
    NormalizationProfile,
    NormalizationResult,
    MediaNormalizationResult,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationExecutionStatus,
    NormalizationValidationReport,
    NormalizationValidationStatus,
    VideoStreamMetadata,
)


class TestNormalizationProfile(unittest.TestCase):
    def setUp(self):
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

    def test_creates_valid_profile(self):
        self.assertEqual(self.profile.profile_id, "CANONICAL_VIDEO")
        self.assertEqual(self.profile.version, "1.0")
        self.assertEqual(self.profile.container, "mp4")
        self.assertEqual(self.profile.video_codec, "h264")
        self.assertEqual(self.profile.pixel_format, "yuv420p")
        self.assertEqual(self.profile.bit_depth, 8)
        self.assertEqual(self.profile.max_width, 1920)
        self.assertEqual(self.profile.max_height, 1080)
        self.assertEqual(self.profile.max_frame_rate, Fraction(30, 1))
        self.assertEqual(self.profile.audio_codec, "aac")
        self.assertEqual(self.profile.audio_sample_rate_hz, 48000)

    def test_allows_profile_without_audio_requirements(self):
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

        self.assertIsNone(profile.audio_codec)
        self.assertIsNone(profile.audio_sample_rate_hz)

    def test_rejects_empty_profile_id(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id=" ",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=1920,
                max_height=1080,
                max_frame_rate=Fraction(30, 1),
            )

    def test_rejects_invalid_dimensions(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=0,
                max_height=1080,
                max_frame_rate=Fraction(30, 1),
            )

    def test_rejects_invalid_bit_depth(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=0,
                max_width=1920,
                max_height=1080,
                max_frame_rate=Fraction(30, 1),
            )

    def test_rejects_invalid_frame_rate(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=1920,
                max_height=1080,
                max_frame_rate=Fraction(0, 1),
            )

    def test_rejects_non_fraction_frame_rate(self):
        with self.assertRaises(TypeError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=1920,
                max_height=1080,
                max_frame_rate=30,
            )

    def test_rejects_incomplete_audio_configuration(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=1920,
                max_height=1080,
                max_frame_rate=Fraction(30, 1),
                audio_codec="aac",
            )

    def test_rejects_invalid_audio_sample_rate(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=1920,
                max_height=1080,
                max_frame_rate=Fraction(30, 1),
                audio_codec="aac",
                audio_sample_rate_hz=0,
            )

    def test_rejects_unsupported_orientation_policy(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=1920,
                max_height=1080,
                max_frame_rate=Fraction(30, 1),
                orientation_policy="IGNORE",
            )

    def test_rejects_unsupported_scaling_policy(self):
        with self.assertRaises(ValueError):
            NormalizationProfile(
                profile_id="TEST",
                version="1.0",
                container="mp4",
                video_codec="h264",
                pixel_format="yuv420p",
                bit_depth=8,
                max_width=1920,
                max_height=1080,
                max_frame_rate=Fraction(30, 1),
                scaling_policy="STRETCH",
            )

    def test_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            self.profile.version = "2.0"


class TestNormalizationResult(unittest.TestCase):
    def setUp(self):
        self.source_metadata = MediaTechnicalMetadata(
            container="mov",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="hevc",
                width=3840,
                height=2160,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
            ),
            audio=AudioStreamMetadata(
                codec="pcm_s16le",
                sample_rate_hz=44100,
            ),
        )

        self.output_metadata = MediaTechnicalMetadata(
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

    def test_creates_valid_result(self):
        result = NormalizationResult(
            content=b"normalized-video-content",
            source_metadata=self.source_metadata,
            output_metadata=self.output_metadata,
        )

        self.assertEqual(result.content, b"normalized-video-content")
        self.assertEqual(result.source_metadata, self.source_metadata)
        self.assertEqual(result.output_metadata, self.output_metadata)

    def test_rejects_empty_content(self):
        with self.assertRaises(ValueError):
            NormalizationResult(
                content=b"",
                source_metadata=self.source_metadata,
                output_metadata=self.output_metadata,
            )

    def test_rejects_non_bytes_content(self):
        with self.assertRaises(TypeError):
            NormalizationResult(
                content="normalized-video-content",
                source_metadata=self.source_metadata,
                output_metadata=self.output_metadata,
            )

    def test_rejects_invalid_source_metadata(self):
        with self.assertRaises(TypeError):
            NormalizationResult(
                content=b"normalized-video-content",
                source_metadata=None,
                output_metadata=self.output_metadata,
            )

    def test_rejects_invalid_output_metadata(self):
        with self.assertRaises(TypeError):
            NormalizationResult(
                content=b"normalized-video-content",
                source_metadata=self.source_metadata,
                output_metadata=None,
            )

    def test_is_immutable(self):
        result = NormalizationResult(
            content=b"normalized-video-content",
            source_metadata=self.source_metadata,
            output_metadata=self.output_metadata,
        )

        with self.assertRaises(FrozenInstanceError):
            result.content = b"modified"


class TestNormalizationExecutionResult(unittest.TestCase):
    def setUp(self):
        source_metadata = MediaTechnicalMetadata(
            container="mov",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="hevc",
                width=3840,
                height=2160,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
            ),
        )

        output_metadata = MediaTechnicalMetadata(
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
            ),
        )

        self.normalization_result = NormalizationResult(
            content=b"normalized-video-content",
            source_metadata=source_metadata,
            output_metadata=output_metadata,
        )

    def test_creates_completed_result(self):
        result = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.COMPLETED,
            normalization_result=self.normalization_result,
        )

        self.assertEqual(
            result.status,
            NormalizationExecutionStatus.COMPLETED,
        )
        self.assertEqual(
            result.normalization_result,
            self.normalization_result,
        )
        self.assertIsNone(result.failure_reason)

    def test_creates_failed_result(self):
        result = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.FAILED,
            failure_reason="Output inspection failed",
        )

        self.assertEqual(
            result.status,
            NormalizationExecutionStatus.FAILED,
        )
        self.assertIsNone(result.normalization_result)
        self.assertEqual(
            result.failure_reason,
            "Output inspection failed",
        )

    def test_completed_requires_normalization_result(self):
        with self.assertRaises(ValueError):
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.COMPLETED,
            )

    def test_completed_rejects_failure_reason(self):
        with self.assertRaises(ValueError):
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.COMPLETED,
                normalization_result=self.normalization_result,
                failure_reason="Unexpected failure",
            )

    def test_failed_rejects_normalization_result(self):
        with self.assertRaises(ValueError):
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.FAILED,
                normalization_result=self.normalization_result,
                failure_reason="Transformation failed",
            )

    def test_failed_requires_failure_reason(self):
        with self.assertRaises(ValueError):
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.FAILED,
            )

    def test_rejects_invalid_status(self):
        with self.assertRaises(TypeError):
            NormalizationExecutionResult(status="COMPLETED")

    def test_rejects_invalid_normalization_result(self):
        with self.assertRaises(TypeError):
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.COMPLETED,
                normalization_result="invalid",
            )

    def test_is_immutable(self):
        result = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.COMPLETED,
            normalization_result=self.normalization_result,
        )

        with self.assertRaises(FrozenInstanceError):
            result.status = NormalizationExecutionStatus.FAILED


class TestNormalizationValidationReport(unittest.TestCase):
    def make_check(self, criterion_id, status):
        return NormalizationCheck(
            criterion_id=criterion_id,
            status=status,
        )

    def test_all_pass_is_compliant(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                self.make_check("container", NormalizationCheckStatus.PASS),
                self.make_check("video_codec", NormalizationCheckStatus.PASS),
            ),
        )

        self.assertEqual(
            report.status,
            NormalizationValidationStatus.COMPLIANT,
        )

    def test_any_fail_is_non_compliant(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                self.make_check("container", NormalizationCheckStatus.PASS),
                self.make_check("video_codec", NormalizationCheckStatus.FAIL),
                self.make_check(
                    "frame_rate",
                    NormalizationCheckStatus.INDETERMINATE,
                ),
            ),
        )

        self.assertEqual(
            report.status,
            NormalizationValidationStatus.NON_COMPLIANT,
        )

    def test_indeterminate_without_fail_is_indeterminate(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                self.make_check("container", NormalizationCheckStatus.PASS),
                self.make_check(
                    "display_aspect_ratio",
                    NormalizationCheckStatus.INDETERMINATE,
                ),
            ),
        )

        self.assertEqual(
            report.status,
            NormalizationValidationStatus.INDETERMINATE,
        )

    def test_not_applicable_does_not_prevent_compliance(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                self.make_check("container", NormalizationCheckStatus.PASS),
                self.make_check(
                    "audio_codec",
                    NormalizationCheckStatus.NOT_APPLICABLE,
                ),
            ),
        )

        self.assertEqual(
            report.status,
            NormalizationValidationStatus.COMPLIANT,
        )

    def test_fail_takes_precedence_over_indeterminate(self):
        report = NormalizationValidationReport(
            profile_id="CANONICAL_VIDEO",
            profile_version="1.0",
            checks=(
                self.make_check(
                    "display_aspect_ratio",
                    NormalizationCheckStatus.INDETERMINATE,
                ),
                self.make_check("video_codec", NormalizationCheckStatus.FAIL),
            ),
        )

        self.assertEqual(
            report.status,
            NormalizationValidationStatus.NON_COMPLIANT,
        )

    def test_rejects_empty_checks(self):
        with self.assertRaises(ValueError):
            NormalizationValidationReport(
                profile_id="CANONICAL_VIDEO",
                profile_version="1.0",
                checks=(),
            )

    def test_rejects_duplicate_criteria(self):
        with self.assertRaises(ValueError):
            NormalizationValidationReport(
                profile_id="CANONICAL_VIDEO",
                profile_version="1.0",
                checks=(
                    self.make_check("container", NormalizationCheckStatus.PASS),
                    self.make_check("container", NormalizationCheckStatus.FAIL),
                ),
            )

    def test_rejects_non_tuple_checks(self):
        with self.assertRaises(TypeError):
            NormalizationValidationReport(
                profile_id="CANONICAL_VIDEO",
                profile_version="1.0",
                checks=[
                    self.make_check("container", NormalizationCheckStatus.PASS)
                ],
            )


class TestMediaNormalizationResult(unittest.TestCase):
    def setUp(self):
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

    def test_completed_execution_requires_report(self):
        execution = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.COMPLETED,
            normalization_result=NormalizationResult(
                content=b"normalized-video",
                source_metadata=MediaTechnicalMetadata(
                    container="mov",
                    duration_seconds=10,
                    video=VideoStreamMetadata(
                        codec="hevc",
                        width=1920,
                        height=1080,
                        frame_rate_numerator=30,
                        frame_rate_denominator=1,
                    ),
                ),
                output_metadata=MediaTechnicalMetadata(
                    container="mp4",
                    duration_seconds=10,
                    video=VideoStreamMetadata(
                        codec="h264",
                        width=1920,
                        height=1080,
                        frame_rate_numerator=30,
                        frame_rate_denominator=1,
                    ),
                ),
            ),
        )

        result = MediaNormalizationResult(
            execution=execution,
            validation_report=self.report,
        )

        self.assertIs(result.execution, execution)
        self.assertIs(result.validation_report, self.report)

    def test_rejects_completed_execution_without_report(self):
        execution = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.COMPLETED,
            normalization_result=NormalizationResult(
                content=b"normalized-video",
                source_metadata=MediaTechnicalMetadata(
                    container="mov",
                    duration_seconds=10,
                    video=VideoStreamMetadata(
                        codec="hevc",
                        width=1920,
                        height=1080,
                        frame_rate_numerator=30,
                        frame_rate_denominator=1,
                    ),
                ),
                output_metadata=MediaTechnicalMetadata(
                    container="mp4",
                    duration_seconds=10,
                    video=VideoStreamMetadata(
                        codec="h264",
                        width=1920,
                        height=1080,
                        frame_rate_numerator=30,
                        frame_rate_denominator=1,
                    ),
                ),
            ),
        )

        with self.assertRaises(ValueError):
            MediaNormalizationResult(execution=execution)

    def test_failed_execution_does_not_have_report(self):
        execution = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.FAILED,
            failure_reason="Transformation failed",
        )

        result = MediaNormalizationResult(execution=execution)

        self.assertIsNone(result.validation_report)

    def test_rejects_report_for_failed_execution(self):
        execution = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.FAILED,
            failure_reason="Transformation failed",
        )

        with self.assertRaises(ValueError):
            MediaNormalizationResult(
                execution=execution,
                validation_report=self.report,
            )


if __name__ == "__main__":
    unittest.main()
