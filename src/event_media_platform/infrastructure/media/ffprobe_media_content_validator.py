"""FFprobe-based validation of uploaded audiovisual content."""

import json
import subprocess
import tempfile
from pathlib import Path


class MediaContentValidationError(ValueError):
    """Raised when uploaded content cannot be accepted as a video."""


class FFprobeMediaContentValidator:
    """Validate video content using the external FFprobe executable.

    The validator inspects the container and stream metadata without
    modifying or normalizing the original content.

    Attached pictures, such as audio album artwork, are not considered
    video streams.

    A temporary file is necessary because FFprobe operates on file inputs.
    The temporary file is removed after inspection, including on failure.

    This validation does not guarantee that every frame can be decoded.
    """

    def __init__(
        self,
        ffprobe_executable: str = "ffprobe",
        timeout_seconds: float = 30.0,
    ) -> None:
        """Configure the FFprobe executable and its maximum execution time."""
        if not isinstance(ffprobe_executable, str) or not ffprobe_executable:
            raise ValueError("FFprobe executable must be a non-empty string")

        if timeout_seconds <= 0:
            raise ValueError("Timeout must be greater than zero")

        self._ffprobe_executable = ffprobe_executable
        self._timeout_seconds = timeout_seconds

    def validate(self, content: bytes) -> None:
        """Reject content that FFprobe cannot identify as a video.

        Args:
            content: Original media content.

        Raises:
            TypeError: If content is not bytes.
            MediaContentValidationError: If content is empty, unreadable,
                lacks a recognized container, or contains no actual
                video stream.
        """
        if not isinstance(content, bytes):
            raise TypeError("Media content must be bytes")

        if not content:
            raise MediaContentValidationError("Media content is empty")

        temporary_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                suffix=".media",
                delete=False,
            ) as temporary_file:
                temporary_file.write(content)
                temporary_path = Path(temporary_file.name)

            result = self._run_ffprobe(temporary_path)
            self._validate_probe_output(result)

        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def _run_ffprobe(
        self,
        media_path: Path,
    ) -> subprocess.CompletedProcess[str]:
        """Execute FFprobe and return its captured output."""
        command = [
            self._ffprobe_executable,
            "-v",
            "error",
            "-show_entries",
            "format=format_name:stream=codec_type:stream_disposition=attached_pic",
            "-of",
            "json",
            str(media_path),
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
                check=False,
            )
        except FileNotFoundError as error:
            raise MediaContentValidationError(
                "FFprobe executable was not found"
            ) from error
        except subprocess.TimeoutExpired as error:
            raise MediaContentValidationError(
                "FFprobe inspection timed out"
            ) from error
        except OSError as error:
            raise MediaContentValidationError(
                f"FFprobe could not be executed: {error}"
            ) from error

        if result.returncode != 0:
            details = result.stderr.strip()[:500]
            message = "FFprobe could not inspect the media content"

            if details:
                message = f"{message}: {details}"

            raise MediaContentValidationError(message)

        return result

    @staticmethod
    def _validate_probe_output(
        result: subprocess.CompletedProcess[str],
    ) -> None:
        """Check that FFprobe reported a container and an actual video stream."""
        try:
            metadata = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise MediaContentValidationError(
                "FFprobe returned invalid JSON"
            ) from error

        if not isinstance(metadata, dict):
            raise MediaContentValidationError(
                "FFprobe returned an invalid metadata structure"
            )

        format_metadata = metadata.get("format")

        if not isinstance(format_metadata, dict):
            raise MediaContentValidationError(
                "Media container could not be identified"
            )

        format_name = format_metadata.get("format_name")

        if not isinstance(format_name, str) or not format_name.strip():
            raise MediaContentValidationError(
                "Media container could not be identified"
            )

        streams = metadata.get("streams")

        if not isinstance(streams, list):
            raise MediaContentValidationError(
                "Media stream information is missing"
            )

        has_video_stream = any(
            isinstance(stream, dict)
            and stream.get("codec_type") == "video"
            and not (
                isinstance(stream.get("disposition"), dict)
                and stream["disposition"].get("attached_pic") == 1
            )
            for stream in streams
        )

        if not has_video_stream:
            raise MediaContentValidationError(
                "Media content does not contain a video stream"
            )
