"""Adaptadores de almacenamiento físico de la infraestructura."""

from event_media_platform.infrastructure.storage.local_file_media_storage import (
    LocalFileMediaStorage,
    StorageReceipt,
)

__all__ = [
    "LocalFileMediaStorage",
    "StorageReceipt",
]
