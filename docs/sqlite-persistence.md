
# SQLite Persistence

## 1. Scope

This document describes the SQLite persistence layer for media assets and their normalization lifecycle.

It covers:

- Media assets and derivation relationships.
- Associations between participations and media assets.
- Versioned normalization profiles.
- Normalization jobs and their execution attempts.
- Transactions, concurrency control, schema initialization, and persistence boundaries.

It documents the persistence implementation. It does not define the complete application domain model or the operational workflow for media ingestion and delivery.

## 2. Database connection and initialization

`SQLiteDatabase` provides the database connection and schema initialization.

### Connections

Each connection:

- Uses the configured SQLite database path.
- Applies the configured connection timeout.
- Uses `sqlite3.Row` as its row factory.
- Enables foreign-key enforcement with `PRAGMA foreign_keys = ON`.
- Configures `PRAGMA busy_timeout` using the database timeout.

Connections use `isolation_level=None`; repository operations explicitly delimit transactions where atomicity is required.

### Schema initialization

`SQLiteDatabase.initialize()` creates the schema using `CREATE TABLE IF NOT EXISTS`.

Initialization also performs the `media_assets.storage_key` compatibility migration:

1. Inspects the existing `media_assets` columns.
2. Adds `storage_key` if it does not exist.
3. Creates the unique partial index for non-null storage keys.

Initialization is repeatable. Existing tables are not recreated merely because initialization runs again.

The schema includes the tables described in this document, as well as other application tables outside its scope.

## 3. Media assets

### `media_assets`

Stores the identity and metadata of each media asset.

| Column | Purpose |
|---|---|
| `id` | UUID primary key, stored as text. |
| `provenance` | Required, non-empty origin identifier. |
| `created_at` | Creation timestamp in ISO 8601 text form. |
| `storage_key` | Nullable physical-storage identifier. |
| `technical_metadata_json` | Nullable serialized technical metadata. |
| `normalization_profile_id` | Nullable normalization profile identifier. |
| `normalization_profile_version` | Nullable profile version. |

The profile identifier and version must either both be null or both be present.

`storage_key` is protected by a unique partial index: non-null values must be unique, while multiple assets may have no storage key.

The regular media asset repository does not assign a storage key during ordinary asset creation. Normalization completion persists the derived asset and its storage key through the normalization job repository.

### `media_asset_derivations`

Represents the source assets from which a derived asset was produced.

| Column | Purpose |
|---|---|
| `media_asset_id` | Derived asset identifier. |
| `source_media_asset_id` | Source asset identifier. |
| `position` | Non-negative source ordering position. |

Constraints:

- Composite primary key: `(media_asset_id, source_media_asset_id)`.
- Unique position within each derived asset.
- A derived asset cannot reference itself as a source.
- The derived asset foreign key uses `ON DELETE CASCADE`.
- The source asset foreign key uses `ON DELETE RESTRICT`.

An index supports lookup by source asset.

### `SQLiteMediaAssetRepository`

Responsibilities:

- `add`: validates and persists an asset and its derivation relationships in one transaction.
- `get`: retrieves an asset, its technical metadata, and its ordered source relationships.
- `get_storage_key`: retrieves the storage key, or `None` when absent.
- `delete`: deletes the database record when foreign-key constraints permit it.

Asset insertion uses `BEGIN IMMEDIATE`. If inserting any derivation relationship fails, the asset insertion is rolled back.

Deleting an asset does not delete its physical file. Foreign-key behavior protects source assets still referenced by derivations and cascades the derivation records where the deleted asset is the derived asset.

## 4. Participation and media asset associations

### `participation_media_assets`

Represents the many-to-many relationship between participations and media assets.

| Column | Purpose |
|---|---|
| `participation_id` | Participation identifier. |
| `media_asset_id` | Media asset identifier. |

The composite primary key is `(participation_id, media_asset_id)`.

Both foreign keys use `ON DELETE CASCADE`:

- Deleting a participation removes its association records, not the media assets.
- Deleting a media asset removes its association records, not the participation.

An index supports lookup by `media_asset_id`.

### `SQLiteParticipationMediaRepository`

Responsibilities:

- `associate`: creates an association using `INSERT OR IGNORE`.
- `dissociate`: removes an association if it exists.
- `list_media_asset_ids`: returns associated asset UUIDs in stable UUID-string order.

Association is idempotent. Foreign-key constraints require both referenced records to exist.

