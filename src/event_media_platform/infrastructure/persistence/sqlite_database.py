import math
import sqlite3
from pathlib import Path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS functions (
    id TEXT PRIMARY KEY,
    show_script_id TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    started_at TEXT,
    ended_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS function_tables (
    function_id TEXT NOT NULL,
    table_reference TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1
        CHECK (enabled IN (0, 1)),
    PRIMARY KEY (function_id, table_reference),
    FOREIGN KEY (function_id)
        REFERENCES functions(id)
);

CREATE TABLE IF NOT EXISTS participations (
    id TEXT PRIMARY KEY,
    function_id TEXT NOT NULL,
    browser_reference TEXT NOT NULL
        CHECK (length(trim(browser_reference)) > 0),
    table_reference TEXT NOT NULL
        CHECK (length(trim(table_reference)) > 0),
    created_at TEXT NOT NULL,
    is_current INTEGER NOT NULL
        CHECK (is_current IN (0, 1)),
    superseded_by TEXT,

    CHECK (
        (is_current = 1 AND superseded_by IS NULL)
        OR
        (is_current = 0 AND superseded_by IS NOT NULL)
    ),
    CHECK (superseded_by IS NULL OR superseded_by <> id),

    FOREIGN KEY (function_id)
        REFERENCES functions(id),

    FOREIGN KEY (function_id, table_reference)
        REFERENCES function_tables(function_id, table_reference),

    FOREIGN KEY (superseded_by)
        REFERENCES participations(id)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE UNIQUE INDEX IF NOT EXISTS
    uq_participations_current_origin
ON participations (
    browser_reference,
    function_id,
    table_reference
)
WHERE is_current = 1;

CREATE INDEX IF NOT EXISTS
    ix_participations_function
ON participations (function_id);

CREATE TABLE IF NOT EXISTS authorizations (
    id TEXT PRIMARY KEY,
    participation_id TEXT NOT NULL,
    purpose TEXT NOT NULL
        CHECK (length(trim(purpose)) > 0),
    granted INTEGER NOT NULL
        CHECK (granted IN (0, 1)),
    recorded_at TEXT NOT NULL,
    decision_sequence INTEGER NOT NULL
        CHECK (decision_sequence > 0),

    UNIQUE (
        participation_id,
        purpose,
        decision_sequence
    ),

    FOREIGN KEY (participation_id)
        REFERENCES participations(id)
);

CREATE INDEX IF NOT EXISTS
    ix_authorizations_participation
ON authorizations (participation_id);

CREATE TABLE IF NOT EXISTS media_assets (
    id TEXT PRIMARY KEY,
    provenance TEXT NOT NULL
        CHECK (length(trim(provenance)) > 0),
    created_at TEXT NOT NULL,
    technical_metadata_json TEXT,
    normalization_profile_id TEXT,
    normalization_profile_version TEXT,

    CHECK (
        (normalization_profile_id IS NULL
         AND normalization_profile_version IS NULL)
        OR
        (normalization_profile_id IS NOT NULL
         AND normalization_profile_version IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS media_asset_derivations (
    media_asset_id TEXT NOT NULL,
    source_media_asset_id TEXT NOT NULL,
    position INTEGER NOT NULL
        CHECK (position >= 0),

    PRIMARY KEY (media_asset_id, source_media_asset_id),
    UNIQUE (media_asset_id, position),
    CHECK (media_asset_id <> source_media_asset_id),

    FOREIGN KEY (media_asset_id)
        REFERENCES media_assets(id)
        ON DELETE CASCADE,

    FOREIGN KEY (source_media_asset_id)
        REFERENCES media_assets(id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS
    ix_media_asset_derivations_source
ON media_asset_derivations (source_media_asset_id);

CREATE TABLE IF NOT EXISTS participation_media_assets (
    participation_id TEXT NOT NULL,
    media_asset_id TEXT NOT NULL,

    PRIMARY KEY (participation_id, media_asset_id),

    FOREIGN KEY (participation_id)
        REFERENCES participations(id)
        ON DELETE CASCADE,

    FOREIGN KEY (media_asset_id)
        REFERENCES media_assets(id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS
    ix_participation_media_assets_media_asset
ON participation_media_assets (media_asset_id);
"""


class SQLiteDatabase:
    """Creates SQLite connections with consistent integrity settings."""

    _MAX_BUSY_TIMEOUT_MS = 2_147_483_647

    def __init__(
        self,
        database_path: str | Path,
        timeout_seconds: float = 5.0,
    ) -> None:
        if isinstance(timeout_seconds, bool) or not isinstance(
            timeout_seconds, (int, float)
        ):
            raise ValueError("timeout_seconds must be a finite positive number")

        try:
            timeout_value = float(timeout_seconds)
        except (OverflowError, ValueError):
            raise ValueError(
                "timeout_seconds must be a finite positive number"
            ) from None

        if not math.isfinite(timeout_value) or timeout_value <= 0:
            raise ValueError("timeout_seconds must be a finite positive number")

        if timeout_value > self._MAX_BUSY_TIMEOUT_MS / 1000:
            raise ValueError("timeout_seconds exceeds SQLite's supported timeout")

        timeout_ms = max(1, math.ceil(timeout_value * 1000))

        self.database_path = str(database_path)
        self.timeout_seconds = timeout_value
        self._busy_timeout_ms = timeout_ms

    def connect(self) -> sqlite3.Connection:
        """Open a connection with foreign keys and busy timeout enabled."""

        connection = sqlite3.connect(
            self.database_path,
            timeout=self.timeout_seconds,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            f"PRAGMA busy_timeout = {self._busy_timeout_ms}"
        )

        return connection

    def initialize(self) -> None:
        """Create the database schema; safe to execute repeatedly."""

        connection = self.connect()

        try:
            connection.executescript(_SCHEMA)
        finally:
            connection.close()
