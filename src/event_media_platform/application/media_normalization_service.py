from fractions import Fraction
from typing import BinaryIO

from event_media_platform.application.ports import MediaNormalizer
from event_media_platform.domain.entities import (
    MediaNormalizationResult,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationExecutionStatus,
    NormalizationProfile,
    NormalizationValidationReport,
)


class MediaNormalizationService:
    """Coordina la normalización técnica y la validación de conformidad.

    El normalizador es responsable de transformar e inspeccionar el archivo.
    Este servicio es responsable de contrastar los metadatos obtenidos con
    el perfil solicitado.

    La separación permite sustituir la implementación técnica —por ejemplo,
    incorporar FFmpeg y FFprobe— sin modificar las reglas de conformidad.
    """

    def __init__(self, normalizer: MediaNormalizer) -> None:
        if not callable(getattr(normalizer, "normalize", None)):
            raise TypeError(
                "normalizer debe implementar el método normalize"
            )

        self._normalizer = normalizer

    def normalize(
        self,
        source: BinaryIO,
        destination: BinaryIO,
        profile: NormalizationProfile,
    ) -> MediaNormalizationResult:
        """Ejecuta la normalización y valida el resultado obtenido.

        Una ejecución fallida no se valida porque no existe un resultado
        técnico completo. Una ejecución completada siempre produce un
        informe, incluso cuando algunos criterios sean indeterminados.
        """

        if not isinstance(profile, NormalizationProfile):
            raise TypeError("profile debe ser NormalizationProfile")

        execution = self._normalizer.normalize(
            source,
            destination,
            profile,
        )

        if execution.status == NormalizationExecutionStatus.FAILED:
            return MediaNormalizationResult(execution=execution)

        normalization_result = execution.normalization_result

        # La entidad de ejecución garantiza que COMPLETED contiene resultado.
        # Esta comprobación protege también frente a implementaciones que
        # incumplan el contrato del puerto.
        if normalization_result is None:
            raise ValueError(
                "una ejecución COMPLETED debe contener normalization_result"
            )

        report = self._validate(
            normalization_result,
            profile,
        )

        return MediaNormalizationResult(
            execution=execution,
            validation_report=report,
        )

    def _validate(
        self,
        normalization_result,
        profile: NormalizationProfile,
    ) -> NormalizationValidationReport:
        """Evalúa todos los criterios sin detenerse ante el primer fallo."""

        source = normalization_result.source_metadata
        output = normalization_result.output_metadata

        checks = (
            self._compare_text(
                "container",
                profile.container,
                output.container,
            ),
            self._compare_text(
                "video_codec",
                profile.video_codec,
                output.video.codec,
            ),
            self._compare_text(
                "pixel_format",
                profile.pixel_format,
                output.video.pixel_format,
            ),
            self._compare_integer(
                "bit_depth",
                profile.bit_depth,
                output.video.bit_depth,
            ),
            self._check_maximum_dimensions(
                output.video,
                profile,
            ),
            self._check_frame_rate(
                output.video,
                profile.max_frame_rate,
            ),
            self._check_orientation_applied(output.video),
            self._check_display_aspect_ratio(
                source.video,
                output.video,
            ),
            self._check_no_upscaling(
                source.video,
                output.video,
            ),
            self._check_audio_presence(
                source.audio,
                output.audio,
            ),
            self._check_audio_codec(
                source.audio,
                output.audio,
                profile.audio_codec,
            ),
            self._check_audio_sample_rate(
                source.audio,
                output.audio,
                profile.audio_sample_rate_hz,
            ),
        )

        return NormalizationValidationReport(
            profile_id=profile.profile_id,
            profile_version=profile.version,
            checks=checks,
        )

    @staticmethod
    def _make_check(
        criterion_id: str,
        status: NormalizationCheckStatus,
        expected: str | None = None,
        observed: str | None = None,
        reason: str | None = None,
    ) -> NormalizationCheck:
        """Centraliza la construcción de comprobaciones inmutables."""

        return NormalizationCheck(
            criterion_id=criterion_id,
            status=status,
            expected=expected,
            observed=observed,
            reason=reason,
        )

    @classmethod
    def _compare_text(
        cls,
        criterion_id: str,
        expected: str,
        observed: str | None,
    ) -> NormalizationCheck:
        if observed is None:
            return cls._make_check(
                criterion_id,
                NormalizationCheckStatus.INDETERMINATE,
                expected=expected,
                reason="El dato técnico no está disponible.",
            )

        if expected.casefold() == observed.casefold():
            return cls._make_check(
                criterion_id,
                NormalizationCheckStatus.PASS,
                expected=expected,
                observed=observed,
            )

        return cls._make_check(
            criterion_id,
            NormalizationCheckStatus.FAIL,
            expected=expected,
            observed=observed,
            reason="El valor obtenido no coincide con el perfil.",
        )

    @classmethod
    def _compare_integer(
        cls,
        criterion_id: str,
        expected: int,
        observed: int | None,
    ) -> NormalizationCheck:
        if observed is None:
            return cls._make_check(
                criterion_id,
                NormalizationCheckStatus.INDETERMINATE,
                expected=str(expected),
                reason="El dato técnico no está disponible.",
            )

        status = (
            NormalizationCheckStatus.PASS
            if expected == observed
            else NormalizationCheckStatus.FAIL
        )

        return cls._make_check(
            criterion_id,
            status,
            expected=str(expected),
            observed=str(observed),
            reason=(
                None
                if status == NormalizationCheckStatus.PASS
                else "El valor obtenido no coincide con el perfil."
            ),
        )

    @staticmethod
    def _oriented_dimensions(video) -> tuple[int, int]:
        """Devuelve ancho y alto según la orientación de presentación."""

        rotation = video.display_rotation_degrees % 360

        if rotation in (90, 270):
            return video.height, video.width

        return video.width, video.height

    @staticmethod
    def _oriented_sample_aspect_ratio(
        video,
    ) -> Fraction | None:
        """Devuelve el SAR correspondiente a los ejes orientados.

        Al intercambiar los ejes por una rotación de 90° o 270°, también
        se invierte la relación de aspecto de los píxeles.
        """

        numerator = video.sample_aspect_ratio_numerator
        denominator = video.sample_aspect_ratio_denominator

        if numerator is None or denominator is None:
            return None

        sar = Fraction(numerator, denominator)
        rotation = video.display_rotation_degrees % 360

        if rotation in (90, 270):
            return 1 / sar

        return sar

    @classmethod
    def _display_aspect_ratio(cls, video) -> Fraction | None:
        """Calcula DAR con geometría orientada y aritmética exacta."""

        sar = cls._oriented_sample_aspect_ratio(video)

        if sar is None:
            return None

        width, height = cls._oriented_dimensions(video)

        return Fraction(width, height) * sar

    @classmethod
    def _check_maximum_dimensions(
        cls,
        video,
        profile: NormalizationProfile,
    ) -> NormalizationCheck:
        width, height = cls._oriented_dimensions(video)

        expected = (
            f"ancho ≤ {profile.max_width}, "
            f"alto ≤ {profile.max_height}"
        )
        observed = f"{width}x{height}"

        if width <= profile.max_width and height <= profile.max_height:
            return cls._make_check(
                "maximum_dimensions",
                NormalizationCheckStatus.PASS,
                expected=expected,
                observed=observed,
            )

        return cls._make_check(
            "maximum_dimensions",
            NormalizationCheckStatus.FAIL,
            expected=expected,
            observed=observed,
            reason="Las dimensiones orientadas exceden el perfil.",
        )

    @classmethod
    def _check_frame_rate(
        cls,
        video,
        maximum: Fraction,
    ) -> NormalizationCheck:
        observed = Fraction(
            video.frame_rate_numerator,
            video.frame_rate_denominator,
        )

        status = (
            NormalizationCheckStatus.PASS
            if observed <= maximum
            else NormalizationCheckStatus.FAIL
        )

        return cls._make_check(
            "frame_rate",
            status,
            expected=f"≤ {maximum}",
            observed=str(observed),
            reason=(
                None
                if status == NormalizationCheckStatus.PASS
                else "La frecuencia de cuadros excede el máximo permitido."
            ),
        )

    @classmethod
    def _check_orientation_applied(cls, video) -> NormalizationCheck:
        rotation = video.display_rotation_degrees % 360

        status = (
            NormalizationCheckStatus.PASS
            if rotation == 0
            else NormalizationCheckStatus.FAIL
        )

        return cls._make_check(
            "orientation_applied",
            status,
            expected="0° de rotación residual",
            observed=f"{rotation}°",
            reason=(
                None
                if status == NormalizationCheckStatus.PASS
                else "La salida conserva metadatos de rotación pendientes."
            ),
        )

    @classmethod
    def _check_display_aspect_ratio(
        cls,
        source_video,
        output_video,
    ) -> NormalizationCheck:
        source_dar = cls._display_aspect_ratio(source_video)
        output_dar = cls._display_aspect_ratio(output_video)

        if source_dar is None or output_dar is None:
            return cls._make_check(
                "display_aspect_ratio",
                NormalizationCheckStatus.INDETERMINATE,
                expected=(
                    "Conservar el DAR orientado de origen"
                ),
                reason=(
                    "No puede compararse el DAR porque falta el SAR "
                    "de origen o de salida."
                ),
            )

        status = (
            NormalizationCheckStatus.PASS
            if source_dar == output_dar
            else NormalizationCheckStatus.FAIL
        )

        return cls._make_check(
            "display_aspect_ratio",
            status,
            expected=str(source_dar),
            observed=str(output_dar),
            reason=(
                None
                if status == NormalizationCheckStatus.PASS
                else "La relación de aspecto de presentación cambió."
            ),
        )

    @classmethod
    def _check_no_upscaling(
        cls,
        source_video,
        output_video,
    ) -> NormalizationCheck:
        source_width, source_height = cls._oriented_dimensions(
            source_video
        )
        output_width, output_height = cls._oriented_dimensions(
            output_video
        )

        status = (
            NormalizationCheckStatus.PASS
            if (
                output_width <= source_width
                and output_height <= source_height
            )
            else NormalizationCheckStatus.FAIL
        )

        return cls._make_check(
            "no_upscaling",
            status,
            expected=f"≤ {source_width}x{source_height}",
            observed=f"{output_width}x{output_height}",
            reason=(
                None
                if status == NormalizationCheckStatus.PASS
                else "La salida amplía artificialmente las dimensiones."
            ),
        )

    @classmethod
    def _check_audio_presence(
        cls,
        source_audio,
        output_audio,
    ) -> NormalizationCheck:
        source_has_audio = source_audio is not None
        output_has_audio = output_audio is not None

        status = (
            NormalizationCheckStatus.PASS
            if source_has_audio == output_has_audio
            else NormalizationCheckStatus.FAIL
        )

        return cls._make_check(
            "audio_presence",
            status,
            expected=(
                "presente" if source_has_audio else "ausente"
            ),
            observed=(
                "presente" if output_has_audio else "ausente"
            ),
            reason=(
                None
                if status == NormalizationCheckStatus.PASS
                else "La salida no preserva la presencia de audio de origen."
            ),
        )

    @classmethod
    def _check_audio_codec(
        cls,
        source_audio,
        output_audio,
        required_codec: str | None,
    ) -> NormalizationCheck:
        if required_codec is None or source_audio is None:
            return cls._make_check(
                "audio_codec",
                NormalizationCheckStatus.NOT_APPLICABLE,
                reason=(
                    "No existe un requisito de códec aplicable "
                    "a este contenido."
                ),
            )

        if output_audio is None:
            return cls._make_check(
                "audio_codec",
                NormalizationCheckStatus.FAIL,
                expected=required_codec,
                observed="sin pista de audio",
                reason="La pista de audio de origen no fue preservada.",
            )

        return cls._compare_text(
            "audio_codec",
            required_codec,
            output_audio.codec,
        )

    @classmethod
    def _check_audio_sample_rate(
        cls,
        source_audio,
        output_audio,
        required_sample_rate: int | None,
    ) -> NormalizationCheck:
        if required_sample_rate is None or source_audio is None:
            return cls._make_check(
                "audio_sample_rate",
                NormalizationCheckStatus.NOT_APPLICABLE,
                reason=(
                    "No existe un requisito de frecuencia de muestreo "
                    "aplicable a este contenido."
                ),
            )

        if output_audio is None:
            return cls._make_check(
                "audio_sample_rate",
                NormalizationCheckStatus.FAIL,
                expected=f"{required_sample_rate} Hz",
                observed="sin pista de audio",
                reason="La pista de audio de origen no fue preservada.",
            )

        return cls._compare_integer(
            "audio_sample_rate",
            required_sample_rate,
            output_audio.sample_rate_hz,
        )