The repository does not evaluate participation validity or authorization. The association can represent a historical relationship and is not itself evidence of current authorization.

## 5. Normalization profiles

### `normalization_profiles`

Stores versioned normalization profile definitions.

| Column | Purpose |
|---|---|
| `profile_id` | Non-empty profile identifier. |
| `version` | Non-empty version identifier. |
| `profile_json` | Required serialized profile configuration. |

The composite primary key is `(profile_id, version)`.

Profile configurations are immutable for a given identity. A configuration change requires a new version.

The serialized configuration preserves exact rational frame-rate values using numerator and denominator representation. It also stores the relevant audio codec, audio sample rate, orientation, and scaling policies.

### `SQLiteNormalizationProfileRepository`

Responsibilities:

- `create_if_absent`: inserts a profile if its identity does not exist.
- `get`: retrieves a profile by its exact identifier and version.

Creation uses `BEGIN IMMEDIATE`.

If the identity already exists:

- An identical configuration returns the persisted profile.
- A different configuration raises `ValueError`.

The repository does not create profiles, execute FFmpeg, run workers, or determine whether a derived asset may be delivered or published.

Normalization jobs store the profile identifier and version but do not have a database foreign key to `normalization_profiles`. The application layer verifies that the referenced profile exists.

## 6. Normalization jobs

### `media_normalization_jobs`

Stores the lifecycle and execution coordination state of each normalization job.

| Field | Purpose |
|---|---|
| `id` | Job primary key. |
| `original_media_asset_id` | Original asset reference. |
| `profile_id`, `profile_version` | Normalization profile identity. |
| `derived_media_asset_id` | Reserved derived asset identity. |
| `status` | Job lifecycle state. |
| `attempt_count` | Number of execution attempts. |
| `created_at`, `updated_at` | Job timestamps. |
| `started_at`, `finished_at` | Execution timestamps. |
| `lease_token`, `lease_expires_at` | Current execution ownership. |
| `failure_reason` | Failure information. |
| `validation_report_json` | Serialized validation report. |

The original asset foreign key uses `ON DELETE RESTRICT`.

The derived asset identifier is unique and must differ from the original asset identifier.

The database enforces the supported job states:

- `PENDING`
- `PROCESSING`
- `FAILED`
- `COMPLETED`

It also enforces consistency constraints between the state and its associated execution fields.

A job identity is unique for the combination of original asset, profile identifier, and profile version.

### `SQLiteMediaNormalizationJobRepository`

#### Creation

`create_if_absent` creates a job only if its original asset and profile identity do not already have a job.

When that identity already exists, the repository returns the persisted job rather than creating a duplicate.

#### Claiming

`claim` atomically claims an eligible job using `BEGIN IMMEDIATE`.

A job is eligible when:

- Its status is `PENDING`.
- Its status is `FAILED`.
- Its status is `PROCESSING` and its lease has expired at or before the supplied claim time.

A valid claim:

1. Assigns `PROCESSING`.
2. Increments `attempt_count`.
3. Records the start time.
4. Assigns a new lease token and expiration.
5. Clears previous failure and validation data.
6. Creates a corresponding persistent attempt record.

If a previous attempt is still marked `PROCESSING` when its lease has expired, the claim operation marks that attempt `LEASE_EXPIRED`. Its finish timestamp is set to the stored lease expiration time.

A job with a still-valid lease cannot be claimed again.

Lease expiration is detected when another claim is attempted. There is no autonomous scheduler that closes expired attempts without a subsequent repository operation.

#### Completion

`complete` requires:

- An existing job in `PROCESSING`.
- The current lease token.
- A lease that is still valid at the supplied completion time.
- A completion time not earlier than the attempt start.
- A derived asset with the expected identity and profile version.
- A derivation relationship that includes the original asset.
- A validation report matching the job profile.

The repository validates the storage key, file size, and SHA-256 metadata.

In one transaction, completion:

1. Marks the job `COMPLETED`.
2. Releases its lease.
3. Persists the validation report.
4. Inserts the derived media asset and its storage key.
5. Inserts the derivation relationships.
6. Updates the current attempt to `COMPLETED`, including storage metadata and its validation report.

If the current job state, token, or lease is invalid, completion returns `False`. Persistence or integrity failures roll back the transaction.

A technically completed execution can have a `NON_COMPLIANT` validation report. `COMPLETED` therefore means that execution and persistence finished; it does not mean that the result is conformant or available for delivery.

