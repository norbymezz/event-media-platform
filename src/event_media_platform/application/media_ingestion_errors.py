"""Domain conflicts raised during spectator media ingestion."""


class MediaIngestionConflict(RuntimeError):
    """Expected conflict that prevents an ingestion from being committed."""
