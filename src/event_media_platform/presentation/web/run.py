
"""Executable entry point for the spectator participation web application."""

import os
from collections.abc import Mapping
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from uuid import UUID

from flask import Flask

from event_media_platform.application.authorization_service import (
    AuthorizationService,
)
from event_media_platform.application.media_ingestion_service import (
    MediaIngestionService,
)
from event_media_platform.application.media_delivery_service import (
    MediaDeliveryService,
)
from event_media_platform.application.delivery_destination_service import (
    DeliveryDestinationService,
)
from event_media_platform.domain.entities import NormalizationProfile
from event_media_platform.infrastructure.media.ffprobe_media_content_validator import (
    FFprobeMediaContentValidator,
)
from event_media_platform.infrastructure.persistence.sqlite_authorization_repository import (
    SQLiteAuthorizationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_function_repository import (
    SQLiteFunctionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_asset_repository import (
    SQLiteMediaAssetRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_media_ingestion_repository import (
    SQLiteMediaIngestionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_media_repository import (
    SQLiteParticipationMediaRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_repository import (
    SQLiteParticipationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_delivery_destination_repository import (
    SQLiteDeliveryDestinationRepository,
)
from event_media_platform.infrastructure.storage.local_file_media_storage import (
    LocalFileMediaStorage,
)
from event_media_platform.infrastructure.persistence.sqlite_normalization_profile_repository import (
    SQLiteNormalizationProfileRepository,
)
from event_media_platform.presentation.web.app import create_app


def _required_setting(settings: Mapping[str, str], name: str) -> str:
    """Return a required non-empty environment setting."""

    value = settings.get(name, "").strip()

    if not value:
        raise ValueError(f"Required environment variable is missing: {name}")

    return value


def _boolean_setting(
    settings: Mapping[str, str],
    name: str,
    default: bool = False,
) -> bool:
    """Parse a boolean environment setting without accepting ambiguity."""

    value = settings.get(name)

    if value is None:
        return default

    normalized = value.strip().lower()

    if normalized in {"1", "true", "yes", "on"}:
        return True

    if normalized in {"0", "false", "no", "off"}:
        return False

    raise ValueError(f"{name} must be a boolean value")


def create_app_from_environment(
    environ: Mapping[str, str] | None = None,
) -> Flask:
    """Build and initialize the application from environment settings.

    Database initialization and function provisioning are idempotent.
    The media ingestion service uses the same persistent database as the
    participation and authorization workflows.
    """

    settings = os.environ if environ is None else environ

    function_id = UUID(
        _required_setting(settings, "EVENT_MEDIA_FUNCTION_ID")
    )
    show_script_id = _required_setting(
        settings,
        "EVENT_MEDIA_SHOW_SCRIPT_ID",
    )

    scheduled_at_value = _required_setting(
        settings,
        "EVENT_MEDIA_SCHEDULED_AT",
    )

    try:
        scheduled_at = datetime.fromisoformat(scheduled_at_value)
    except ValueError:
        raise ValueError(
            "EVENT_MEDIA_SCHEDULED_AT must be an ISO 8601 datetime"
        ) from None

    if scheduled_at.tzinfo is None or scheduled_at.utcoffset() is None:
        raise ValueError(
            "EVENT_MEDIA_SCHEDULED_AT must include a timezone offset"
        )

    secret_key = _required_setting(settings, "EVENT_MEDIA_SECRET_KEY")

    database_path = Path(
        settings.get(
            "EVENT_MEDIA_DATABASE_PATH",
            "instance/event-media.sqlite3",
        )
    ).expanduser().resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)

    storage_path_value = settings.get(
        "EVENT_MEDIA_STORAGE_PATH",
        "instance/media",
    ).strip()

    if not storage_path_value:
        raise ValueError(
            "EVENT_MEDIA_STORAGE_PATH must be a non-empty path"
        )

    storage_path = Path(storage_path_value).expanduser().resolve()

    ffprobe_executable = settings.get(
        "EVENT_MEDIA_FFPROBE_EXECUTABLE",
        "ffprobe",
    ).strip()

    if not ffprobe_executable:
        raise ValueError(
            "EVENT_MEDIA_FFPROBE_EXECUTABLE must be a non-empty string"
        )

    table_references = tuple(
        reference.strip()
        for reference in settings.get(
            "EVENT_MEDIA_TABLE_REFERENCES",
            "Mesa 1,Mesa 2",
        ).split(",")
    )

    database = SQLiteDatabase(database_path)
    database.initialize()

    normalization_profile = NormalizationProfile(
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

    normalization_profiles = SQLiteNormalizationProfileRepository(database)
    normalization_profiles.create_if_absent(normalization_profile)

    functions = SQLiteFunctionRepository(database)
    functions.provision(
        function_id=function_id,
        show_script_id=show_script_id,
        scheduled_at=scheduled_at,
        table_references=table_references,
    )

    participations = SQLiteParticipationRepository(database)
    authorizations = SQLiteAuthorizationRepository(database)
    destination_repository = SQLiteDeliveryDestinationRepository(database)
    delivery_destination_service = DeliveryDestinationService(
        participations,
        destination_repository,
    )

    # The ingestion service shares the persistent repositories used by
    # the web authorization and participation workflows.
    authorization_service = AuthorizationService(
        participations,
        authorizations,
    )

    media_assets = SQLiteMediaAssetRepository(database)
    participation_media = SQLiteParticipationMediaRepository(database)
    media_ingestion_repository = SQLiteMediaIngestionRepository(database)
    media_storage = LocalFileMediaStorage(storage_path)

    media_ingestion_service = MediaIngestionService(
        ingestion_repository=media_ingestion_repository,
        validator=FFprobeMediaContentValidator(
            ffprobe_executable=ffprobe_executable,
        ),
        storage=media_storage,
        normalization_profile=normalization_profile,
    )

    media_delivery_service = MediaDeliveryService(
        participations=participations,
        authorizations=authorization_service,
        media_assets=media_assets,
        participation_media=participation_media,
        storage=media_storage,
    )

    app = create_app(
        functions=functions,
        participations=participations,
        authorizations=authorizations,
        active_function_id=function_id,
        secret_key=secret_key,
        secure_cookie=_boolean_setting(
            settings,
            "EVENT_MEDIA_SECURE_COOKIE",
        ),
        media_ingestion_service=media_ingestion_service,
        media_delivery_service=media_delivery_service,
        delivery_destination_service=delivery_destination_service,
        participation_media=participation_media,
    )

    app.config["EVENT_MEDIA_ACTIVE_FUNCTION_ID"] = function_id
    app.config["EVENT_MEDIA_DATABASE_PATH"] = str(database_path)
    app.config["EVENT_MEDIA_STORAGE_PATH"] = str(storage_path)
    app.config["EVENT_MEDIA_FFPROBE_EXECUTABLE"] = ffprobe_executable

    return app


def main() -> None:
    """Initialize the application and start the development web server."""

    settings = os.environ
    app = create_app_from_environment(settings)

    host = settings.get("EVENT_MEDIA_HOST", "0.0.0.0").strip()
    port_value = settings.get("EVENT_MEDIA_PORT", "5000")

    try:
        port = int(port_value)
    except ValueError:
        raise ValueError("EVENT_MEDIA_PORT must be an integer") from None

    if not 1 <= port <= 65535:
        raise ValueError("EVENT_MEDIA_PORT must be between 1 and 65535")

    debug = _boolean_setting(settings, "EVENT_MEDIA_DEBUG")

    app.run(
        host=host,
        port=port,
        debug=debug,
    )


if __name__ == "__main__":
    main()
