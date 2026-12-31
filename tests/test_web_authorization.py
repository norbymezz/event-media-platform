import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from event_media_platform.domain.entities import DeliveryChannel
from event_media_platform.infrastructure.persistence.sqlite_authorization_repository import (
    SQLiteAuthorizationRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.persistence.sqlite_function_repository import (
    SQLiteFunctionRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_repository import (
    SQLiteParticipationRepository,
)
from event_media_platform.presentation.web.app import create_app


class FakeParticipationMediaRepository:
    """Expose persisted media associations to authorization endpoint tests."""

    def __init__(self):
        self.associations = {}

    def list_media_asset_ids(self, participation_id):
        return list(self.associations.get(participation_id, []))

    def associate(self, participation_id, media_asset_id):
        self.associations.setdefault(participation_id, []).append(media_asset_id)


class FakeDeliveryDestinationService:
    """Keep delivery destinations in memory for endpoint tests."""

    def __init__(self):
        self.destinations = {}

    def get_by_participation(self, participation_id):
        return list(self.destinations.get(participation_id, []))

    def create(self, participation_id, channel, value):
        destination = SimpleNamespace(
            id=uuid4(), channel=channel, value=value
        )
        self.destinations.setdefault(participation_id, []).append(destination)
        return destination

    def update(self, participation_id, destination_id, channel, value):
        for destination in self.destinations.get(participation_id, []):
            if destination.id == destination_id:
                destination.channel = channel
                destination.value = value
                return destination
        return None

class WebAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "test.sqlite3"

        self.database = SQLiteDatabase(database_path)
        self.database.initialize()

        self.functions = SQLiteFunctionRepository(self.database)
        self.participations = SQLiteParticipationRepository(self.database)
        self.authorizations = SQLiteAuthorizationRepository(self.database)
        self.participation_media = FakeParticipationMediaRepository()
        self.delivery_destinations = FakeDeliveryDestinationService()

        self.function_id = uuid4()
        self.table_reference = "Mesa 1"

        self.functions.provision(
            function_id=self.function_id,
            show_script_id=str(uuid4()),
            scheduled_at=datetime(
                2030, 1, 1, 20, 0, tzinfo=timezone.utc
            ),
            table_references=(self.table_reference,),
        )

        self.app = create_app(
            functions=self.functions,
            participations=self.participations,
            authorizations=self.authorizations,
            active_function_id=self.function_id,
            secret_key="test-secret-key",
            participation_media=self.participation_media,
            delivery_destination_service=self.delivery_destinations,
        )
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def csrf_token(self, client=None):
        client = client or self.client
        response = client.get(f"/mesa/{self.table_reference}")
        self.assertEqual(response.status_code, 200)

        match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            response.data,
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def browser_reference(self, client=None):
        client = client or self.client
        with client.session_transaction() as browser_session:
            return browser_session["browser_reference"]

    def create_current_participation(self, client=None):
        client = client or self.client
        token = self.csrf_token(client)

        response = client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 200)

        participation = self.participations.find_current(
            self.browser_reference(client),
            self.function_id,
            self.table_reference,
        )
        self.assertIsNotNone(participation)
        return participation, token

    def record_received_media(self, participation):
        """Represent a successfully persisted original and its association."""
        self.participation_media.associate(participation.id, uuid4())

    def submit_finalization(self, participation, token, email, client=None):
        client = client or self.client
        return client.post(
            f"/participaciones/{participation.id}/finalizar",
            data={"csrf_token": token, "email": email},
        )

    def submit_decision(
        self,
        participation,
        token,
        purpose,
        decision,
        client=None,
    ):
        client = client or self.client
        return client.post(
            f"/participaciones/{participation.id}/autorizaciones/{purpose}",
            data={
                "csrf_token": token,
                "decision": decision,
            },
        )

    def test_new_participation_requests_only_individual_delivery(self):
        response = self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Entrega individual del video", response.data)
        self.assertNotIn(b"Publicaci", response.data)
        self.assertEqual(response.data.count(b"Sin decisi"), 1)

    def test_granted_delivery_is_displayed_without_redundant_controls(self):
        """Verify the granted state is shown without redundant consent actions."""
        participation, token = self.create_current_participation()

        response = self.submit_decision(
            participation,
            token,
            "INDIVIDUAL_DELIVERY",
            "grant",
        )
        self.assertEqual(response.status_code, 302)

        page = self.client.get(f"/mesa/{self.table_reference}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Entrega individual autorizada.", page.data)
        self.assertIn(
            f"Referencia de participaci\u00f3n: {participation.id}".encode("utf-8"),
            page.data,
        )
        self.assertNotIn(
            b"/autorizaciones/INDIVIDUAL_DELIVERY",
            page.data,
        )

    def test_grant_and_deny_are_recorded_independently(self):
        participation, token = self.create_current_participation()

        response = self.submit_decision(
            participation,
            token,
            "INDIVIDUAL_DELIVERY",
            "grant",
        )
        self.assertEqual(response.status_code, 302)

        self.record_received_media(participation)
        response = self.submit_decision(
            participation,
            token,
            "PUBLICATION",
            "deny",
        )
        self.assertEqual(response.status_code, 302)

        history = self.authorizations.get_by_participation(
            participation.id
        )
        decisions = {
            item.purpose: item.granted
            for item in history
        }

        self.assertEqual(
            decisions,
            {
                "INDIVIDUAL_DELIVERY": True,
                "PUBLICATION": False,
            },
        )

    def test_latest_decision_is_displayed_and_prevails(self):
        participation, token = self.create_current_participation()
        self.record_received_media(participation)

        self.submit_decision(
            participation,
            token,
            "PUBLICATION",
            "grant",
        )
        self.submit_decision(
            participation,
            token,
            "PUBLICATION",
            "deny",
        )

        response = self.client.get(f"/mesa/{self.table_reference}")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"no autorizado", response.data)

        history = self.authorizations.get_by_participation(
            participation.id
        )
        publication = [
            item for item in history
            if item.purpose == "PUBLICATION"
        ]

        self.assertEqual(len(publication), 2)
        self.assertFalse(publication[-1].granted)

    def test_publication_authorization_is_rejected_before_video_receipt(self):
        participation, token = self.create_current_participation()

        response = self.submit_decision(
            participation,
            token,
            "PUBLICATION",
            "grant",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.authorizations.get_by_participation(participation.id),
            [],
        )

    def test_authorization_requires_csrf(self):
        participation, _ = self.create_current_participation()

        response = self.client.post(
            f"/participaciones/{participation.id}/autorizaciones/PUBLICATION",
            data={"decision": "grant"},
        )

        self.assertEqual(response.status_code, 400)

    def test_another_browser_cannot_authorize_participation(self):
        participation, _ = self.create_current_participation()

        other_client = self.app.test_client()
        other_token = self.csrf_token(other_client)

        response = self.submit_decision(
            participation,
            other_token,
            "PUBLICATION",
            "grant",
            client=other_client,
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.authorizations.get_by_participation(participation.id),
            [],
        )

    def test_unknown_purpose_is_rejected(self):
        participation, token = self.create_current_participation()

        response = self.submit_decision(
            participation,
            token,
            "ARBITRARY_PURPOSE",
            "grant",
        )

        self.assertEqual(response.status_code, 404)

    def test_invalid_decision_is_rejected(self):
        participation, token = self.create_current_participation()

        response = self.submit_decision(
            participation,
            token,
            "PUBLICATION",
            "maybe",
        )

        self.assertEqual(response.status_code, 400)

    def test_replaced_participation_cannot_receive_new_authorization(self):
        participation, token = self.create_current_participation()

        replacement_response = self.client.post(
            f"/participaciones/{participation.id}/reemplazar",
            data={"csrf_token": token},
        )
        self.assertEqual(replacement_response.status_code, 200)

        response = self.submit_decision(
            participation,
            token,
            "PUBLICATION",
            "grant",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.authorizations.get_by_participation(participation.id),
            [],
        )

    def test_replacement_does_not_transfer_authorizations(self):
        participation, token = self.create_current_participation()

        self.submit_decision(
            participation,
            token,
            "INDIVIDUAL_DELIVERY",
            "grant",
        )

        response = self.client.post(
            f"/participaciones/{participation.id}/reemplazar",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            f"Referencia anterior: {participation.id}".encode("ascii"),
            response.data,
        )

        replacement = self.participations.find_current(
            self.browser_reference(),
            self.function_id,
            self.table_reference,
        )

        self.assertIsNotNone(replacement)
        self.assertNotEqual(replacement.id, participation.id)
        self.assertIn(
            f"Referencia nueva: {replacement.id}".encode("ascii"),
            response.data,
        )

        self.assertEqual(
            len(
                self.authorizations.get_by_participation(
                    participation.id
                )
            ),
            1,
        )
        self.assertEqual(
            self.authorizations.get_by_participation(
                replacement.id
            ),
            [],
        )
        self.assertEqual(
            self.participation_media.list_media_asset_ids(replacement.id),
            [],
        )


    def test_finalization_accepts_individual_grant_and_publication_denial(self):
        participation, token = self.create_current_participation()
        self.record_received_media(participation)

        response = self.submit_decision(
            participation, token, "INDIVIDUAL_DELIVERY", "grant"
        )
        self.assertEqual(response.status_code, 302)

        response = self.submit_decision(
            participation, token, "PUBLICATION", "deny"
        )
        self.assertEqual(response.status_code, 302)

        response = self.submit_finalization(
            participation, token, "persona@example.com"
        )
        self.assertEqual(response.status_code, 302)
        destinations = self.delivery_destinations.get_by_participation(
            participation.id
        )
        self.assertEqual(len(destinations), 1)
        self.assertEqual(destinations[0].value, "persona@example.com")

        page = self.client.get(f"/mesa/{self.table_reference}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(
            b"La participaci\xc3\xb3n qued\xc3\xb3 finalizada.",
            page.data,
        )

    def test_finalization_requires_individual_delivery_authorization(self):
        participation, token = self.create_current_participation()
        self.record_received_media(participation)
        self.submit_decision(participation, token, "PUBLICATION", "deny")
        self.delivery_destinations.create(
            participation.id, DeliveryChannel.EMAIL, "previo@example.com"
        )

        response = self.submit_finalization(
            participation, token, "persona@example.com"
        )
        self.assertEqual(response.status_code, 409)

        page = self.client.get(f"/mesa/{self.table_reference}")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(
            b"La participaci\xc3\xb3n qued\xc3\xb3 finalizada.",
            page.data,
        )
        destinations = self.delivery_destinations.get_by_participation(
            participation.id
        )
        self.assertEqual(destinations[0].value, "previo@example.com")

    def test_latest_individual_delivery_denial_blocks_finalization(self):
        participation, token = self.create_current_participation()
        self.record_received_media(participation)
        self.submit_decision(participation, token, "INDIVIDUAL_DELIVERY", "grant")
        self.submit_decision(participation, token, "INDIVIDUAL_DELIVERY", "deny")
        self.submit_decision(participation, token, "PUBLICATION", "deny")

        response = self.submit_finalization(
            participation, token, "persona@example.com"
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.delivery_destinations.get_by_participation(participation.id),
            [],
        )

    def test_finalization_rejects_invalid_email(self):
        participation, token = self.create_current_participation()
        self.record_received_media(participation)
        self.submit_decision(participation, token, "INDIVIDUAL_DELIVERY", "grant")
        self.submit_decision(participation, token, "PUBLICATION", "deny")

        response = self.submit_finalization(
            participation, token, "not-an-email"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.delivery_destinations.get_by_participation(participation.id),
            [],
        )

if __name__ == "__main__":
    unittest.main()