#### Failure

`fail` requires the current job state, lease token, and a valid lease at the supplied failure time.

In one transaction, it:

- Marks the job `FAILED`.
- Records the failure reason and finish time.
- Releases the lease.
- Clears the previous validation report.
- Marks the corresponding attempt `FAILED` and records its failure reason.

Invalid state, token, or lease conditions return `False`.

## 7. Normalization attempts

### `media_normalization_attempts`

Stores the persistent history of individual normalization executions.

| Field | Purpose |
|---|---|
| `id` | Attempt primary key. |
| `job_id` | Parent job reference. |
| `attempt_number` | Positive sequence number within the job. |
| `lease_token` | Unique execution ownership token. |
| `started_at` | Attempt start timestamp. |
| `lease_expires_at` | Lease expiration timestamp. |
| `finished_at` | Nullable attempt finish timestamp. |
| `status` | Attempt lifecycle state. |
| `failure_reason` | Nullable failure information. |
| `storage_key` | Nullable output storage identifier. |
| `size_bytes` | Nullable non-negative output size. |
| `sha256` | Nullable output SHA-256 digest. |
| `validation_report_json` | Nullable serialized validation report. |

Constraints include:

- A foreign key to the parent job using `ON DELETE RESTRICT`.
- Unique `(job_id, attempt_number)`.
- Unique `lease_token`.
- A positive attempt number.
- State and output metadata consistency checks.

Supported attempt states:

- `PROCESSING`
- `COMPLETED`
- `FAILED`
- `LEASE_EXPIRED`

`attempt_count` in the job is the aggregate counter. The attempts table preserves the detailed execution history.

### `SQLiteMediaNormalizationAttemptRepository`

This repository is read-only:

- `get`: retrieves an attempt by UUID, or returns `None`.
- `get_by_job`: returns all attempts for a job ordered by `attempt_number`, as a tuple.

An unknown job returns an empty tuple.

Attempt creation and state transitions are deliberately performed by `SQLiteMediaNormalizationJobRepository`, so job and attempt changes remain atomic.

## 8. Transactions and concurrency

Repository operations use SQLite transactions where multiple related records or state changes must remain consistent.

`BEGIN IMMEDIATE` is used for operations such as:

- Asset creation with derivation relationships.
- Profile creation.
- Job creation and claiming.
- Job completion and failure.

The job claim and transition operations combine transactional updates with lease tokens. The token acts as an ownership fence: an execution holding an obsolete token cannot complete or fail the current job.

A lease prevents another claim while it remains valid. Once expired, a subsequent claim can take ownership and close the previous attempt as `LEASE_EXPIRED`.

These mechanisms coordinate persistent state. They do not themselves execute background work or guarantee that an external process is still running.

## 9. Physical storage boundary

SQLite stores asset identities, relationships, storage keys, and relevant output metadata. It does not store or manage the media file contents.

The normalization job repository persists the derived asset record and its storage metadata. It does not execute the physical file write or delete.

The physical filesystem or object-storage operation and the SQLite transaction are not a distributed atomic transaction.

Consequently, failures between physical storage operations and database commits may require additional reconciliation or cleanup. Automatic orphan-file cleanup is not implemented by these repositories.

## 10. Persistence boundaries and limitations

The SQLite persistence layer does not:

- Execute FFmpeg or FFprobe.
- Run an autonomous normalization worker.
- Schedule or automatically dispatch pending jobs.
- Renew leases during long-running executions.
- Automatically reconcile or delete orphaned physical files.
- Decide whether non-compliant or indeterminate outputs may be delivered, composed, or published.
- Treat technical completion as authorization or publication approval.

These responsibilities belong to application services and operational components outside the persistence repositories.

## 11. Automated verification

The persistence implementation is covered by automated tests for:

- Media asset insertion, retrieval, metadata, derivation ordering, deletion constraints, and rollback.
- Participation-to-asset associations, idempotency, retrieval, and foreign-key behavior.
- Profile creation, identity uniqueness, immutable versions, and retrieval.
- Job creation and identity uniqueness.
- Job claiming, lease ownership, expired-lease recovery, and retries.
- Job completion and failure, including attempt history and transactional rollback.
- Attempt retrieval and ordering.

The tests verify persistence behavior. They do not establish that a production worker, physical-storage reconciliation process, or end-to-end normalization workflow is operational.
