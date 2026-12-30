import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from event_media_platform.domain.entities import MediaAsset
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
from event_media_platform.infrastructure.persistence.sqlite_media_asset_repository import (
    SQLiteMediaAssetRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_participation_media_repository import (
    SQLiteParticipationMediaRepository,
)
from event_media_platform.infrastructure.persistence.sqlite_delivery_destination_repository import (
    SQLiteDeliveryDestinationRepository,
)
from event_media_platform.application.delivery_destination_service import (
    DeliveryDestinationService,
)
from event_media_platform.presentation.web.run import (
    create_app_from_environment,
)


class WebRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "instance" / "test.sqlite3"
        )

        self.function_id = uuid4()

        self.settings = {
            "EVENT_MEDIA_FUNCTION_ID": str(self.function_id),
            "EVENT_MEDIA_SHOW_SCRIPT_ID": "show-script-test",
            "EVENT_MEDIA_SCHEDULED_AT": "2030-01-01T20:00:00+00:00",
            "EVENT_MEDIA_SECRET_KEY": "test-secret-key",
            "EVENT_MEDIA_DATABASE_PATH": str(self.database_path),
        }

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_runner_initializes_database_and_provisions_function(self):
        app = create_app_from_environment(self.settings)

        self.assertTrue(self.database_path.exists())
        self.assertEqual(
            app.config["EVENT_MEDIA_ACTIVE_FUNCTION_ID"],
            self.function_id,
        )

        database = SQLiteDatabase(self.database_path)
        functions = SQLiteFunctionRepository(database)

        self.assertTrue(functions.exists(self.function_id))
        self.assertEqual(
            functions.list_enabled_tables(self.function_id),
            ["Mesa 1", "Mesa 2"],
        )
        authorizations = SQLiteAuthorizationRepository(database)
        self.assertEqual(
            authorizations.get_by_participation(uuid4()),
            [],
        )

        destination_service = app.extensions[
            "delivery_destination_service"
        ]
        self.assertIsInstance(
            destination_service,
            DeliveryDestinationService,
        )
        destinations = SQLiteDeliveryDestinationRepository(database)
        self.assertEqual(
            destinations.get_by_participation(uuid4()),
            [],
        )

    def test_runner_supports_participation_and_authorization_http_flow(self):
        """Verify the runner wires persistent repositories into Flask routes."""
        app = create_app_from_environment(self.settings)
        app.config["TESTING"] = True
        client = app.test_client()

        # Open the table page to establish the browser session and CSRF token.
        page = client.get("/mesa/Mesa 1")
        self.assertEqual(page.status_code, 200)

        match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            page.data,
        )
        self.assertIsNotNone(match)
        csrf_token = match.group(1).decode()

        # Create a participation through the public HTTP endpoint.
        response = client.post(
            "/mesa/Mesa 1/participar",
            data={"csrf_token": csrf_token},
        )
        self.assertEqual(response.status_code, 200)

        with client.session_transaction() as browser_session:
            browser_reference = browser_session["browser_reference"]

        database = SQLiteDatabase(self.database_path)
        participations = SQLiteParticipationRepository(database)
        authorizations = SQLiteAuthorizationRepository(database)
        media_assets = SQLiteMediaAssetRepository(database)
        participation_media = SQLiteParticipationMediaRepository(database)

        participation = participations.find_current(
            browser_reference,
            self.function_id,
            "Mesa 1",
        )
        self.assertIsNotNone(participation)

        # The publication decision is available only after an original
        # asset has been persisted and associated with this participation.
        media_asset_id = uuid4()
        media_assets.add(
            MediaAsset(
                id=media_asset_id,
                provenance="SPECTATOR_UPLOAD",
                created_at=datetime.now(timezone.utc),
            )
        )
        participation_media.associate(participation.id, media_asset_id)

        # Record independent decisions through the HTTP authorization route.
        # Verify that publication consent is pending after video reception.
        page = client.get("/mesa/Mesa 1")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Sin decisi", page.data)
        for purpose, decision in (
            ("INDIVIDUAL_DELIVERY", "grant"),
            ("PUBLICATION", "deny"),
        ):
            response = client.post(
                f"/participaciones/{participation.id}/autorizaciones/{purpose}",
                data={
                    "csrf_token": csrf_token,
                    "decision": decision,
                },
            )
            self.assertEqual(response.status_code, 302)

        history = authorizations.get_by_participation(participation.id)
        # A recorded publication decision must expose the email destination form.
        page = client.get("/mesa/Mesa 1")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'id="delivery-email"', page.data)
        self.assertIn(b"Otros canales", page.data)
        self.assertNotIn(b"Autorizar", page.data)
        self.assertNotIn(b'id="video-upload-form"', page.data)

        self.assertEqual(len(history), 2)
        self.assertEqual(
            {
                item.purpose: item.granted
                for item in history
            },
            {
                "INDIVIDUAL_DELIVERY": True,
                "PUBLICATION": False,
            },
        )
        destinations = SQLiteDeliveryDestinationRepository(database)

        response = client.post(
            f"/participaciones/{participation.id}/finalizar",
            data={
                "csrf_token": csrf_token,
                "email": "espectador@example.com",
            },
        )
        self.assertEqual(response.status_code, 302)

        stored_destinations = destinations.get_by_participation(
            participation.id
        )
        self.assertEqual(len(stored_destinations), 1)
        self.assertEqual(stored_destinations[0].channel.name, "EMAIL")
        self.assertEqual(
            stored_destinations[0].value,
            "espectador@example.com",
        )

        response = client.post(
            f"/participaciones/{participation.id}/finalizar",
            data={
                "csrf_token": csrf_token,
                "email": "actualizado@example.com",
            },
        )
        self.assertEqual(response.status_code, 302)

        stored_destinations = destinations.get_by_participation(
            participation.id
        )
        self.assertEqual(len(stored_destinations), 1)
        self.assertEqual(
            stored_destinations[0].value,
            "actualizado@example.com",
        )

        # A fresh request must recover the completed state from persistent storage.
        page = client.get("/mesa/Mesa 1")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Gracias por participar", page.data)
        self.assertIn(b"actualizado@example.com", page.data)
        self.assertIn(b"no autorizaste la publicaci", page.data)
        self.assertNotIn(b'id="delivery-email"', page.data)
        self.assertNotIn(b'id="video-upload-form"', page.data)

        self.assertEqual(
            participation_media.list_media_asset_ids(participation.id),
            [media_asset_id],
        )
        self.assertEqual(
            len(authorizations.get_by_participation(participation.id)),
            2,
        )

    def test_runner_is_idempotent_across_restarts(self):
        first_app = create_app_from_environment(self.settings)
        second_app = create_app_from_environment(self.settings)

        self.assertEqual(
            first_app.config["EVENT_MEDIA_DATABASE_PATH"],
            second_app.config["EVENT_MEDIA_DATABASE_PATH"],
        )

        database = SQLiteDatabase(self.database_path)
        functions = SQLiteFunctionRepository(database)

        self.assertTrue(functions.exists(self.function_id))
        self.assertEqual(
            functions.list_enabled_tables(self.function_id),
            ["Mesa 1", "Mesa 2"],
        )

    def test_runner_rejects_missing_required_settings(self):
        settings = dict(self.settings)
        del settings["EVENT_MEDIA_SECRET_KEY"]

        with self.assertRaisesRegex(
            ValueError,
            "EVENT_MEDIA_SECRET_KEY",
        ):
            create_app_from_environment(settings)

    def test_runner_rejects_datetime_without_timezone(self):
        settings = dict(self.settings)
        settings["EVENT_MEDIA_SCHEDULED_AT"] = "2030-01-01T20:00:00"

        with self.assertRaisesRegex(ValueError, "timezone"):
            create_app_from_environment(settings)



    def test_runner_configures_media_storage_and_ffprobe(self):
        app = create_app_from_environment(self.settings)

        expected_storage = (
            Path("instance/media").resolve()
        )

        self.assertEqual(
            app.config["EVENT_MEDIA_STORAGE_PATH"],
            str(expected_storage),
        )
        self.assertEqual(
            app.config["EVENT_MEDIA_FFPROBE_EXECUTABLE"],
            "ffprobe",
        )

    def test_runner_accepts_custom_media_storage_and_ffprobe(self):
        settings = dict(self.settings)
        custom_storage = (
            Path(self.temporary_directory.name) / "custom-media"
        )
        settings["EVENT_MEDIA_STORAGE_PATH"] = str(custom_storage)
        settings["EVENT_MEDIA_FFPROBE_EXECUTABLE"] = "C:/tools/ffprobe.exe"

        app = create_app_from_environment(settings)

        self.assertEqual(
            app.config["EVENT_MEDIA_STORAGE_PATH"],
            str(custom_storage.resolve()),
        )
        self.assertEqual(
            app.config["EVENT_MEDIA_FFPROBE_EXECUTABLE"],
            "C:/tools/ffprobe.exe",
        )

    def test_runner_rejects_empty_media_storage_path(self):
        settings = dict(self.settings)
        settings["EVENT_MEDIA_STORAGE_PATH"] = "   "

        with self.assertRaisesRegex(
            ValueError,
            "EVENT_MEDIA_STORAGE_PATH",
        ):
            create_app_from_environment(settings)

    def test_runner_rejects_empty_ffprobe_executable(self):
        settings = dict(self.settings)
        settings["EVENT_MEDIA_FFPROBE_EXECUTABLE"] = "   "

        with self.assertRaisesRegex(
            ValueError,
            "EVENT_MEDIA_FFPROBE_EXECUTABLE",
        ):
            create_app_from_environment(settings)

    def test_runner_enables_media_upload_form(self):
        app = create_app_from_environment(self.settings)
        app.config["TESTING"] = True
        client = app.test_client()

        # Establish the browser session.
        initial_page = client.get("/mesa/Mesa 1")
        self.assertEqual(initial_page.status_code, 200)

        csrf_match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            initial_page.data,
        )
        self.assertIsNotNone(csrf_match)
        csrf_token = csrf_match.group(1).decode()

        # Create a current participation.
        participation_response = client.post(
            "/mesa/Mesa 1/participar",
            data={"csrf_token": csrf_token},
        )
        self.assertEqual(participation_response.status_code, 200)

        participation_match = re.search(
            rb"Referencia nueva:\s*([0-9a-f-]{36})",
            participation_response.data,
        )
        self.assertIsNotNone(participation_match)
        participation_id = participation_match.group(1).decode()

        csrf_match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            participation_response.data,
        )
        self.assertIsNotNone(csrf_match)
        csrf_token = csrf_match.group(1).decode()

        # Grant individual video delivery authorization.
        authorization_response = client.post(
            f"/participaciones/{participation_id}/autorizaciones/INDIVIDUAL_DELIVERY",
            data={
                "csrf_token": csrf_token,
                "decision": "grant",
            },
            follow_redirects=True,
        )
        self.assertEqual(authorization_response.status_code, 200)

        # Verify that the table page now exposes the upload form.
        table_page = client.get("/mesa/Mesa 1")
        self.assertEqual(table_page.status_code, 200)

        self.assertIn(b'enctype="multipart/form-data"', table_page.data)
        self.assertIn(b'name="file"', table_page.data)
        self.assertIn(b'accept="video/*"', table_page.data)

    def test_finalization_requires_video_and_publication_decision(self):
        app = create_app_from_environment(self.settings)
        app.config["TESTING"] = True
        client = app.test_client()

        page = client.get("/mesa/Mesa 1")
        self.assertEqual(page.status_code, 200)

        csrf_match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            page.data,
        )
        self.assertIsNotNone(csrf_match)
        csrf_token = csrf_match.group(1).decode()

        participation_response = client.post(
            "/mesa/Mesa 1/participar",
            data={"csrf_token": csrf_token},
        )
        self.assertEqual(participation_response.status_code, 200)

        participation_match = re.search(
            rb"Referencia nueva:\s*([0-9a-f-]{36})",
            participation_response.data,
        )
        self.assertIsNotNone(participation_match)
        participation_id = participation_match.group(1).decode()

        # Finalization must fail while no video is associated.
        response = client.post(
            f"/participaciones/{participation_id}/finalizar",
            data={
                "csrf_token": csrf_token,
                "email": "espectador@example.com",
            },
        )
        self.assertEqual(response.status_code, 409)

        # Persist and associate a video asset without recording PUBLICATION.
        database = SQLiteDatabase(self.database_path)
        media_assets = SQLiteMediaAssetRepository(database)
        participation_media = SQLiteParticipationMediaRepository(database)

        media_asset_id = uuid4()
        media_assets.add(
            MediaAsset(
                id=media_asset_id,
                provenance="SPECTATOR_UPLOAD",
                created_at=datetime.now(timezone.utc),
            )
        )
        participation_media.associate(
            UUID(participation_id),
            media_asset_id,
        )

        # Finalization must still fail until PUBLICATION has an explicit decision.
        response = client.post(
            f"/participaciones/{participation_id}/finalizar",
            data={
                "csrf_token": csrf_token,
                "email": "espectador@example.com",
            },
        )
        self.assertEqual(response.status_code, 409)

    def test_finalization_rejects_foreign_and_replaced_participations(self):
        app = create_app_from_environment(self.settings)
        app.config["TESTING"] = True

        owner_client = app.test_client()

        page = owner_client.get("/mesa/Mesa 1")
        csrf_match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            page.data,
        )
        self.assertIsNotNone(csrf_match)
        owner_csrf = csrf_match.group(1).decode()

        participation_response = owner_client.post(
            "/mesa/Mesa 1/participar",
            data={"csrf_token": owner_csrf},
        )
        self.assertEqual(participation_response.status_code, 200)

        participation_match = re.search(
            rb"Referencia nueva:\s*([0-9a-f-]{36})",
            participation_response.data,
        )
        self.assertIsNotNone(participation_match)
        participation_id = participation_match.group(1).decode()

        # A different browser must not access this participation.
        foreign_client = app.test_client()
        foreign_page = foreign_client.get("/mesa/Mesa 1")
        foreign_csrf_match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            foreign_page.data,
        )
        self.assertIsNotNone(foreign_csrf_match)
        foreign_csrf = foreign_csrf_match.group(1).decode()

        response = foreign_client.post(
            f"/participaciones/{participation_id}/finalizar",
            data={
                "csrf_token": foreign_csrf,
                "email": "ajeno@example.com",
            },
        )
        self.assertEqual(response.status_code, 404)

        # Replacing the participation invalidates its further operations.
        response = owner_client.post(
            f"/participaciones/{participation_id}/reemplazar",
            data={"csrf_token": owner_csrf},
        )
        self.assertEqual(response.status_code, 200)

        response = owner_client.post(
            f"/participaciones/{participation_id}/finalizar",
            data={
                "csrf_token": owner_csrf,
                "email": "espectador@example.com",
            },
        )
        self.assertEqual(response.status_code, 409)

if __name__ == "__main__":
    unittest.main()
