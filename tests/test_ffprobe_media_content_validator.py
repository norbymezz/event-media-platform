import json
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from event_media_platform.infrastructure.media import (
    FFprobeMediaContentValidator,
    MediaContentValidationError,
)


VALID_PROBE_OUTPUT = json.dumps(
    {
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        },
        "streams": [
            {"codec_type": "video"},
            {"codec_type": "audio"},
        ],
    }
)

VIDEO_WITHOUT_AUDIO_OUTPUT = json.dumps(
    {
        "format": {
            "format_name": "matroska,webm",
        },
        "streams": [
            {"codec_type": "video"},
        ],
    }
)

AUDIO_WITH_ATTACHED_PICTURE_OUTPUT = json.dumps(
    {
        "format": {
            "format_name": "mp3",
        },
        "streams": [
            {"codec_type": "audio"},
            {
                "codec_type": "video",
                "disposition": {"attached_pic": 1},
            },
        ],
    }
)

VIDEO_WITH_ATTACHED_PICTURE_OUTPUT = json.dumps(
    {
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        },
        "streams": [
            {"codec_type": "video", "disposition": {"attached_pic": 0}},
            {"codec_type": "audio"},
            {
                "codec_type": "video",
                "disposition": {"attached_pic": 1},
            },
        ],
    }
)

