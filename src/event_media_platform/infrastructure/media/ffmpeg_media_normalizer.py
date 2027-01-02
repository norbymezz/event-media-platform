"""Normalización audiovisual mediante FFmpeg y análisis mediante FFprobe."""

import json
import math
import re
import subprocess
import tempfile

from fractions import Fraction
from pathlib import Path
from typing import BinaryIO

from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    MediaTechnicalMetadata,
    NormalizationExecutionResult,
    NormalizationExecutionStatus,
    NormalizationProfile,
    NormalizationResult,
    VideoStreamMetadata,
)


class FFmpegMediaNormalizer:
    """Implementa MediaNormalizer utilizando FFmpeg y FFprobe.

    La clase transforma el contenido y obtiene los metadatos técnicos
    de origen y salida. No evalúa la conformidad con el perfil.
    """

    def __init__(
        self,
        ffmpeg_executable: str = "ffmpeg",
        ffprobe_executable: str = "ffprobe",
        timeout_seconds: float = 300.0,
        crf: int = 23,
        preset: str = "medium",
    ) -> None:
        if not isinstance(ffmpeg_executable, str) or not ffmpeg_executable:
            raise ValueError("FFmpeg executable must not be empty")

        if not isinstance(ffprobe_executable, str) or not ffprobe_executable:
            raise ValueError("FFprobe executable must not be empty")

        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("Timeout must be a positive finite number")

        if isinstance(crf, bool) or not isinstance(crf, int):
            raise TypeError("CRF must be an integer")

        if not 0 <= crf <= 51:
            raise ValueError("CRF must be between 0 and 51")

        if not isinstance(preset, str) or not preset.strip():
            raise ValueError("Preset must not be empty")

        self._ffmpeg_executable = ffmpeg_executable
        self._ffprobe_executable = ffprobe_executable
        self._timeout_seconds = float(timeout_seconds)
        self._crf = crf
        self._preset = preset

    def normalize(
        self,
        source: BinaryIO,
        destination: BinaryIO,
        profile: NormalizationProfile,
    ) -> NormalizationExecutionResult:
        """Normaliza un stream y escribe el resultado en otro stream."""

        if not isinstance(profile, NormalizationProfile):
            raise TypeError("profile must be NormalizationProfile")

        try:
            with tempfile.TemporaryDirectory(
                prefix="event-media-normalization-"
            ) as temporary_directory:
                directory = Path(temporary_directory)
                input_path = directory / "source.media"
                output_path = directory / "normalized.mp4"

                with input_path.open("wb") as input_file:
                    source_size = self._copy_stream(source, input_file)

                if source_size == 0:
                    return self._failed("Media content is empty")

                source_probe = self._probe(input_path)
                source_metadata, video_index, audio_index = (
                    self._parse_metadata(source_probe)
                )

                self._execute_ffmpeg(
                    input_path,
                    output_path,
                    profile,
                    video_index,
                    audio_index,
                    source_metadata.video,
                )

                if not output_path.is_file() or output_path.stat().st_size == 0:
                    raise RuntimeError(
                        "FFmpeg did not produce a valid output file"
                    )

                output_probe = self._probe(output_path)
                output_metadata, _, _ = self._parse_metadata(output_probe)

                result = NormalizationResult(
                    source_metadata=source_metadata,
                    output_metadata=output_metadata,
                )

                with output_path.open("rb") as output_file:
                    self._copy_stream(output_file, destination)

                return NormalizationExecutionResult(
                    status=NormalizationExecutionStatus.COMPLETED,
                    normalization_result=result,
                )

        except (
            FileNotFoundError,
            subprocess.TimeoutExpired,
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            TypeError,
            json.JSONDecodeError,
        ) as error:
            return self._failed(str(error) or type(error).__name__)

    @staticmethod
    def _copy_stream(
        source: BinaryIO,
        destination: BinaryIO,
        chunk_size: int = 1024 * 1024,
    ) -> int:
        """Copia un stream binario por bloques y maneja escrituras parciales."""

        total_bytes = 0

        while True:
            chunk = source.read(chunk_size)

            if not chunk:
                break

            if not isinstance(chunk, bytes):
                raise TypeError("Binary stream must return bytes")

            remaining = memoryview(chunk)

            while remaining:
                written = destination.write(remaining)

                if written is None or written <= 0:
                    raise OSError("Could not write the complete media stream")

                remaining = remaining[written:]

            total_bytes += len(chunk)

        return total_bytes

    @staticmethod
    def _failed(reason: str) -> NormalizationExecutionResult:
        """Construye un resultado de ejecución fallida."""

        return NormalizationExecutionResult(
            status=NormalizationExecutionStatus.FAILED,
            failure_reason=reason[:1000],
        )

    def _probe(self, media_path: Path) -> dict:
        """Obtiene información completa del contenedor y sus pistas."""

        command = [
            self._ffprobe_executable,
            "-v", "error",
            "-show_format",
            "-show_streams",
            "-of", "json",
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
            raise RuntimeError("FFprobe executable was not found") from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("FFprobe inspection timed out") from error

        if result.returncode != 0:
            raise RuntimeError(
                "FFprobe failed: " + result.stderr.strip()[:500]
            )

        try:
            metadata = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise RuntimeError("FFprobe returned invalid JSON") from error

        if not isinstance(metadata, dict):
            raise RuntimeError("Invalid FFprobe metadata structure")

        return metadata

    @classmethod
    def _parse_metadata(
        cls,
        probe: dict,
    ) -> tuple[MediaTechnicalMetadata, int, int | None]:
        """Convierte la respuesta de FFprobe a entidades de dominio."""

        format_data = probe.get("format")
        streams = probe.get("streams")

        if not isinstance(format_data, dict):
            raise RuntimeError("Container information is missing")

        if not isinstance(streams, list):
            raise RuntimeError("Stream information is missing")

        video_entry = None
        video_index = None
        audio_entry = None
        audio_index = None

        for stream in streams:
            if not isinstance(stream, dict):
                continue

            disposition = stream.get("disposition") or {}

            if stream.get("codec_type") == "video":
                if disposition.get("attached_pic") == 1:
                    continue

                if video_entry is None:
                    video_entry = stream
                    video_index = stream.get("index")

            elif (
                stream.get("codec_type") == "audio"
                and audio_entry is None
            ):
                audio_entry = stream
                audio_index = stream.get("index")

        if video_entry is None or video_index is None:
            raise RuntimeError("Media does not contain a usable video stream")

        if (
            isinstance(video_index, bool)
            or not isinstance(video_index, int)
        ):
            raise RuntimeError("Invalid video stream index")

        video = cls._parse_video(video_entry)

        audio = (
            cls._parse_audio(audio_entry)
            if audio_entry is not None
            else None
        )

        duration = cls._parse_duration(format_data, streams)

        container = cls._parse_container(format_data)

        return (
            MediaTechnicalMetadata(
                container=container,
                duration_seconds=duration,
                video=video,
                audio=audio,
            ),
            video_index,
            audio_index,
        )

    @staticmethod
    def _parse_duration(format_data: dict, streams: list) -> float:
        """Obtiene una duración positiva y finita."""

        candidates = [format_data.get("duration")]

        candidates.extend(
            stream.get("duration")
            for stream in streams
            if isinstance(stream, dict)
        )

        for candidate in candidates:
            try:
                duration = float(candidate)
            except (TypeError, ValueError):
                continue

            if math.isfinite(duration) and duration > 0:
                return duration

        raise RuntimeError("Media duration is unavailable")

    @staticmethod
    def _parse_container(format_data: dict) -> str:
        """Identifica el contenedor usando el nombre y major brand."""

        tags = format_data.get("tags") or {}
        major_brand = str(tags.get("major_brand", "")).lower()
        format_names = str(format_data.get("format_name", "")).lower()

        if major_brand.startswith("qt"):
            return "mov"

        if (
            major_brand.startswith(("mp4", "isom", "iso2", "avc1", "m4v"))
            or "mp4" in format_names
        ):
            return "mp4"

        if "matroska" in format_names or "webm" in format_names:
            return "matroska"

        if "avi" in format_names:
            return "avi"

        if "mpeg" in format_names:
            return "mpeg"

        return format_names.split(",")[0] if format_names else "unknown"

    @classmethod
    def _parse_video(cls, stream: dict) -> VideoStreamMetadata:
        """Interpreta una pista de video."""

        codec = stream.get("codec_name")
        width = stream.get("width")
        height = stream.get("height")

        if not codec or not isinstance(width, int) or not isinstance(height, int):
            raise RuntimeError("Incomplete video stream metadata")

        frame_rate = cls._parse_fraction(
            stream.get("avg_frame_rate")
        )

        if frame_rate is None:
            frame_rate = cls._parse_fraction(
                stream.get("r_frame_rate")
            )

        if frame_rate is None or frame_rate <= 0:
            raise RuntimeError("Video frame rate is unavailable")

        pixel_format = stream.get("pix_fmt")
        bit_depth = cls._parse_bit_depth(stream, pixel_format)

        sar = cls._parse_fraction(stream.get("sample_aspect_ratio"))

        rotation = cls._parse_rotation(stream)

        return VideoStreamMetadata(
            codec=codec,
            width=width,
            height=height,
            frame_rate_numerator=frame_rate.numerator,
            frame_rate_denominator=frame_rate.denominator,
            pixel_format=pixel_format,
            bit_depth=bit_depth,
            display_rotation_degrees=rotation,
            sample_aspect_ratio_numerator=(
                sar.numerator if sar is not None else None
            ),
            sample_aspect_ratio_denominator=(
                sar.denominator if sar is not None else None
            ),
        )

    @staticmethod
    def _parse_audio(stream: dict) -> AudioStreamMetadata:
        """Interpreta la primera pista de audio."""

        codec = stream.get("codec_name")
        sample_rate = stream.get("sample_rate")

        try:
            sample_rate = int(sample_rate)
        except (TypeError, ValueError):
            sample_rate = None

        if not codec or sample_rate is None or sample_rate <= 0:
            raise RuntimeError("Incomplete audio stream metadata")

        return AudioStreamMetadata(
            codec=codec,
            sample_rate_hz=sample_rate,
        )

    @staticmethod
    def _parse_fraction(value) -> Fraction | None:
        """Interpreta relaciones racionales de FFprobe."""

        if not isinstance(value, str) or not value.strip():
            return None

        try:
            result = Fraction(value.replace(":", "/"))
        except (ValueError, ZeroDivisionError):
            return None

        if result <= 0:
            return None

        return result

    @staticmethod
    def _parse_bit_depth(
        stream: dict,
        pixel_format: str | None,
    ) -> int | None:
        """Obtiene la profundidad real por componente cuando es identificable."""

        raw_depth = stream.get("bits_per_raw_sample")

        try:
            depth = int(raw_depth)
            if depth > 0:
                return depth
        except (TypeError, ValueError):
            pass

        if not isinstance(pixel_format, str):
            return None

        match = re.search(r"p(\d+)(?:le|be)?$", pixel_format)

        if match:
            return int(match.group(1))

        known_eight_bit_formats = {
            "yuv420p", "yuv422p", "yuv444p",
            "yuvj420p", "yuvj422p", "yuvj444p",
            "nv12", "nv21", "yuyv422", "uyvy422",
            "rgb24", "bgr24", "rgba", "bgra",
        }

        if pixel_format in known_eight_bit_formats:
            return 8

        return None

    @staticmethod
    def _parse_rotation(stream: dict) -> int:
        """Obtiene la orientación residual informada por FFprobe."""

        rotation = None

        for side_data in stream.get("side_data_list", []):
            if not isinstance(side_data, dict):
                continue

            if "rotation" in side_data:
                rotation = side_data["rotation"]
                break

        if rotation is None:
            rotation = (stream.get("tags") or {}).get("rotate", 0)

        try:
            degrees = int(round(float(rotation)))
        except (TypeError, ValueError):
            return 0

        return degrees % 360

    def _execute_ffmpeg(
        self,
        input_path: Path,
        output_path: Path,
        profile: NormalizationProfile,
        video_index: int,
        audio_index: int | None,
        source_video: VideoStreamMetadata,
    ) -> None:
        """Ejecuta la conversión de video y, si corresponde, de audio."""

        command = [
            self._ffmpeg_executable,
            "-hide_banner",
            "-loglevel", "error",
            "-nostdin",
            "-y",
            "-i", str(input_path),
            "-map", f"0:{video_index}",
        ]

        if audio_index is not None:
            command.extend(["-map", f"0:{audio_index}"])
        else:
            command.append("-an")

        # FFmpeg aplica automáticamente la rotación de presentación
        # antes de los filtros de video.
        filters = [
            (
                f"scale=w='min(iw,{profile.max_width})':"
                f"h='min(ih,{profile.max_height})':"
                "force_original_aspect_ratio=decrease:"
                "force_divisible_by=2"
            ),
            f"format={profile.pixel_format}",
        ]

        source_rate = Fraction(
            source_video.frame_rate_numerator,
            source_video.frame_rate_denominator,
        )

        if source_rate > profile.max_frame_rate:
            filters.insert(
                0,
                f"fps={profile.max_frame_rate.numerator}/"
                f"{profile.max_frame_rate.denominator}",
            )

        command.extend([
            "-vf", ",".join(filters),
            "-c:v", "libx264",
            "-preset", self._preset,
            "-crf", str(self._crf),
            "-pix_fmt", profile.pixel_format,
            "-profile:v", "high",
            "-metadata:s:v:0", "rotate=0",
            "-map_metadata", "-1",
        ])

        if audio_index is not None:
            if profile.audio_codec is None:
                raise RuntimeError(
                    "Audio exists but the profile has no audio codec"
                )

            audio_encoder = {
                "aac": "aac",
            }.get(profile.audio_codec.lower())

            if audio_encoder is None:
                raise RuntimeError(
                    f"Unsupported audio codec: {profile.audio_codec}"
                )

            command.extend([
                "-c:a", audio_encoder,
                "-ar", str(profile.audio_sample_rate_hz),
            ])

        command.extend([
            "-movflags", "+faststart",
            "-f", profile.container,
            str(output_path),
        ])

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
                check=False,
            )
        except FileNotFoundError as error:
            raise RuntimeError("FFmpeg executable was not found") from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("FFmpeg normalization timed out") from error

        if result.returncode != 0:
            raise RuntimeError(
                "FFmpeg normalization failed: " + result.stderr.strip()[:500]
            )
