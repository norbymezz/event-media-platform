from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from event_media_platform.application.media_delivery_service import (
    MediaDeliveryNotFound,
)
from event_media_platform.presentation.web.app import create_app


class FakeFunctionReader:
    """Provide the active function required by the web application."""

    def exists(self, function_id):
        return True


class FakeParticipationRepository:
    """Expose one participation to the HTTP endpoint."""

    def __init__(self, participation):
        self.participation = participation

    def get(self, participation_id):
        if self.participation.id == participation_id:
            return self.participation
        return None

    def get_by_id(self, participation_id):
        return self.get(participation_id)

    def get_current(self, browser_reference, function_id):
        participation = self.participation

        if (
            participation.browser_reference == browser_reference
            and participation.function_id == function_id
            and participation.is_current
        ):
            return participation

        return None


class FakeAuthorizationRepository:
    """Provide the authorization repository required by create_app."""

    def get_by_participation(self, participation_id):
        return []


class FakeMediaDeliveryService:
    """Return controlled content or access errors for HTTP tests."""

    def __init__(self, content=b"video-content", error=None):
        self.content = content
        self.error = error
        self.calls = []

    def retrieve(self, participation_id, media_asset_id):
        self.calls.append((participation_id, media_asset_id))

        if self.error is not None:
            raise self.error

        return self.content


@pytest.fixture
def setup_delivery():
    """Create an isolated browser session and delivery endpoint."""
    from event_media_platform.domain.entities import Participation

    function_id = uuid4()
    participation = Participation(
        id=uuid4(),
        function_id=function_id,
        table_reference="mesa-1",
        browser_reference="browser-test",
        is_current=True,
        created_at=datetime.now(timezone.utc),
    )

    participations = FakeParticipationRepository(participation)
    delivery = FakeMediaDeliveryService()

    app = create_app(
        functions=FakeFunctionReader(),
        participations=participations,
        authorizations=FakeAuthorizationRepository(),
        active_function_id=function_id,
        secret_key="test-secret",
        media_delivery_service=delivery,
    )
    app.config.update(TESTING=True)

    client = app.test_client()

    with client.session_transaction() as session:
        session["browser_reference"] = "browser-test"

    return client, participation, participations, delivery


def test_download_returns_original_content(setup_delivery):
    client, participation, participations, delivery = setup_delivery
    media_asset_id = uuid4()

    response = client.get(
        f"/participaciones/{participation.id}/media/{media_asset_id}"
    )

    assert response.status_code == 200
    assert response.data == b"video-content"
    assert response.mimetype == "application/octet-stream"
    assert response.headers["Content-Disposition"].startswith("attachment;")
    assert str(media_asset_id) in response.headers["Content-Disposition"]
    assert delivery.calls == [(participation.id, media_asset_id)]


def test_download_with_invalid_identifiers_returns_not_found(setup_delivery):
    client, participation, participations, delivery = setup_delivery

    response = client.get(
        f"/participaciones/{participation.id}/media/not-a-uuid"
    )

    assert response.status_code == 404
    assert delivery.calls == []


def test_download_from_another_browser_is_not_found(setup_delivery):
    client, participation, participations, delivery = setup_delivery
    participations.participation = replace(
        participation,
        browser_reference="another-browser",
    )

    response = client.get(
        f"/participaciones/{participation.id}/media/{uuid4()}"
    )

    assert response.status_code == 404
    assert delivery.calls == []


def test_download_from_another_function_is_not_found(setup_delivery):
    client, participation, participations, delivery = setup_delivery
    participations.participation = replace(
        participation,
        function_id=uuid4(),
    )

    response = client.get(
        f"/participaciones/{participation.id}/media/{uuid4()}"
    )

    assert response.status_code == 404
    assert delivery.calls == []


def test_download_of_replaced_participation_returns_conflict(setup_delivery):
    client, participation, participations, delivery = setup_delivery
    participations.participation = replace(
        participation,
        is_current=False,
        superseded_by=uuid4(),
    )

    response = client.get(
        f"/participaciones/{participation.id}/media/{uuid4()}"
    )

    assert response.status_code == 409
    assert delivery.calls == []


def test_download_without_authorization_returns_forbidden(setup_delivery):
    client, participation, participations, delivery = setup_delivery
    delivery.error = PermissionError("Individual delivery is not authorized")

    response = client.get(
        f"/participaciones/{participation.id}/media/{uuid4()}"
    )

    assert response.status_code == 403
    assert len(delivery.calls) == 1


def test_download_of_unavailable_media_returns_not_found(setup_delivery):
    client, participation, participations, delivery = setup_delivery
    delivery.error = MediaDeliveryNotFound("Media content does not exist")

    response = client.get(
        f"/participaciones/{participation.id}/media/{uuid4()}"
    )

    assert response.status_code == 404
    assert len(delivery.calls) == 1


def test_download_without_delivery_service_returns_unavailable(setup_delivery):
    _, participation, _, _ = setup_delivery

    function_id = participation.function_id
    participations = FakeParticipationRepository(participation)

    app = create_app(
        functions=FakeFunctionReader(),
        participations=participations,
        authorizations=FakeAuthorizationRepository(),
        active_function_id=function_id,
        secret_key="test-secret",
    )
    app.config.update(TESTING=True)

    client = app.test_client()
    with client.session_transaction() as session:
        session["browser_reference"] = participation.browser_reference

    response = client.get(
        f"/participaciones/{participation.id}/media/{uuid4()}"
    )

    assert response.status_code == 503