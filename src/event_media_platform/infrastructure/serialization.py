from datetime import datetime
from fractions import Fraction
from uuid import UUID

from event_media_platform.domain.entities import (
    AudioStreamMetadata,
    Authorization,
    MediaAsset,
    MediaTechnicalMetadata,
    NormalizationCheck,
    NormalizationCheckStatus,
    NormalizationProfile,
    NormalizationValidationReport,
    Participation,
    VideoStreamMetadata,
)


def normalization_profile_to_dict(
    profile: NormalizationProfile,
) -> dict:
    return {
        "profile_id": profile.profile_id,
        "version": profile.version,
        "container": profile.container,
        "video_codec": profile.video_codec,
        "pixel_format": profile.pixel_format,
        "bit_depth": profile.bit_depth,
        "max_width": profile.max_width,
        "max_height": profile.max_height,
        "max_frame_rate_numerator": profile.max_frame_rate.numerator,
        "max_frame_rate_denominator": profile.max_frame_rate.denominator,
        "audio_codec": profile.audio_codec,
        "audio_sample_rate_hz": profile.audio_sample_rate_hz,
        "orientation_policy": profile.orientation_policy,
        "scaling_policy": profile.scaling_policy,
    }


def normalization_profile_from_dict(data: dict) -> NormalizationProfile:
    return NormalizationProfile(
        profile_id=data["profile_id"],
        version=data["version"],
        container=data["container"],
        video_codec=data["video_codec"],
        pixel_format=data["pixel_format"],
        bit_depth=data["bit_depth"],
        max_width=data["max_width"],
        max_height=data["max_height"],
        max_frame_rate=Fraction(
            data["max_frame_rate_numerator"],
            data["max_frame_rate_denominator"],
        ),
        audio_codec=data["audio_codec"],
        audio_sample_rate_hz=data["audio_sample_rate_hz"],
        orientation_policy=data["orientation_policy"],
        scaling_policy=data["scaling_policy"],
    )


def participation_to_dict(entity: Participation) -> dict:
    return {
        "id": str(entity.id),
        "function_id": str(entity.function_id),
        "browser_reference": entity.browser_reference,
        "table_reference": entity.table_reference,
        "created_at": entity.created_at.isoformat(),
        "is_current": entity.is_current,
        "superseded_by": (
            str(entity.superseded_by)
            if entity.superseded_by is not None
            else None
        ),
    }


def participation_from_dict(data: dict) -> Participation:
    superseded_by = data.get("superseded_by")

    return Participation(
        id=UUID(data["id"]),
        function_id=UUID(data["function_id"]),
        browser_reference=data["browser_reference"],
        table_reference=data["table_reference"],
        created_at=datetime.fromisoformat(data["created_at"]),
        is_current=data["is_current"],
        superseded_by=(
            UUID(superseded_by)
            if superseded_by is not None
            else None
        ),
    )


def authorization_to_dict(entity: Authorization) -> dict:
    return {
        "id": str(entity.id),
        "participation_id": str(entity.participation_id),
        "purpose": entity.purpose,
        "granted": entity.granted,
        "recorded_at": entity.recorded_at.isoformat(),
        "decision_sequence": entity.decision_sequence,
    }


def authorization_from_dict(data: dict) -> Authorization:
    return Authorization(
        id=UUID(data["id"]),
        participation_id=UUID(data["participation_id"]),
        purpose=data["purpose"],
        granted=data["granted"],
        recorded_at=datetime.fromisoformat(data["recorded_at"]),
        decision_sequence=data["decision_sequence"],
    )


def video_stream_metadata_to_dict(
    metadata: VideoStreamMetadata,
) -> dict:
    return {
        "codec": metadata.codec,
        "width": metadata.width,
        "height": metadata.height,
        "frame_rate_numerator": metadata.frame_rate_numerator,
        "frame_rate_denominator": metadata.frame_rate_denominator,
        "pixel_format": metadata.pixel_format,
        "bit_depth": metadata.bit_depth,
        "display_rotation_degrees": metadata.display_rotation_degrees,
        "sample_aspect_ratio_numerator": (
            metadata.sample_aspect_ratio_numerator
        ),
        "sample_aspect_ratio_denominator": (
            metadata.sample_aspect_ratio_denominator
        ),
    }


