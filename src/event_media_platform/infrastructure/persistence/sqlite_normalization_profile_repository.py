import json
from contextlib import closing

from event_media_platform.application.ports import (
    NormalizationProfileRepository,
)
from event_media_platform.domain.entities import NormalizationProfile
from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.serialization import (
    normalization_profile_from_dict,
    normalization_profile_to_dict,
)


class SQLiteNormalizationProfileRepository(NormalizationProfileRepository):
    """Persist immutable normalization profile versions in SQLite."""

    def __init__(self, database: SQLiteDatabase) -> None:
        if not isinstance(database, SQLiteDatabase):
            raise TypeError("database debe ser SQLiteDatabase")
        self._database = database

    def create_if_absent(
        self,
        profile: NormalizationProfile,
    ) -> NormalizationProfile:
        """Persist a profile or return the identical existing version."""
        if not isinstance(profile, NormalizationProfile):
            raise TypeError("profile debe ser NormalizationProfile")

        profile_json = json.dumps(
            normalization_profile_to_dict(profile),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

        with closing(self._database.connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """
                    INSERT INTO normalization_profiles (
                        profile_id,
                        version,
                        profile_json
                    )
                    VALUES (?, ?, ?)
                    ON CONFLICT(profile_id, version) DO NOTHING
                    """,
                    (profile.profile_id, profile.version, profile_json),
                )

                row = connection.execute(
                    """
                    SELECT profile_json
                    FROM normalization_profiles
                    WHERE profile_id = ? AND version = ?
                    """,
                    (profile.profile_id, profile.version),
                ).fetchone()

                if row is None:
                    raise RuntimeError(
                        "No se pudo recuperar el perfil de normalizacion"
                    )

                persisted = normalization_profile_from_dict(
                    json.loads(row["profile_json"])
                )

                if persisted != profile:
                    raise ValueError(
                        "Ya existe una configuracion diferente "
                        "para esta identidad de perfil"
                    )

                connection.commit()
                return persisted
            except Exception:
                connection.rollback()
                raise

    def get(
        self,
        profile_id: str,
        version: str,
    ) -> NormalizationProfile | None:
        """Retrieve an exact profile version."""
        if not isinstance(profile_id, str):
            raise TypeError("profile_id debe ser str")
        if not isinstance(version, str):
            raise TypeError("version debe ser str")
        if not profile_id.strip():
            raise ValueError("profile_id no puede estar vacio")
        if not version.strip():
            raise ValueError("version no puede estar vacia")

        with closing(self._database.connect()) as connection:
            row = connection.execute(
                """
                SELECT profile_json
                FROM normalization_profiles
                WHERE profile_id = ? AND version = ?
                """,
                (profile_id, version),
            ).fetchone()

        if row is None:
            return None

        return normalization_profile_from_dict(
            json.loads(row["profile_json"])
        )
