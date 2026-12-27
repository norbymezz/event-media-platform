import re
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.application.participation_service import (
    ParticipationService,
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
from event_media_platform.infrastructure.persistence.sqlite_authorization_repository import (
    SQLiteAuthorizationRepository,
)
from event_media_platform.presentation.web.app import create_app


class WebParticipationTests(unittest.TestCase):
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
            table_references=(self.table_reference, "Mesa 2"),
        )

        self.app = create_app(
            functions=self.functions,
            participations=self.participations,
            active_function_id=self.function_id,
            secret_key="test-secret-key",
            authorizations=self.authorizations,
        )
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def csrf_token(self, client=None):
        """Extract the CSRF token rendered in a page."""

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
        """Read the browser reference from the test client's session."""

        client = client or self.client
        with client.session_transaction() as browser_session:
            return browser_session["browser_reference"]

    def test_show_enabled_table(self):
        response = self.client.get(f"/mesa/{self.table_reference}")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Mesa 1", response.data)
        self.assertIn(b"Participar", response.data)

    def test_unknown_table_returns_not_found(self):
        response = self.client.get("/mesa/Mesa%2099")

        self.assertEqual(response.status_code, 404)

    def test_create_participation(self):
        token = self.csrf_token()

        response = self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": token},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Participaci", response.data)

        current = self.participations.find_current(
            self.browser_reference(),
            self.function_id,
            self.table_reference,
        )

        self.assertIsNotNone(current)
        self.assertTrue(current.is_current)

    def test_repeated_creation_returns_conflict(self):
        token = self.csrf_token()

        first_response = self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": token},
        )
        self.assertEqual(first_response.status_code, 200)

        second_response = self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": token},
        )

        self.assertEqual(second_response.status_code, 409)
        self.assertIn(b"Ya existe una participaci", second_response.data)
        self.assertIn(b"Confirmar reemplazo", second_response.data)

    def test_confirmed_replacement_preserves_history(self):
        token = self.csrf_token()

        self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": token},
        )

        previous = self.participations.find_current(
            self.browser_reference(),
            self.function_id,
            self.table_reference,
        )
        self.assertIsNotNone(previous)

        response = self.client.post(
            f"/participaciones/{previous.id}/reemplazar",
            data={"csrf_token": token},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"reemplazada", response.data)

        historical = self.participations.get(previous.id)
        self.assertFalse(historical.is_current)
        self.assertIsNotNone(historical.superseded_by)

        replacement = self.participations.get(historical.superseded_by)
        self.assertIsNotNone(replacement)
        self.assertTrue(replacement.is_current)
        self.assertEqual(
            replacement.browser_reference,
            previous.browser_reference,
        )

    def test_different_browsers_have_independent_participations(self):
        second_client = self.app.test_client()

        first_token = self.csrf_token(self.client)
        second_token = self.csrf_token(second_client)

        first_response = self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": first_token},
        )
        second_response = second_client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": second_token},
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)

        first_browser = self.browser_reference(self.client)
        second_browser = self.browser_reference(second_client)

        self.assertNotEqual(first_browser, second_browser)

        first_participation = self.participations.find_current(
            first_browser,
            self.function_id,
            self.table_reference,
        )
        second_participation = self.participations.find_current(
            second_browser,
            self.function_id,
            self.table_reference,
        )

        self.assertIsNotNone(first_participation)
        self.assertIsNotNone(second_participation)
        self.assertNotEqual(
            first_participation.id,
            second_participation.id,
        )

    def test_post_without_csrf_token_is_rejected(self):
        response = self.client.post(
            f"/mesa/{self.table_reference}/participar",
        )

        self.assertEqual(response.status_code, 400)

    def test_browser_cannot_replace_another_browsers_participation(self):
        first_token = self.csrf_token(self.client)

        self.client.post(
            f"/mesa/{self.table_reference}/participar",
            data={"csrf_token": first_token},
        )

        previous = self.participations.find_current(
            self.browser_reference(self.client),
            self.function_id,
            self.table_reference,
        )
        self.assertIsNotNone(previous)

        second_client = self.app.test_client()
        second_token = self.csrf_token(second_client)

        response = second_client.post(
            f"/participaciones/{previous.id}/reemplazar",
            data={"csrf_token": second_token},
        )

        self.assertEqual(response.status_code, 404)

        unchanged = self.participations.get(previous.id)
        self.assertTrue(unchanged.is_current)
        self.assertIsNone(unchanged.superseded_by)


if __name__ == "__main__":
    unittest.main()