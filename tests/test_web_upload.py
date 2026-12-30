from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

import pytest

from event_media_platform.application.media_ingestion_errors import (
    MediaIngestionConflict,
)
from event_media_platform.presentation.web.app import create_app


class FakeFunctionReader:
    def exists(self, function_id):
        return True


class FakeParticipationRepository:
    def __init__(self, participation):
        self.participation = participation

    def get(self, participation_id):
        """Return a participation by its identifier."""
        if self.participation.id == participation_id:
            return self.participation
        return None

    def get_by_id(self, participation_id):
        return self.get(participation_id)

    def get_current(self, browser_reference, function_id):
        if (
            self.participation.browser_reference == browser_reference
            and self.participation.function_id == function_id
            and self.participation.is_current
        ):
            return self.participation
        return None


class FakeAuthorizationRepository:
    """Provide an explicit individual-delivery grant for HTTP tests."""

    def __init__(self, granted=True):
        self.granted = granted

    def get_by_participation(self, participation_id):
        if not self.granted:
            return []

        from event_media_platform.domain.entities import Authorization

        return [
            Authorization(
                id=uuid4(),
                participation_id=participation_id,
                purpose="INDIVIDUAL_DELIVERY",
                granted=True,
                recorded_at=datetime.now(timezone.utc),
                decision_sequence=1,
            )
        ]

class FakeParticipationMediaRepository:
    """Track media associations created by successful fake ingestion."""

    def __init__(self):
        self.associations = {}

    def list_media_asset_ids(self, participation_id):
        return list(self.associations.get(participation_id, []))

    def associate(self, participation_id, media_asset_id):
        self.associations.setdefault(participation_id, []).append(media_asset_id)


class FakeMediaIngestionService:
    """Simulate atomic ingestion checks for web endpoint tests."""

    def __init__(self, participation_media, authorizations):
        self.calls = []
        self.participation_media = participation_media
        self.authorizations = authorizations

    def ingest_stream(self, participation_id, stream):
        """Reject conflicts before recording a successful ingestion."""
        if not self.authorizations.granted:
            raise MediaIngestionConflict(
                "Individual delivery is not authorized"
            )

        if self.participation_media.list_media_asset_ids(participation_id):
            raise MediaIngestionConflict(
                "This participation already has a received video"
            )

        content = stream.read()

        self.calls.append(
            {
                "participation_id": participation_id,
                "content": content,
            }
        )
        self.participation_media.associate(participation_id, uuid4())


@pytest.fixture
def setup_upload():
    from event_media_platform.domain.entities import Participation

    function_id = uuid4()
    participation_id = uuid4()

    participation = Participation(
        id=participation_id,
        function_id=function_id,
        table_reference="mesa-1",
        browser_reference="browser-test",
        is_current=True,
        created_at=datetime.now(timezone.utc),
    )

    participations = FakeParticipationRepository(participation)
    authorizations = FakeAuthorizationRepository()
    participation_media = FakeParticipationMediaRepository()
    ingestion = FakeMediaIngestionService(
        participation_media,
        authorizations,
    )

    app = create_app(
        functions=FakeFunctionReader(),
        participations=participations,
        authorizations=authorizations,
        active_function_id=function_id,
        secret_key="test-secret",
        media_ingestion_service=ingestion,
        participation_media=participation_media,
    )
    app.config.update(TESTING=True)

    client = app.test_client()
    with client.session_transaction() as session:
        session["browser_reference"] = "browser-test"
        session["csrf_token"] = "csrf-test"

    return client, participation, ingestion, authorizations, participations


def test_upload_without_csrf_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={"file": (BytesIO(b"video"), "video.mp4")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert ingestion.calls == []


def test_upload_without_file_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={"csrf_token": "csrf-test"},
    )

    assert response.status_code == 400
    assert ingestion.calls == []


def test_upload_with_invalid_participation_id_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload

    response = client.post(
        f"/participaciones/{uuid4()}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 404
    assert ingestion.calls == []


def test_upload_uses_ingestion_service_stream(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code in (200, 302)
    assert len(ingestion.calls) == 1
    assert ingestion.calls[0]["participation_id"] == participation.id
    assert ingestion.calls[0]["content"] == b"video-content"


def test_second_upload_for_same_participation_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload

    first_response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"first-video"), "first.mp4"),
        },
        content_type="multipart/form-data",
    )
    assert first_response.status_code == 302
    assert len(ingestion.calls) == 1

    second_response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"second-video"), "second.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert second_response.status_code == 409
    assert len(ingestion.calls) == 1


