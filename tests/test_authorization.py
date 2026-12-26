
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from event_media_platform.domain.entities import Authorization


class TestAuthorization(unittest.TestCase):
    def setUp(self):
        self.authorization_id = uuid4()
        self.participation_id = uuid4()
        self.recorded_at = datetime.now(timezone.utc)

    def test_creates_valid_authorization(self):
        authorization = Authorization(
            id=self.authorization_id,
            participation_id=self.participation_id,
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
            recorded_at=self.recorded_at,
        )

        self.assertEqual(authorization.id, self.authorization_id)
        self.assertEqual(authorization.participation_id, self.participation_id)
        self.assertEqual(authorization.purpose, "INDIVIDUAL_DELIVERY")
        self.assertTrue(authorization.granted)
        self.assertEqual(authorization.recorded_at, self.recorded_at)

    def test_allows_denied_authorization(self):
        authorization = Authorization(
            id=self.authorization_id,
            participation_id=self.participation_id,
            purpose="INDIVIDUAL_DELIVERY",
            granted=False,
            recorded_at=self.recorded_at,
        )

        self.assertFalse(authorization.granted)

    def test_rejects_invalid_id(self):
        with self.assertRaises(TypeError):
            Authorization(
                id="invalid",
                participation_id=self.participation_id,
                purpose="INDIVIDUAL_DELIVERY",
                granted=True,
                recorded_at=self.recorded_at,
            )

    def test_rejects_invalid_participation_id(self):
        with self.assertRaises(TypeError):
            Authorization(
                id=self.authorization_id,
                participation_id="invalid",
                purpose="INDIVIDUAL_DELIVERY",
                granted=True,
                recorded_at=self.recorded_at,
            )

    def test_rejects_empty_purpose(self):
        with self.assertRaises(ValueError):
            Authorization(
                id=self.authorization_id,
                participation_id=self.participation_id,
                purpose="   ",
                granted=True,
                recorded_at=self.recorded_at,
            )

    def test_rejects_non_boolean_granted(self):
        with self.assertRaises(TypeError):
            Authorization(
                id=self.authorization_id,
                participation_id=self.participation_id,
                purpose="INDIVIDUAL_DELIVERY",
                granted=1,
                recorded_at=self.recorded_at,
            )

    def test_rejects_naive_datetime(self):
        with self.assertRaises(ValueError):
            Authorization(
                id=self.authorization_id,
                participation_id=self.participation_id,
                purpose="INDIVIDUAL_DELIVERY",
                granted=True,
                recorded_at=datetime.now(),
            )

    def test_is_immutable(self):
        authorization = Authorization(
            id=self.authorization_id,
            participation_id=self.participation_id,
            purpose="INDIVIDUAL_DELIVERY",
            granted=True,
            recorded_at=self.recorded_at,
        )

        with self.assertRaises(AttributeError):
            authorization.granted = False


if __name__ == "__main__":
    unittest.main()
