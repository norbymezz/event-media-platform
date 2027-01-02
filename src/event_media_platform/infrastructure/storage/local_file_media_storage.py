import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import NAMESPACE_URL, UUID, uuid5


@dataclass(frozen=True, slots=True)
class StorageReceipt:
    """Describe el resultado verificable de almacenar un archivo."""

    size_bytes: int
    sha256: str


@dataclass(frozen=True, slots=True)
class AttemptStorageReceipt:
    """Identifica el archivo inmutable producido por un intento."""

    storage_key: str
    size_bytes: int
    sha256: str


class LocalFileMediaStorage:
    """Almacenamiento local de originales identificados mediante UUID.

    Los archivos se escriben primero en un temporal ubicado en el mismo
    directorio de destino. Una vez completada la escritura, se publican
    mediante una operación atómica que no reemplaza archivos existentes.

    El método store_stream permite transferir contenido por bloques,
    limitando el uso de memoria independientemente del tamaño del archivo.
    """

    def __init__(
        self,
        root_directory: str | Path,
        *,
        max_file_size_bytes: int = 2 * 1024 * 1024 * 1024,
        chunk_size_bytes: int = 1024 * 1024,
    ) -> None:
        if (
            isinstance(max_file_size_bytes, bool)
            or not isinstance(max_file_size_bytes, int)
            or max_file_size_bytes <= 0
        ):
            raise ValueError("max_file_size_bytes debe ser un entero positivo")

        if (
            isinstance(chunk_size_bytes, bool)
            or not isinstance(chunk_size_bytes, int)
            or chunk_size_bytes <= 0
        ):
            raise ValueError("chunk_size_bytes debe ser un entero positivo")

        self._root = Path(root_directory).resolve()
        self._max_file_size_bytes = max_file_size_bytes
        self._chunk_size_bytes = chunk_size_bytes

    def store(self, media_asset_id: UUID, content: bytes) -> None:
        """Almacena contenido en memoria mediante la misma ruta segura."""
        if not isinstance(content, bytes):
            raise TypeError("content debe ser bytes")

        from io import BytesIO

        self.store_stream(media_asset_id, BytesIO(content))

    def store_stream(
        self,
        media_asset_id: UUID,
        source: BinaryIO,
    ) -> StorageReceipt:
        """Escribe un flujo por bloques y devuelve tamaño y SHA-256.

        Si la lectura, escritura o publicación falla, intenta eliminar el temporal.
        El destino nunca se publica parcialmente ni se sobrescribe.
        """
        if not isinstance(media_asset_id, UUID):
            raise TypeError("media_asset_id debe ser UUID")

        if not callable(getattr(source, "read", None)):
            raise TypeError("source debe permitir lectura mediante read()")

        self._root.mkdir(parents=True, exist_ok=True)
        destination = self._path_for(media_asset_id)

        temporary_path: Path | None = None
        digest = hashlib.sha256()
        total_bytes = 0

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=f".{media_asset_id}.",
                suffix=".tmp",
                dir=self._root,
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)

                while True:
                    chunk = source.read(self._chunk_size_bytes)

                    if not isinstance(chunk, bytes):
                        raise TypeError("source.read() debe devolver bytes")

                    if not chunk:
                        break

                    total_bytes += len(chunk)

                    if total_bytes > self._max_file_size_bytes:
                        raise ValueError(
                            "El archivo supera el tamaño máximo permitido"
                        )

                    temporary_file.write(chunk)
                    digest.update(chunk)

                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            if os.name == "nt":
                # En Windows, rename publica atomicamente y no reemplaza
                # un destino existente. El temporal desaparece al moverlo.
                os.rename(temporary_path, destination)
                temporary_path = None
            else:
                # En otras plataformas, link publica sin sobrescribir.
                os.link(temporary_path, destination)

            if temporary_path is not None:
                try:
                    temporary_path.unlink()
                except OSError:
                    # El destino ya esta publicado. El bloque finally
                    # volvera a intentar limpiar el temporal.
                    pass
                else:
                    temporary_path = None

            return StorageReceipt(
                size_bytes=total_bytes,
                sha256=digest.hexdigest(),
            )

        finally:
            if temporary_path is not None:
                try:
                    # La limpieza es de mejor esfuerzo: no debe ocultar
                    # el error original ni invalidar un destino publicado.
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    # Si el sistema operativo impide eliminarlo, el archivo
                    # temporal puede quedar pendiente de limpieza posterior.
                    pass

    def retrieve(self, media_asset_id: UUID) -> bytes | None:
        """Devuelve el contenido almacenado o None si no existe."""
        path = self._path_for(media_asset_id)

        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None

    def open_read(self, media_asset_id: UUID) -> BinaryIO | None:
        """Abre el original para lectura binaria; el llamador lo cierra."""
        path = self._path_for(media_asset_id)

        try:
            return path.open("rb")
        except FileNotFoundError:
            return None

    def delete(self, media_asset_id: UUID) -> None:
        """Elimina un archivo; la operación es idempotente."""
        self._path_for(media_asset_id).unlink(missing_ok=True)

    def store_attempt(
        self,
        job_id: UUID,
        lease_token: UUID,
        source: BinaryIO,
    ) -> AttemptStorageReceipt:
        """Store an attempt under a key isolated by job and lease token."""
        storage_id = self._attempt_storage_id(job_id, lease_token)
        receipt = self.store_stream(storage_id, source)
        return AttemptStorageReceipt(
            storage_key=str(storage_id),
            size_bytes=receipt.size_bytes,
            sha256=receipt.sha256,
        )

    def retrieve_by_key(self, storage_key: str) -> bytes | None:
        """Retrieve content using a validated opaque storage key."""
        storage_id = self._storage_id_from_key(storage_key)
        return self.retrieve(storage_id)

    def delete_by_key(self, storage_key: str) -> None:
        """Delete one attempt file; the operation is idempotent."""
        storage_id = self._storage_id_from_key(storage_key)
        self.delete(storage_id)

    @staticmethod
    def _attempt_storage_id(job_id: UUID, lease_token: UUID) -> UUID:
        """Derive a stable physical identifier for one execution attempt."""
        if not isinstance(job_id, UUID):
            raise TypeError("job_id debe ser UUID")
        if not isinstance(lease_token, UUID):
            raise TypeError("lease_token debe ser UUID")
        return uuid5(
            NAMESPACE_URL,
            f"event-media-platform:normalization-attempt:{job_id}:{lease_token}",
        )

    @staticmethod
    def _storage_id_from_key(storage_key: str) -> UUID:
        """Accept only canonical UUID keys; never interpret arbitrary paths."""
        if not isinstance(storage_key, str):
            raise TypeError("storage_key debe ser str")
        try:
            storage_id = UUID(storage_key)
        except ValueError as error:
            raise ValueError("storage_key no es un UUID valido") from error
        if str(storage_id) != storage_key:
            raise ValueError("storage_key debe usar el formato UUID canonico")
        return storage_id

    def _path_for(self, media_asset_id: UUID) -> Path:
        if not isinstance(media_asset_id, UUID):
            raise TypeError("media_asset_id debe ser UUID")

        return self._root / f"{media_asset_id}.media"
