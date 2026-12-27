import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from event_media_platform.domain.entities import Participation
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


class SQLiteAuthorizationRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "test.sqlite3"
        )
        self.database = SQLiteDatabase(self.database_path)
        self.database.initialize()

        self.function_id = uuid4()
        self.table_reference = "Mesa 1"

        function_repository = SQLiteFunctionRepository(self.database)
        function_repository.provision(
            function_id=self.function_id,
            show_script_id=str(uuid4()),
            scheduled_at=datetime(
                2030, 1, 1, 20, 0, tzinfo=timezone.utc
            ),
            table_references=(self.table_reference,),
        )

        self.participations = SQLiteParticipationRepository(self.database)
        self.authorizations = SQLiteAuthorizationRepository(self.database)

        self.participation = Participation(
            id=uuid4(),
            function_id=self.function_id,
            browser_reference="browser-1",
            table_reference=self.table_reference,
            created_at=datetime.now(timezone.utc),
        )
        self.assertTrue(
            self.participations.create_if_absent(self.participation)
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def record(
        self,
        purpose="INDIVIDUAL_DELIVERY",
        granted=True,
        recorded_at=None,
        participation_id=None,
    ):
        return self.authorizations.record(
            participation_id=(
                participation_id or self.participation.id
            ),
            purpose=purpose,
            granted=granted,
            recorded_at=recorded_at or datetime.now(timezone.utc),
        )

    def test_record_persists_and_reads_authorization(self):
        recorded_at = datetime(
            2030, 1, 2, 12, 30, tzinfo=timezone.utc
        )

        authorization = self.record(recorded_at=recorded_at)

        self.assertEqual(
            self.authorizations.get_by_participation(
                self.participation.id
            ),
            [authorization],
        )

        self.assertIsInstance(authorization.id, type(uuid4()))
        self.assertEqual(authorization.participation_id, self.participation.id)
        self.assertEqual(authorization.purpose, "INDIVIDUAL_DELIVERY")
        self.assertTrue(authorization.granted)
        self.assertEqual(authorization.recorded_at, recorded_at)
        self.assertEqual(authorization.decision_sequence, 1)

    def test_sequence_increases_for_same_participation_and_purpose(self):
        first = self.record(granted=True)
        second = self.record(granted=False)
        third = self.record(granted=True)

        self.assertEqual(
            [
                first.decision_sequence,
                second.decision_sequence,
                third.decision_sequence,
            ],
            [1, 2, 3],
        )

    def test_sequences_are_independent_between_purposes(self):
        individual = self.record(
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
        )
        publication = self.record(
            purpose="PUBLICATION",
            granted=False,
        )
        individual_again = self.record(
            purpose="INDIVIDUAL_DELIVERY",
            granted=False,
        )
        publication_again = self.record(
            purpose="PUBLICATION",
            granted=True,
        )

        self.assertEqual(individual.decision_sequence, 1)
        self.assertEqual(publication.decision_sequence, 1)
        self.assertEqual(individual_again.decision_sequence, 2)
        self.assertEqual(publication_again.decision_sequence, 2)

    def test_get_by_participation_returns_empty_list_without_decisions(self):
        self.assertEqual(
            self.authorizations.get_by_participation(
                self.participation.id
            ),
            [],
        )

    def test_get_by_participation_returns_deterministic_order(self):
        publication_first = self.record(
            purpose="PUBLICATION",
            granted=True,
        )
        individual_first = self.record(
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
        )
        publication_second = self.record(
            purpose="PUBLICATION",
            granted=False,
        )

        result = self.authorizations.get_by_participation(
            self.participation.id
        )

        self.assertEqual(
            result,
            [
                individual_first,
                publication_first,
                publication_second,
            ],
        )

    def test_rejects_authorization_for_unknown_participation(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.record(participation_id=uuid4())

        self.assertEqual(
            self.authorizations.get_by_participation(
                self.participation.id
            ),
            [],
        )

    def test_rejects_authorization_for_superseded_participation(self):
        replacement = Participation(
            id=uuid4(),
            function_id=self.function_id,
            browser_reference=self.participation.browser_reference,
            table_reference=self.table_reference,
            created_at=datetime.now(timezone.utc),
        )

        self.assertTrue(
            self.participations.replace_current(
                self.participation.id,
                replacement,
            )
        )

        with self.assertRaisesRegex(
            PermissionError,
            "Participation is not current",
        ):
            self.record(
                participation_id=self.participation.id,
            )

        self.assertEqual(
            self.authorizations.get_by_participation(
                self.participation.id
            ),
            [],
        )
    def test_foreign_key_prevents_deleting_participation_with_history(self):
        self.record()

        with closing(self.database.connect()) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "DELETE FROM participations WHERE id = ?",
                    (str(self.participation.id),),
                )

        self.assertEqual(
            len(
                self.authorizations.get_by_participation(
                    self.participation.id
                )
            ),
            1,
        )

    def test_failed_insert_does_not_consume_decision_sequence(self):
        with closing(self.database.connect()) as connection:
            connection.execute(
                """
                CREATE TRIGGER reject_authorization_insert
                BEFORE INSERT ON authorizations
                BEGIN
                    SELECT RAISE(ABORT, 'simulated insertion failure');
                END;
                """
            )

        with self.assertRaises(sqlite3.IntegrityError):
            self.record()

        with closing(self.database.connect()) as connection:
            connection.execute(
                "DROP TRIGGER reject_authorization_insert"
            )

        authorization = self.record()

        self.assertEqual(authorization.decision_sequence, 1)

    def test_rejects_invalid_record_arguments(self):
        valid_time = datetime.now(timezone.utc)

        invalid_arguments = [
            (
                "participation_id",
                {"participation_id": str(self.participation.id)},
                TypeError,
            ),
            ("purpose type", {"purpose": 123}, TypeError),
            ("empty purpose", {"purpose": "   "}, ValueError),
            ("granted type", {"granted": 1}, TypeError),
            ("recorded_at type", {"recorded_at": "2030-01-01"}, TypeError),
            (
                "naive recorded_at",
                {"recorded_at": datetime(2030, 1, 1)},
                ValueError,
            ),
        ]

        for description, overrides, exception_type in invalid_arguments:
            with self.subTest(description=description):
                arguments = {
                    "participation_id": self.participation.id,
                    "purpose": "INDIVIDUAL_DELIVERY",
                    "granted": True,
                    "recorded_at": valid_time,
                }
                arguments.update(overrides)

                with self.assertRaises(exception_type):
                    self.authorizations.record(**arguments)

        self.assertEqual(
            self.authorizations.get_by_participation(
                self.participation.id
            ),
            [],
        )

    def test_get_by_participation_rejects_non_uuid(self):
        with self.assertRaises(TypeError):
            self.authorizations.get_by_participation(
                str(self.participation.id)
            )


if __name__ == "__main__":
    unittest.main()