def test_replacement_participation_can_receive_its_first_video(setup_upload):
    from event_media_platform.domain.entities import Participation

    client, previous, ingestion, authorizations, participations = setup_upload
    replacement = Participation(
        id=uuid4(),
        function_id=previous.function_id,
        table_reference=previous.table_reference,
        browser_reference=previous.browser_reference,
        is_current=True,
        created_at=datetime.now(timezone.utc),
    )
    participations.participation = replacement

    response = client.post(
        f"/participaciones/{replacement.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"replacement-video"), "replacement.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert len(ingestion.calls) == 1
    assert ingestion.calls[0]["participation_id"] == replacement.id


def test_upload_without_individual_delivery_authorization_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload
    authorizations.granted = False

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 409
    assert ingestion.calls == []


def test_upload_from_another_browser_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload
    with client.session_transaction() as session:
        session["browser_reference"] = "another-browser"

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 404
    assert ingestion.calls == []


def test_upload_from_replaced_participation_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload
    replaced = replace(participation, is_current=False, superseded_by=uuid4())
    participations.participation = replaced

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 409
    assert ingestion.calls == []


def test_upload_empty_file_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b""), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert ingestion.calls == []


def test_upload_from_another_function_is_rejected(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload
    foreign_participation = replace(
        participation,
        function_id=uuid4(),
    )
    participations.participation = foreign_participation

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 404
    assert ingestion.calls == []


def test_upload_without_ingestion_service_returns_503(setup_upload):
    client, participation, ingestion, authorizations, participations = setup_upload

    from event_media_platform.presentation.web.app import create_app

    app = create_app(
        functions=FakeFunctionReader(),
        participations=participations,
        authorizations=authorizations,
        active_function_id=participation.function_id,
        secret_key="test-secret",
    )
    app.config.update(TESTING=True)

    client = app.test_client()
    with client.session_transaction() as session:
        session["browser_reference"] = participation.browser_reference
        session["csrf_token"] = "csrf-test"

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 503
    assert ingestion.calls == []


def test_upload_exceeding_size_limit_is_rejected(setup_upload, monkeypatch):
    import event_media_platform.presentation.web.app as web_app

    client, participation, ingestion, authorizations, participations = setup_upload
    monkeypatch.setattr(web_app, "MAX_UPLOAD_BYTES", 8)

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"123456789"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 413
    assert ingestion.calls == []


def test_upload_invalid_video_content_returns_400(setup_upload, monkeypatch):
    from event_media_platform.infrastructure.media.ffprobe_media_content_validator import (
        MediaContentValidationError,
    )

    client, participation, ingestion, authorizations, participations = setup_upload

    def reject_video(participation_id, stream):
        raise MediaContentValidationError("Invalid video")

    monkeypatch.setattr(ingestion, "ingest_stream", reject_video)

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"not-a-video"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert ingestion.calls == []


def test_upload_storage_failure_returns_500(setup_upload, monkeypatch):
    from event_media_platform.application.media_ingestion_service import (
        MediaIngestionError,
    )

    client, participation, ingestion, authorizations, participations = setup_upload

    def fail_ingestion(participation_id, stream):
        raise MediaIngestionError("Storage failure")

    monkeypatch.setattr(ingestion, "ingest_stream", fail_ingestion)

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 500
    assert b"Storage failure" not in response.data


def test_upload_concurrent_authorization_revocation_returns_409(
    setup_upload,
    monkeypatch,
):
    client, participation, ingestion, authorizations, participations = setup_upload

    def reject_ingestion(participation_id, stream):
        raise MediaIngestionConflict("Authorization revoked")

    monkeypatch.setattr(ingestion, "ingest_stream", reject_ingestion)

    response = client.post(
        f"/participaciones/{participation.id}/media",
        data={
            "csrf_token": "csrf-test",
            "file": (BytesIO(b"video-content"), "video.mp4"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 409


def test_get_seekable_stream_size_rejects_non_seekable_stream():
    from event_media_platform.presentation.web.app import (
        _get_seekable_stream_size,
    )

    class NonSeekableStream:
        def seek(self, *args):
            raise OSError("Stream is not seekable")

    with pytest.raises(ValueError, match="must be seekable"):
        _get_seekable_stream_size(NonSeekableStream())