def completed_process(
    stdout=VALID_PROBE_OUTPUT,
    stderr="",
    returncode=0,
):
    return subprocess.CompletedProcess(
        args=["ffprobe"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class FFprobeMediaContentValidatorTests(unittest.TestCase):
    def setUp(self):
        self.validator = FFprobeMediaContentValidator()
        self.content = b"original video content"

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_accepts_video_with_audio(self, run):
        run.return_value = completed_process()

        self.validator.validate(self.content)

        run.assert_called_once()

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_accepts_video_without_audio(self, run):
        run.return_value = completed_process(
            stdout=VIDEO_WITHOUT_AUDIO_OUTPUT,
        )

        self.validator.validate(self.content)

        run.assert_called_once()

    def test_rejects_empty_content_without_running_ffprobe(self):
        with patch(
            "event_media_platform.infrastructure.media."
            "ffprobe_media_content_validator.subprocess.run"
        ) as run:
            with self.assertRaisesRegex(
                MediaContentValidationError,
                "empty",
            ):
                self.validator.validate(b"")

        run.assert_not_called()

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_validates_binary_stream(self, run):
        run.return_value = completed_process()
        inspected_paths = []

        def inspect_file(command, **kwargs):
            path = Path(command[-1])
            inspected_paths.append(path)
            self.assertEqual(path.read_bytes(), self.content)
            return completed_process()

        run.side_effect = inspect_file

        self.validator.validate_stream(BytesIO(self.content))

        self.assertEqual(len(inspected_paths), 1)
        self.assertFalse(inspected_paths[0].exists())

    def test_rejects_empty_stream_without_running_ffprobe(self):
        with patch(
            "event_media_platform.infrastructure.media."
            "ffprobe_media_content_validator.subprocess.run"
        ) as run:
            with self.assertRaisesRegex(
                MediaContentValidationError,
                "empty",
            ):
                self.validator.validate_stream(BytesIO(b""))

        run.assert_not_called()

    def test_rejects_non_bytes_content(self):
        with self.assertRaises(TypeError):
            self.validator.validate("not bytes")

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_rejects_content_without_video_stream(self, run):
        output = json.dumps(
            {
                "format": {"format_name": "wav"},
                "streams": [
                    {"codec_type": "audio"},
                ],
            }
        )
        run.return_value = completed_process(stdout=output)

        with self.assertRaisesRegex(
            MediaContentValidationError,
            "video stream",
        ):
            self.validator.validate(self.content)

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_rejects_content_without_container_information(self, run):
        output = json.dumps(
            {
                "streams": [
                    {"codec_type": "video"},
                ],
            }
        )
        run.return_value = completed_process(stdout=output)

        with self.assertRaisesRegex(
            MediaContentValidationError,
            "container",
        ):
            self.validator.validate(self.content)

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_rejects_invalid_json_output(self, run):
        run.return_value = completed_process(
            stdout="not valid json",
        )

        with self.assertRaisesRegex(
            MediaContentValidationError,
            "invalid JSON",
        ):
            self.validator.validate(self.content)

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_rejects_nonzero_ffprobe_exit_code(self, run):
        run.return_value = completed_process(
            stdout="",
            stderr="Invalid data found",
            returncode=1,
        )

        with self.assertRaisesRegex(
            MediaContentValidationError,
            "Invalid data found",
        ):
            self.validator.validate(self.content)

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_reports_missing_ffprobe_executable(self, run):
        run.side_effect = FileNotFoundError()

        with self.assertRaisesRegex(
            MediaContentValidationError,
            "executable was not found",
        ):
            self.validator.validate(self.content)

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_reports_ffprobe_timeout(self, run):
        run.side_effect = subprocess.TimeoutExpired(
            cmd="ffprobe",
            timeout=1,
        )

        with self.assertRaisesRegex(
            MediaContentValidationError,
            "timed out",
        ):
            self.validator.validate(self.content)

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_uses_configured_executable_and_timeout(self, run):
        run.return_value = completed_process()

        validator = FFprobeMediaContentValidator(
            ffprobe_executable=r"C:\tools\ffprobe.exe",
            timeout_seconds=12,
        )

        validator.validate(self.content)

        command = run.call_args.args[0]
        options = run.call_args.kwargs

        self.assertEqual(command[0], r"C:\tools\ffprobe.exe")
        self.assertEqual(options["timeout"], 12)
        self.assertFalse(options["check"])
        self.assertTrue(options["capture_output"])
        self.assertTrue(options["text"])

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_writes_content_to_temporary_file(self, run):
        inspected_paths = []

        def inspect_file(command, **kwargs):
            media_path = Path(command[-1])
            inspected_paths.append(media_path)

            self.assertTrue(media_path.exists())
            self.assertEqual(media_path.read_bytes(), self.content)

            return completed_process()

        run.side_effect = inspect_file

        self.validator.validate(self.content)

        self.assertEqual(len(inspected_paths), 1)
        self.assertFalse(inspected_paths[0].exists())

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_removes_temporary_file_when_ffprobe_fails(self, run):
        inspected_paths = []

        def fail_inspection(command, **kwargs):
            media_path = Path(command[-1])
            inspected_paths.append(media_path)

            self.assertTrue(media_path.exists())

            raise subprocess.TimeoutExpired(
                cmd=command,
                timeout=1,
            )

        run.side_effect = fail_inspection

        with self.assertRaises(MediaContentValidationError):
            self.validator.validate(self.content)

        self.assertEqual(len(inspected_paths), 1)
        self.assertFalse(inspected_paths[0].exists())

    def test_rejects_non_positive_timeout(self):
        with self.assertRaisesRegex(ValueError, "Timeout"):
            FFprobeMediaContentValidator(timeout_seconds=0)

    def test_rejects_empty_executable(self):
        with self.assertRaisesRegex(ValueError, "executable"):
            FFprobeMediaContentValidator(ffprobe_executable="")

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_rejects_audio_with_attached_picture_but_no_video(self, run):
        run.return_value = completed_process(
            stdout=AUDIO_WITH_ATTACHED_PICTURE_OUTPUT,
        )

        with self.assertRaisesRegex(
            MediaContentValidationError,
            "video stream",
        ):
            self.validator.validate(self.content)

    @patch(
        "event_media_platform.infrastructure.media."
        "ffprobe_media_content_validator.subprocess.run"
    )
    def test_accepts_video_with_attached_picture(self, run):
        run.return_value = completed_process(
            stdout=VIDEO_WITH_ATTACHED_PICTURE_OUTPUT,
        )

        self.validator.validate(self.content)

        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
