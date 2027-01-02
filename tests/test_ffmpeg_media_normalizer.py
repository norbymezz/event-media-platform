import shutil
import subprocess
import tempfile
import unittest

from fractions import Fraction
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from event_media_platform.application.media_normalization_service import (
    MediaNormalizationService,
)
from event_media_platform.domain.entities import (
    NormalizationExecutionStatus,
    NormalizationProfile,
    NormalizationValidationStatus,
)
from event_media_platform.infrastructure.media.ffmpeg_media_normalizer import (
    FFmpegMediaNormalizer,
)


class FFmpegMediaNormalizerTests(unittest.TestCase):

    def setUp(self):
        self.normalizer = FFmpegMediaNormalizer()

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

    @staticmethod
    def probe_data(
        container,
        video_codec,
        width=640,
        height=360,
        frame_rate="24/1",
        audio=True,
    ):
        streams = [
            {
                "index": 0,
                "codec_type": "video",
                "codec_name": video_codec,
                "width": width,
                "height": height,
                "avg_frame_rate": frame_rate,
                "pix_fmt": "yuv420p",
                "bits_per_raw_sample": "8",
                "sample_aspect_ratio": "1:1",
                "side_data_list": [],
                "disposition": {"attached_pic": 0},
            }
        ]

        if audio:
            streams.append({
                "index": 1,
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
            })

        return {
            "format": {
                "format_name": container,
                "duration": "1.0",
                "tags": {
                    "major_brand": "isom"
                    if container == "mov,mp4,m4a,3gp,3g2,mj2"
                    else "matroska"
                },
            },
            "streams": streams,
        }

    def test_normalizes_and_returns_complete_result(self):
        source = self.probe_data("matroska", "mpeg4")
        output = self.probe_data(
            "mov,mp4,m4a,3gp,3g2,mj2",
            "h264",
        )

        def execute(input_path, output_path, *args):
            output_path.write_bytes(b"normalized-mp4-content")

        with (
            patch.object(
                self.normalizer,
                "_probe",
                side_effect=[source, output],
            ),
            patch.object(
                self.normalizer,
                "_execute_ffmpeg",
                side_effect=execute,
            ),
        ):
            destination = BytesIO()
            result = self.normalizer.normalize(
                BytesIO(b"original-video-content"),
                destination,
                self.profile,
            )

        self.assertEqual(
            result.status,
            NormalizationExecutionStatus.COMPLETED,
        )

        normalized = result.normalization_result

        self.assertIsNotNone(normalized)
        self.assertEqual(
            destination.getvalue(),
            b"normalized-mp4-content",
        )
        self.assertEqual(
            normalized.source_metadata.video.codec,
            "mpeg4",
        )
        self.assertEqual(
            normalized.output_metadata.video.codec,
            "h264",
        )
        self.assertEqual(
            normalized.output_metadata.container,
            "mp4",
        )
        self.assertEqual(
            normalized.output_metadata.audio.codec,
            "aac",
        )

    def test_preserves_absence_of_audio(self):
        source = self.probe_data(
            "matroska",
            "mpeg4",
            audio=False,
        )
        output = self.probe_data(
            "mov,mp4,m4a,3gp,3g2,mj2",
            "h264",
            audio=False,
        )

        def execute(input_path, output_path, *args):
            output_path.write_bytes(b"video-only-mp4")

        with (
            patch.object(
                self.normalizer,
                "_probe",
                side_effect=[source, output],
            ),
            patch.object(
                self.normalizer,
                "_execute_ffmpeg",
                side_effect=execute,
            ),
        ):
            result = self.normalizer.normalize(
                BytesIO(b"original-video"),
                BytesIO(),
                self.profile,
            )

        self.assertEqual(
            result.status,
            NormalizationExecutionStatus.COMPLETED,
        )
        self.assertIsNone(
            result.normalization_result.source_metadata.audio
        )
        self.assertIsNone(
            result.normalization_result.output_metadata.audio
        )

    def test_returns_failed_when_ffmpeg_fails(self):
        source = self.probe_data("matroska", "mpeg4")

        with (
            patch.object(
                self.normalizer,
                "_probe",
                return_value=source,
            ),
            patch.object(
                self.normalizer,
                "_execute_ffmpeg",
                side_effect=RuntimeError("FFmpeg test failure"),
            ),
        ):
            result = self.normalizer.normalize(
                BytesIO(b"original-video"),
                BytesIO(),
                self.profile,
            )

        self.assertEqual(
            result.status,
            NormalizationExecutionStatus.FAILED,
        )
        self.assertIn(
            "FFmpeg test failure",
            result.failure_reason,
        )
        self.assertIsNone(result.normalization_result)

    def test_returns_failed_when_normalized_output_is_empty(self):
        source = self.probe_data("matroska", "mpeg4")
        destination = BytesIO()

        def execute(input_path, output_path, *args):
            output_path.write_bytes(b"")

        with (
            patch.object(
                self.normalizer,
                "_probe",
                return_value=source,
            ) as probe,
            patch.object(
                self.normalizer,
                "_execute_ffmpeg",
                side_effect=execute,
            ),
        ):
            result = self.normalizer.normalize(
                BytesIO(b"original-video"),
                destination,
                self.profile,
            )

        self.assertEqual(
            result.status,
            NormalizationExecutionStatus.FAILED,
        )
        self.assertIn(
            "FFmpeg did not produce a valid output file",
            result.failure_reason,
        )
        self.assertIsNone(result.normalization_result)
        self.assertEqual(destination.getvalue(), b"")
        probe.assert_called_once()

    def test_rejects_empty_content(self):
        result = self.normalizer.normalize(
            BytesIO(),
            BytesIO(),
            self.profile,
        )

        self.assertEqual(
            result.status,
            NormalizationExecutionStatus.FAILED,
        )

    def test_rejects_invalid_profile_type(self):
        with self.assertRaises(TypeError):
            self.normalizer.normalize(
                BytesIO(b"video"),
                BytesIO(),
                object(),
            )

    def test_parses_ten_bit_pixel_format(self):
        self.assertEqual(
            self.normalizer._parse_bit_depth(
                {},
                "yuv420p10le",
            ),
            10,
        )

    def test_parses_eight_bit_pixel_format(self):
        self.assertEqual(
            self.normalizer._parse_bit_depth(
                {},
                "yuv420p",
            ),
            8,
        )

    def test_parses_rotation(self):
        stream = {
            "side_data_list": [
                {"rotation": -90.0}
            ],
        }

        self.assertEqual(
            self.normalizer._parse_rotation(stream),
            270,
        )


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"),
    "FFmpeg and FFprobe are required",
)
class FFmpegMediaNormalizerIntegrationTests(unittest.TestCase):

    def test_normalizes_real_video_and_validates_profile(self):
        profile = NormalizationProfile(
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

        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "source.mkv"

            generation = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel", "error",
                    "-y",
                    "-f", "lavfi",
                    "-i", "testsrc=size=640x360:rate=24",
                    "-f", "lavfi",
                    "-i", "sine=frequency=440:sample_rate=44100",
                    "-t", "1",
                    "-c:v", "mpeg4",
                    "-c:a", "pcm_s16le",
                    "-shortest",
                    str(source_path),
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )

            self.assertEqual(
                generation.returncode,
                0,
                generation.stderr,
            )

            original_content = source_path.read_bytes()

            normalizer = FFmpegMediaNormalizer()
            service = MediaNormalizationService(normalizer)

            normalized_content = BytesIO()

            with source_path.open("rb") as source_stream:
                result = service.normalize(
                    source_stream,
                    normalized_content,
                    profile,
                )

            self.assertEqual(
                result.execution.status,
                NormalizationExecutionStatus.COMPLETED,
                result.execution.failure_reason,
            )

            self.assertEqual(
                result.validation_report.status,
                NormalizationValidationStatus.COMPLIANT,
                result.validation_report.checks,
            )

            normalized = result.execution.normalization_result

            self.assertGreater(len(normalized_content.getvalue()), 0)
            self.assertEqual(
                normalized.output_metadata.container,
                "mp4",
            )
            self.assertEqual(
                normalized.output_metadata.video.codec,
                "h264",
            )
            self.assertEqual(
                normalized.output_metadata.video.pixel_format,
                "yuv420p",
            )

            self.assertEqual(
                normalized.output_metadata.video.bit_depth,
                8,
            )

            self.assertEqual(
                normalized.output_metadata.audio.codec,
                "aac",
            )

            self.assertEqual(
                normalized.output_metadata.audio.sample_rate_hz,
                48000,
            )

            self.assertEqual(
                normalized.source_metadata.video.width,
                640,
            )

            self.assertEqual(
                source_path.read_bytes(),
                original_content,
            )


if __name__ == "__main__":
    unittest.main()