def video_stream_metadata_from_dict(data: dict) -> VideoStreamMetadata:
    return VideoStreamMetadata(
        codec=data["codec"],
        width=data["width"],
        height=data["height"],
        frame_rate_numerator=data["frame_rate_numerator"],
        frame_rate_denominator=data["frame_rate_denominator"],
        pixel_format=data.get("pixel_format"),
        bit_depth=data.get("bit_depth"),
        display_rotation_degrees=data.get(
            "display_rotation_degrees", 0
        ),
        sample_aspect_ratio_numerator=data.get(
            "sample_aspect_ratio_numerator"
        ),
        sample_aspect_ratio_denominator=data.get(
            "sample_aspect_ratio_denominator"
        ),
    )


def audio_stream_metadata_to_dict(
    metadata: AudioStreamMetadata,
) -> dict:
    return {
        "codec": metadata.codec,
        "sample_rate_hz": metadata.sample_rate_hz,
    }


def audio_stream_metadata_from_dict(data: dict) -> AudioStreamMetadata:
    return AudioStreamMetadata(
        codec=data["codec"],
        sample_rate_hz=data["sample_rate_hz"],
    )


def media_technical_metadata_to_dict(
    metadata: MediaTechnicalMetadata,
) -> dict:
    return {
        "container": metadata.container,
        "duration_seconds": metadata.duration_seconds,
        "video": video_stream_metadata_to_dict(metadata.video),
        "audio": (
            audio_stream_metadata_to_dict(metadata.audio)
            if metadata.audio is not None
            else None
        ),
    }


def media_technical_metadata_from_dict(
    data: dict,
) -> MediaTechnicalMetadata:
    audio_data = data.get("audio")

    return MediaTechnicalMetadata(
        container=data["container"],
        duration_seconds=data["duration_seconds"],
        video=video_stream_metadata_from_dict(data["video"]),
        audio=(
            audio_stream_metadata_from_dict(audio_data)
            if audio_data is not None
            else None
        ),
    )


def normalization_check_to_dict(
    check: NormalizationCheck,
) -> dict:
    """Convierte una comprobacion de normalizacion a tipos JSON."""
    return {
        "criterion_id": check.criterion_id,
        "status": check.status.value,
        "expected": check.expected,
        "observed": check.observed,
        "reason": check.reason,
    }


def normalization_check_from_dict(data: dict) -> NormalizationCheck:
    """Reconstruye una comprobacion de normalizacion desde datos JSON."""
    return NormalizationCheck(
        criterion_id=data["criterion_id"],
        status=NormalizationCheckStatus(data["status"]),
        expected=data.get("expected"),
        observed=data.get("observed"),
        reason=data.get("reason"),
    )


def normalization_validation_report_to_dict(
    report: NormalizationValidationReport,
) -> dict:
    """Serializa el informe; su estado agregado se calcula al reconstruirlo."""
    return {
        "profile_id": report.profile_id,
        "profile_version": report.profile_version,
        "checks": [
            normalization_check_to_dict(check)
            for check in report.checks
        ],
    }


def normalization_validation_report_from_dict(
    data: dict,
) -> NormalizationValidationReport:
    """Reconstruye el informe a partir de sus comprobaciones completas."""
    return NormalizationValidationReport(
        profile_id=data["profile_id"],
        profile_version=data["profile_version"],
        checks=tuple(
            normalization_check_from_dict(check)
            for check in data["checks"]
        ),
    )


def media_asset_to_dict(entity: MediaAsset) -> dict:
    return {
        "id": str(entity.id),
        "provenance": entity.provenance,
        "created_at": entity.created_at.isoformat(),
        "derived_from": [str(asset_id) for asset_id in entity.derived_from],
        "technical_metadata": (
            media_technical_metadata_to_dict(entity.technical_metadata)
            if entity.technical_metadata is not None
            else None
        ),
        "normalization_profile_version": (
            entity.normalization_profile_version
        ),
        "normalization_profile_id": entity.normalization_profile_id,
    }


def media_asset_from_dict(data: dict) -> MediaAsset:
    technical_metadata_data = data.get("technical_metadata")

    return MediaAsset(
        id=UUID(data["id"]),
        provenance=data["provenance"],
        created_at=datetime.fromisoformat(data["created_at"]),
        derived_from=tuple(
            UUID(asset_id) for asset_id in data.get("derived_from", [])
        ),
        technical_metadata=(
            media_technical_metadata_from_dict(technical_metadata_data)
            if technical_metadata_data is not None
            else None
        ),
        normalization_profile_version=data.get(
            "normalization_profile_version"
        ),
        normalization_profile_id=data.get("normalization_profile_id"),
    )
