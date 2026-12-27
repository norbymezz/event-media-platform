"""Validación de contenido audiovisual mediante el ejecutable FFprobe."""

import json
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path
from typing import BinaryIO


class MediaContentValidationError(ValueError):
    """El contenido recibido no puede aceptarse como video."""


class FFprobeMediaContentValidator:
    """Inspecciona contenedores y pistas sin modificar el original.

    FFprobe necesita una ruta de archivo. Por ello el flujo se copia a un
    temporal por bloques, evitando mantener el archivo completo en memoria.
    Las imágenes adjuntas a pistas de audio no cuentan como video real.

    Esta validación no garantiza que todos los cuadros puedan decodificarse.
    """

    def __init__(
        self,
        ffprobe_executable: str = "ffprobe",
        timeout_seconds: float = 30.0,
        chunk_size_bytes: int = 1024 * 1024,
    ) -> None:
        """Configura FFprobe, el tiempo máximo y el tamaño de bloque."""
        if not isinstance(ffprobe_executable, str) or not ffprobe_executable:
            raise ValueError("FFprobe executable must be a non-empty string")

        if timeout_seconds <= 0:
            raise ValueError("Timeout must be greater than zero")

        if (
            isinstance(chunk_size_bytes, bool)
            or not isinstance(chunk_size_bytes, int)
            or chunk_size_bytes <= 0
        ):
            raise ValueError("Chunk size must be a positive integer")

        self._ffprobe_executable = ffprobe_executable
        self._timeout_seconds = timeout_seconds
        self._chunk_size_bytes = chunk_size_bytes

    def validate(self, content: bytes) -> None:
        """Valida bytes mediante la misma ruta de procesamiento por bloques."""
        if not isinstance(content, bytes):
            raise TypeError("Media content must be bytes")

        self.validate_stream(BytesIO(content))

    def validate_stream(self, source: BinaryIO) -> None:
        """Copia y valida un flujo binario sin leerlo íntegramente.

        El flujo se consume desde su posición actual. La capa de aplicación
        es responsable de posicionarlo al inicio y reposicionarlo después.
        """
        if not callable(getattr(source, "read", None)):
            raise TypeError("Media source must provide read()")

        temporary_path: Path | None = None
        total_bytes = 0

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                suffix=".media",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)

                while True:
                    chunk = source.read(self._chunk_size_bytes)

                    if not isinstance(chunk, bytes):
                        raise TypeError("Media source read() must return bytes")

                    if not chunk:
                        break

                    total_bytes += len(chunk)
                    temporary_file.write(chunk)

                temporary_file.flush()

            if total_bytes == 0:
                raise MediaContentValidationError("Media content is empty")

            result = self._run_ffprobe(temporary_path)
            self._validate_probe_output(result)

        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def _run_ffprobe(
        self,
        media_path: Path,
    ) -> subprocess.CompletedProcess[str]:
        """Ejecuta FFprobe y devuelve su salida capturada."""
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
        """Exige un contenedor reconocido y al menos una pista de video real."""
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
