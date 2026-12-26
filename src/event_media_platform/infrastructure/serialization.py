
from datetime import datetime
from uuid import UUID

from event_media_platform.domain.entities import (
    Authorization,
    MediaAsset,
    Participation,
)


def participation_to_dict(entity: Participation) -> dict:
    return {
        "id": str(entity.id),
        "function_id": str(entity.function_id),
        "created_at": entity.created_at.isoformat(),
        "table_reference": entity.table_reference,
    }


def participation_from_dict(data: dict) -> Participation:
    return Participation(
        id=UUID(data["id"]),
        function_id=UUID(data["function_id"]),
        created_at=datetime.fromisoformat(data["created_at"]),
        table_reference=data.get("table_reference"),
    )


def authorization_to_dict(entity: Authorization) -> dict:
    return {
        "id": str(entity.id),
        "participation_id": str(entity.participation_id),
        "purpose": entity.purpose,
        "granted": entity.granted,
        "recorded_at": entity.recorded_at.isoformat(),
    }


def authorization_from_dict(data: dict) -> Authorization:
    return Authorization(
        id=UUID(data["id"]),
        participation_id=UUID(data["participation_id"]),
        purpose=data["purpose"],
        granted=data["granted"],
        recorded_at=datetime.fromisoformat(data["recorded_at"]),
    )


def media_asset_to_dict(entity: MediaAsset) -> dict:
    return {
        "id": str(entity.id),
        "provenance": entity.provenance,
        "created_at": entity.created_at.isoformat(),
        "derived_from": [str(asset_id) for asset_id in entity.derived_from],
    }


def media_asset_from_dict(data: dict) -> MediaAsset:
    return MediaAsset(
        id=UUID(data["id"]),
        provenance=data["provenance"],
        created_at=datetime.fromisoformat(data["created_at"]),
        derived_from=tuple(
            UUID(asset_id) for asset_id in data.get("derived_from", [])
        ),
    )
