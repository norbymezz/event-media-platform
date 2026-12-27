import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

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


class WebAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "test.sqlite3"

        self.database = SQLiteDatabase(database_path)
        self.database.initialize()

        self.functions = SQLiteFunctionRepository(self.database)
        self.participations = SQLiteParticipationRepository(self.database)
        self.authorizations = SQLiteAuthorizationRepository(self.database)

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

    def test_new_participation_shows_two_independent_undecided_purposes(self):
        response = self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Entrega individual del video", response.data)
        self.assertIn(b"Publicaci", response.data)
        self.assertEqual(
            response.data.count(b"Sin decisi"),
            2,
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

        replacement = self.participations.find_current(
            self.browser_reference(),
            self.function_id,
            self.table_reference,
        )

        self.assertIsNotNone(replacement)
        self.assertNotEqual(replacement.id, participation.id)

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


if __name__ == "__main__":
    unittest.main()
