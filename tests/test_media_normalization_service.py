import unittest
from fractions import Fraction
from unittest.mock import Mock

from event_media_platform.application.media_normalization_service import (
    MediaNormalizationService,
)
from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    MediaNormalizationResult,
    MediaTechnicalMetadata,
    NormalizationCheckStatus,
    NormalizationExecutionResult,
    NormalizationExecutionStatus,
    NormalizationProfile,
    NormalizationResult,
    NormalizationValidationStatus,
    VideoStreamMetadata,
)


class TestMediaNormalizationService(unittest.TestCase):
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

        self.source_metadata = MediaTechnicalMetadata(
            container="mov",
            duration_seconds=12.5,
            video=VideoStreamMetadata(
                codec="hevc",
                width=1920,
                height=1080,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
                pixel_format="yuv420p",
                bit_depth=8,
                sample_aspect_ratio_numerator=1,
                sample_aspect_ratio_denominator=1,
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
                width=1280,
                height=720,
                frame_rate_numerator=30000,
                frame_rate_denominator=1001,
                pixel_format="yuv420p",
                bit_depth=8,
                sample_aspect_ratio_numerator=1,
                sample_aspect_ratio_denominator=1,
            ),
            audio=AudioStreamMetadata(
                codec="aac",
                sample_rate_hz=48000,
            ),
        )

        self.normalization_result = NormalizationResult(
            content=b"normalized-video-content",
            source_metadata=self.source_metadata,
            output_metadata=self.output_metadata,
        )

        self.normalizer = Mock()
        self.normalizer.normalize.return_value = NormalizationExecutionResult(
            status=NormalizationExecutionStatus.COMPLETED,
            normalization_result=self.normalization_result,
        )

        self.service = MediaNormalizationService(self.normalizer)

    def normalize(self):
        return self.service.normalize(
            b"source-video-content",
            self.profile,
        )

    @staticmethod
    def get_check(report, criterion_id):
        return next(
            check
            for check in report.checks
            if check.criterion_id == criterion_id
        )

    def test_compliant_output_produces_compliant_report(self):
        result = self.normalize()

        self.assertIsInstance(result, MediaNormalizationResult)
        self.assertEqual(
            result.validation_report.status,
            NormalizationValidationStatus.COMPLIANT,
        )

    def test_execution_is_delegated_to_normalizer(self):
        self.normalize()

        self.normalizer.normalize.assert_called_once_with(
            b"source-video-content",
            self.profile,
        )

    def test_report_contains_all_validation_criteria(self):
        result = self.normalize()

        criterion_ids = {
            check.criterion_id
            for check in result.validation_report.checks
        }

        self.assertEqual(
            criterion_ids,
            {
                "container",
                "video_codec",
                "pixel_format",
                "bit_depth",
                "maximum_dimensions",
                "frame_rate",
                "orientation_applied",
                "display_aspect_ratio",
                "no_upscaling",
                "audio_presence",
                "audio_codec",
                "audio_sample_rate",
            },
        )

    def test_container_mismatch_is_non_compliant(self):
        output = MediaTechnicalMetadata(
            container="avi",
            duration_seconds=12.5,
            video=self.output_metadata.video,
            audio=self.output_metadata.audio,
        )
        self.set_output_metadata(output)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "container",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)
        self.assertEqual(
            result.validation_report.status,
            NormalizationValidationStatus.NON_COMPLIANT,
        )

    def test_unknown_pixel_format_is_indeterminate(self):
        video = VideoStreamMetadata(
            codec="h264",
            width=1280,
            height=720,
            frame_rate_numerator=30000,
            frame_rate_denominator=1001,
            pixel_format=None,
            bit_depth=8,
        )
        self.set_output_video(video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "pixel_format",
        )

        self.assertEqual(
            check.status,
            NormalizationCheckStatus.INDETERMINATE,
        )
        self.assertEqual(
            result.validation_report.status,
            NormalizationValidationStatus.INDETERMINATE,
        )

    def test_unknown_bit_depth_is_indeterminate(self):
        video = VideoStreamMetadata(
            codec="h264",
            width=1280,
            height=720,
            frame_rate_numerator=30000,
            frame_rate_denominator=1001,
            pixel_format="yuv420p",
            bit_depth=None,
        )
        self.set_output_video(video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "bit_depth",
        )

        self.assertEqual(
            check.status,
            NormalizationCheckStatus.INDETERMINATE,
        )

    def test_frame_rate_is_compared_exactly(self):
        video = VideoStreamMetadata(
            codec="h264",
            width=1280,
            height=720,
            frame_rate_numerator=30000,
            frame_rate_denominator=1001,
            pixel_format="yuv420p",
            bit_depth=8,
        )
        self.set_output_video(video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "frame_rate",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.PASS)
        self.assertEqual(check.observed, "30000/1001")

    def test_frame_rate_above_limit_fails(self):
        video = VideoStreamMetadata(
            codec="h264",
            width=1280,
            height=720,
            frame_rate_numerator=60,
            frame_rate_denominator=1,
            pixel_format="yuv420p",
            bit_depth=8,
        )
        self.set_output_video(video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "frame_rate",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)

    def test_maximum_dimensions_use_oriented_geometry(self):
        video = VideoStreamMetadata(
            codec="h264",
            width=1080,
            height=1920,
            frame_rate_numerator=30000,
            frame_rate_denominator=1001,
            pixel_format="yuv420p",
            bit_depth=8,
            display_rotation_degrees=90,
        )
        self.set_output_video(video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "maximum_dimensions",
        )

        # La geometría presentada es 1920x1080, aunque el raster
        # codificado sea 1080x1920.
        self.assertEqual(check.status, NormalizationCheckStatus.PASS)
        self.assertEqual(check.observed, "1920x1080")

    def test_residual_output_rotation_fails(self):
        video = VideoStreamMetadata(
            codec="h264",
            width=1280,
            height=720,
            frame_rate_numerator=30000,
            frame_rate_denominator=1001,
            pixel_format="yuv420p",
            bit_depth=8,
            display_rotation_degrees=90,
        )
        self.set_output_video(video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "orientation_applied",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)

    def test_missing_sample_aspect_ratio_is_indeterminate(self):
        source_video = VideoStreamMetadata(
            codec="hevc",
            width=1920,
            height=1080,
            frame_rate_numerator=30000,
            frame_rate_denominator=1001,
        )
        self.set_source_video(source_video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "display_aspect_ratio",
        )

        self.assertEqual(
            check.status,
            NormalizationCheckStatus.INDETERMINATE,
        )

    def test_dar_is_preserved_when_rotation_changes_geometry(self):
        source_video = VideoStreamMetadata(
            codec="hevc",
            width=720,
            height=576,
            frame_rate_numerator=25,
            frame_rate_denominator=1,
            display_rotation_degrees=90,
            sample_aspect_ratio_numerator=16,
            sample_aspect_ratio_denominator=15,
        )

        output_video = VideoStreamMetadata(
            codec="h264",
            width=576,
            height=720,
            frame_rate_numerator=25,
            frame_rate_denominator=1,
            pixel_format="yuv420p",
            bit_depth=8,
            display_rotation_degrees=0,
            sample_aspect_ratio_numerator=15,
            sample_aspect_ratio_denominator=16,
        )

        self.set_source_video(source_video)
        self.set_output_video(output_video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "display_aspect_ratio",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.PASS)
        self.assertEqual(check.expected, "3/4")
        self.assertEqual(check.observed, "3/4")

    def test_changed_dar_fails(self):
        source_video = VideoStreamMetadata(
            codec="hevc",
            width=1920,
            height=1080,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
            sample_aspect_ratio_numerator=1,
            sample_aspect_ratio_denominator=1,
        )

        output_video = VideoStreamMetadata(
            codec="h264",
            width=1280,
            height=720,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
            pixel_format="yuv420p",
            bit_depth=8,
            sample_aspect_ratio_numerator=2,
            sample_aspect_ratio_denominator=1,
        )

        self.set_source_video(source_video)
        self.set_output_video(output_video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "display_aspect_ratio",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)

    def test_upscaling_fails(self):
        source_video = VideoStreamMetadata(
            codec="hevc",
            width=1280,
            height=720,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
        )

        output_video = VideoStreamMetadata(
            codec="h264",
            width=1920,
            height=1080,
            frame_rate_numerator=30,
            frame_rate_denominator=1,
            pixel_format="yuv420p",
            bit_depth=8,
        )

        self.set_source_video(source_video)
        self.set_output_video(output_video)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "no_upscaling",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)

    def test_audio_absence_is_preserved(self):
        source = MediaTechnicalMetadata(
            container="mov",
            duration_seconds=12.5,
            video=self.source_metadata.video,
            audio=None,
        )

        output = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=self.output_metadata.video,
            audio=None,
        )

        self.set_source_metadata(source)
        self.set_output_metadata(output)

        result = self.normalize()

        presence = self.get_check(
            result.validation_report,
            "audio_presence",
        )
        codec = self.get_check(
            result.validation_report,
            "audio_codec",
        )
        sample_rate = self.get_check(
            result.validation_report,
            "audio_sample_rate",
        )

        self.assertEqual(presence.status, NormalizationCheckStatus.PASS)
        self.assertEqual(codec.status, NormalizationCheckStatus.NOT_APPLICABLE)
        self.assertEqual(
            sample_rate.status,
            NormalizationCheckStatus.NOT_APPLICABLE,
        )

    def test_audio_presence_mismatch_fails(self):
        output = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=self.output_metadata.video,
            audio=None,
        )
        self.set_output_metadata(output)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "audio_presence",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)

    def test_audio_requirements_are_not_applied_without_source_audio(self):
        source = MediaTechnicalMetadata(
            container="mov",
            duration_seconds=12.5,
            video=self.source_metadata.video,
            audio=None,
        )

        output = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=self.output_metadata.video,
            audio=None,
        )

        self.set_source_metadata(source)
        self.set_output_metadata(output)

        result = self.normalize()

        codec = self.get_check(
            result.validation_report,
            "audio_codec",
        )
        sample_rate = self.get_check(
            result.validation_report,
            "audio_sample_rate",
        )

        self.assertEqual(codec.status, NormalizationCheckStatus.NOT_APPLICABLE)
        self.assertEqual(
            sample_rate.status,
            NormalizationCheckStatus.NOT_APPLICABLE,
        )

    def test_audio_codec_mismatch_fails(self):
        output = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=self.output_metadata.video,
            audio=AudioStreamMetadata(
                codec="opus",
                sample_rate_hz=48000,
            ),
        )
        self.set_output_metadata(output)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "audio_codec",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)

    def test_audio_sample_rate_mismatch_fails(self):
        output = MediaTechnicalMetadata(
            container="mp4",
            duration_seconds=12.5,
            video=self.output_metadata.video,
            audio=AudioStreamMetadata(
                codec="aac",
                sample_rate_hz=44100,
            ),
        )
        self.set_output_metadata(output)

        result = self.normalize()

        check = self.get_check(
            result.validation_report,
            "audio_sample_rate",
        )

        self.assertEqual(check.status, NormalizationCheckStatus.FAIL)

    def test_profile_without_audio_requirements_does_not_check_codec(self):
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

        self.normalizer.normalize.return_value = (
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.COMPLETED,
                normalization_result=self.normalization_result,
            )
        )

        result = self.service.normalize(
            b"source-video-content",
            profile,
        )

        codec = self.get_check(
            result.validation_report,
            "audio_codec",
        )
        sample_rate = self.get_check(
            result.validation_report,
            "audio_sample_rate",
        )

        self.assertEqual(codec.status, NormalizationCheckStatus.NOT_APPLICABLE)
        self.assertEqual(
            sample_rate.status,
            NormalizationCheckStatus.NOT_APPLICABLE,
        )

    def test_failed_execution_does_not_produce_validation_report(self):
        self.normalizer.normalize.return_value = (
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.FAILED,
                failure_reason="FFmpeg execution failed",
            )
        )

        result = self.normalize()

        self.assertEqual(
            result.execution.status,
            NormalizationExecutionStatus.FAILED,
        )
        self.assertIsNone(result.validation_report)

    def set_source_metadata(self, metadata):
        self.normalization_result = NormalizationResult(
            content=self.normalization_result.content,
            source_metadata=metadata,
            output_metadata=self.normalization_result.output_metadata,
        )
        self.set_execution_result()

    def set_output_metadata(self, metadata):
        self.normalization_result = NormalizationResult(
            content=self.normalization_result.content,
            source_metadata=self.normalization_result.source_metadata,
            output_metadata=metadata,
        )
        self.set_execution_result()

    def set_source_video(self, video):
        metadata = MediaTechnicalMetadata(
            container=self.source_metadata.container,
            duration_seconds=self.source_metadata.duration_seconds,
            video=video,
            audio=self.source_metadata.audio,
        )
        self.set_source_metadata(metadata)

    def set_output_video(self, video):
        metadata = MediaTechnicalMetadata(
            container=self.output_metadata.container,
            duration_seconds=self.output_metadata.duration_seconds,
            video=video,
            audio=self.output_metadata.audio,
        )
        self.set_output_metadata(metadata)

    def set_execution_result(self):
        self.normalizer.normalize.return_value = (
            NormalizationExecutionResult(
                status=NormalizationExecutionStatus.COMPLETED,
                normalization_result=self.normalization_result,
            )
        )


if __name__ == "__main__":
    unittest.main()
