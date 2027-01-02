import hashlib
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from event_media_platform.infrastructure.storage.local_file_media_storage import (
    LocalFileMediaStorage,
)


class LocalFileMediaStorageTests(unittest.TestCase):
    """Pruebas del almacenamiento físico local de archivos audiovisuales."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "media"
        self.storage = LocalFileMediaStorage(
            self.root,
            max_file_size_bytes=20,
            chunk_size_bytes=4,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_store_and_retrieve_bytes(self) -> None:
        media_id = uuid4()
        content = b"video-content"

        self.storage.store(media_id, content)

        self.assertEqual(self.storage.retrieve(media_id), content)

    def test_store_stream_writes_in_blocks_and_returns_integrity_data(self) -> None:
        media_id = uuid4()
        content = b"0123456789"

        receipt = self.storage.store_stream(
            media_id,
            BytesIO(content),
        )

        self.assertEqual(receipt.size_bytes, len(content))
        self.assertEqual(receipt.sha256, hashlib.sha256(content).hexdigest())
        self.assertEqual(self.storage.retrieve(media_id), content)

    def test_temporary_file_cleanup_after_publication(self) -> None:
        media_id = uuid4()
        content = b"video-content"

        if os.name == "nt":
            receipt = self.storage.store_stream(media_id, BytesIO(content))
            self.assertEqual(receipt.size_bytes, len(content))
            self.assertEqual(receipt.sha256, hashlib.sha256(content).hexdigest())
            self.assertEqual(self.storage.retrieve(media_id), content)
            self.assertEqual(list(self.root.glob(".*.tmp")), [])
            return

        original_unlink = Path.unlink
        temporary_unlink_attempts = 0

        def fail_first_temporary_unlink(
            path: Path,
            *args: object,
            **kwargs: object,
        ) -> None:
            nonlocal temporary_unlink_attempts

            if path.suffix == ".tmp":
                temporary_unlink_attempts += 1

                if temporary_unlink_attempts == 1:
                    raise PermissionError("temporary file is temporarily locked")

            original_unlink(path, *args, **kwargs)

        # Simula un bloqueo transitorio del temporal después de publicar
        # el destino. El segundo intento debe completar la limpieza.
        with patch.object(
            Path,
            "unlink",
            new=fail_first_temporary_unlink,
        ):
            receipt = self.storage.store_stream(
                media_id,
                BytesIO(content),
            )

        self.assertEqual(receipt.size_bytes, len(content))
        self.assertEqual(receipt.sha256, hashlib.sha256(content).hexdigest())
        self.assertEqual(self.storage.retrieve(media_id), content)
        self.assertEqual(temporary_unlink_attempts, 2)
        self.assertEqual(list(self.root.glob(".*.tmp")), [])

    def test_rejects_file_exceeding_configured_limit(self) -> None:
        media_id = uuid4()

        with self.assertRaisesRegex(ValueError, "tamaño máximo"):
            self.storage.store_stream(
                media_id,
                BytesIO(b"x" * 21),
            )

        self.assertIsNone(self.storage.retrieve(media_id))
        self.assertEqual(list(self.root.glob("*.tmp")), [])
        self.assertEqual(list(self.root.glob(".*.tmp")), [])

    def test_does_not_overwrite_existing_file(self) -> None:
        media_id = uuid4()
        self.storage.store(media_id, b"original")

        with self.assertRaises(FileExistsError):
            self.storage.store(media_id, b"replacement")

        self.assertEqual(self.storage.retrieve(media_id), b"original")

    def test_removes_temporary_file_when_source_fails(self) -> None:
        class FailingSource:
            def __init__(self) -> None:
                self.calls = 0

            def read(self, size: int) -> bytes:
                self.calls += 1
                if self.calls == 1:
                    return b"part"
                raise OSError("source interrupted")

        media_id = uuid4()

        with self.assertRaisesRegex(OSError, "interrupted"):
            self.storage.store_stream(media_id, FailingSource())

        self.assertIsNone(self.storage.retrieve(media_id))
        self.assertEqual(list(self.root.glob(".*.tmp")), [])

    def test_delete_is_idempotent(self) -> None:
        media_id = uuid4()
        self.storage.store(media_id, b"content")

        self.storage.delete(media_id)
        self.storage.delete(media_id)

        self.assertIsNone(self.storage.retrieve(media_id))

    def test_retrieve_unknown_asset_returns_none(self) -> None:
        self.assertIsNone(self.storage.retrieve(uuid4()))

    def test_rejects_invalid_identifier(self) -> None:
        with self.assertRaises(TypeError):
            self.storage.retrieve("not-a-uuid")

    def test_rejects_invalid_content_type(self) -> None:
        with self.assertRaises(TypeError):
            self.storage.store(uuid4(), "not-bytes")

    def test_rejects_invalid_configuration(self) -> None:
        with self.assertRaises(ValueError):
            LocalFileMediaStorage(self.root, max_file_size_bytes=0)

        with self.assertRaises(ValueError):
            LocalFileMediaStorage(self.root, chunk_size_bytes=0)

    def test_store_attempt_returns_opaque_key_and_integrity_data(self) -> None:
        job_id = uuid4()
        lease_token = uuid4()
        content = b"attempt-content"

        receipt = self.storage.store_attempt(
            job_id,
            lease_token,
            BytesIO(content),
        )

        self.assertEqual(receipt.size_bytes, len(content))
        self.assertEqual(receipt.sha256, hashlib.sha256(content).hexdigest())
        self.assertEqual(
            self.storage.retrieve_by_key(receipt.storage_key),
            content,
        )

    def test_same_attempt_cannot_overwrite_existing_content(self) -> None:
        job_id = uuid4()
        lease_token = uuid4()
        original_content = b"original-content"

        receipt = self.storage.store_attempt(
            job_id,
            lease_token,
            BytesIO(original_content),
        )

        with self.assertRaises(FileExistsError):
            self.storage.store_attempt(
                job_id,
                lease_token,
                BytesIO(b"changed-content"),
            )

        self.assertEqual(
            self.storage.retrieve_by_key(receipt.storage_key),
            original_content,
        )

    def test_attempts_with_different_tokens_are_isolated(self) -> None:
        job_id = uuid4()
        first_token = uuid4()
        second_token = uuid4()

        first = self.storage.store_attempt(
            job_id, first_token, BytesIO(b"first")
        )
        second = self.storage.store_attempt(
            job_id, second_token, BytesIO(b"second")
        )

        self.assertNotEqual(first.storage_key, second.storage_key)
        self.assertEqual(self.storage.retrieve_by_key(first.storage_key), b"first")
        self.assertEqual(self.storage.retrieve_by_key(second.storage_key), b"second")

    def test_attempts_with_different_jobs_are_isolated(self) -> None:
        lease_token = uuid4()

        first = self.storage.store_attempt(
            uuid4(), lease_token, BytesIO(b"first")
        )
        second = self.storage.store_attempt(
            uuid4(), lease_token, BytesIO(b"second")
        )

        self.assertNotEqual(first.storage_key, second.storage_key)
        self.assertEqual(self.storage.retrieve_by_key(first.storage_key), b"first")
        self.assertEqual(self.storage.retrieve_by_key(second.storage_key), b"second")

    def test_delete_attempt_by_key_is_idempotent(self) -> None:
        receipt = self.storage.store_attempt(
            uuid4(), uuid4(), BytesIO(b"content")
        )

        self.storage.delete_by_key(receipt.storage_key)
        self.storage.delete_by_key(receipt.storage_key)

        self.assertIsNone(self.storage.retrieve_by_key(receipt.storage_key))

    def test_attempt_storage_rejects_invalid_identifiers(self) -> None:
        with self.assertRaises(TypeError):
            self.storage.store_attempt("invalid", uuid4(), BytesIO(b"x"))
        with self.assertRaises(TypeError):
            self.storage.store_attempt(uuid4(), "invalid", BytesIO(b"x"))

    def test_storage_key_rejects_noncanonical_or_invalid_values(self) -> None:
        with self.assertRaises(TypeError):
            self.storage.retrieve_by_key(uuid4())
        with self.assertRaises(ValueError):
            self.storage.retrieve_by_key("../outside.media")
        with self.assertRaises(ValueError):
            self.storage.delete_by_key(str(uuid4()).upper())

    def test_attempt_storage_respects_file_size_limit(self) -> None:
        with self.assertRaises(ValueError):
            self.storage.store_attempt(
                uuid4(), uuid4(), BytesIO(b"x" * 21)
            )

        self.assertEqual(list(self.root.glob("*.media")), [])
        self.assertEqual(list(self.root.glob(".*.tmp")), [])

    def test_open_read_returns_readable_stream_for_existing_asset(self) -> None:
        media_id = uuid4()
        content = b"video-content"
        self.storage.store(media_id, content)

        source = self.storage.open_read(media_id)

        self.assertIsNotNone(source)
        try:
            self.assertEqual(source.read(), content)
        finally:
            source.close()

    def test_open_read_unknown_asset_returns_none(self) -> None:
        self.assertIsNone(self.storage.open_read(uuid4()))

    def test_removes_temporary_file_when_fsync_fails(self) -> None:
        media_id = uuid4()

        with patch(
            "event_media_platform.infrastructure.storage."
            "local_file_media_storage.os.fsync",
            side_effect=OSError("fsync failed"),
        ):
            with self.assertRaisesRegex(OSError, "fsync failed"):
                self.storage.store_stream(
                    media_id,
                    BytesIO(b"partial-content"),
                )

        self.assertIsNone(self.storage.retrieve(media_id))
        self.assertEqual(list(self.root.glob("*.media")), [])
        self.assertEqual(list(self.root.glob(".*.tmp")), [])

    def test_removes_temporary_file_when_publication_fails(self) -> None:
        media_id = uuid4()
        operation = "rename" if os.name == "nt" else "link"

        with patch(
            f"event_media_platform.infrastructure.storage."
            f"local_file_media_storage.os.{operation}",
            side_effect=OSError("publication failed"),
        ):
            with self.assertRaisesRegex(OSError, "publication failed"):
                self.storage.store_stream(
                    media_id,
                    BytesIO(b"complete-content"),
                )

        self.assertIsNone(self.storage.retrieve(media_id))
        self.assertEqual(list(self.root.glob("*.media")), [])
        self.assertEqual(list(self.root.glob(".*.tmp")), [])

    def test_preserves_source_error_when_temporary_cleanup_fails(self) -> None:
        class FailingSource:
            def __init__(self) -> None:
                self.calls = 0

            def read(self, size: int) -> bytes:
                self.calls += 1

                if self.calls == 1:
                    return b"part"

                raise OSError("source interrupted")

        media_id = uuid4()

        with patch.object(
            Path,
            "unlink",
            side_effect=PermissionError("cleanup denied"),
        ):
            with self.assertRaisesRegex(OSError, "source interrupted"):
                self.storage.store_stream(
                    media_id,
                    FailingSource(),
                )

        self.assertIsNone(self.storage.retrieve(media_id))
        self.assertEqual(list(self.root.glob("*.media")), [])

        temporary_files = list(self.root.glob(".*.tmp"))
        self.assertEqual(len(temporary_files), 1)

        # Limpieza de la prueba usando el método original.
        original_unlink = Path.unlink
        original_unlink(temporary_files[0])

    def test_preserves_published_file_when_temporary_cleanup_fails(
        self,
    ) -> None:
        if os.name == "nt":
            self.skipTest(
                "Windows publica mediante rename y no conserva el temporal."
            )

        media_id = uuid4()
        content = b"published-content"
        original_unlink = Path.unlink
        temporary_unlink_attempts = 0

        def fail_temporary_unlink(
            path: Path,
            *args: object,
            **kwargs: object,
        ) -> None:
            nonlocal temporary_unlink_attempts

            if path.suffix == ".tmp":
                temporary_unlink_attempts += 1
                raise PermissionError("persistent cleanup failure")

            original_unlink(path, *args, **kwargs)

        with patch.object(
            Path,
            "unlink",
            new=fail_temporary_unlink,
        ):
            receipt = self.storage.store_stream(
                media_id,
                BytesIO(content),
            )

        self.assertEqual(receipt.size_bytes, len(content))
        self.assertEqual(
            receipt.sha256,
            hashlib.sha256(content).hexdigest(),
        )
        self.assertEqual(self.storage.retrieve(media_id), content)

        temporary_files = list(self.root.glob(".*.tmp"))
        self.assertEqual(len(temporary_files), 1)
        self.assertEqual(temporary_unlink_attempts, 2)

        # Limpieza de la prueba usando el método original.
        original_unlink(temporary_files[0])


if __name__ == "__main__":
    unittest.main()
