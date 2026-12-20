# EVIDENCE EYE

Digital forensics investigation platform built with Python, Streamlit, and SQLite.

## Architecture

- `frontend/`: Streamlit presentation and session state.
- `backend/`: forensic validation, hashing, pHash/similarity, clustering,
  integrity, metadata, and pipeline logic.
- `database/database.py`: SQLite persistence, migrations, activity logging,
  hash-chain verification, and signed checkpoints.
- `data/evidence/`: original uploaded evidence files.
- `docs/`: integration audit and architecture/test documentation.

See [Frontend/Backend Architecture](docs/FRONTEND_BACKEND_ARCHITECTURE.md),
[Integration Audit](docs/INTEGRATION_AUDIT.md), and
[Integration Test Report](docs/INTEGRATION_TEST_REPORT.md).

## Installation

```powershell
python -m venv venv
& .\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Overview & Key Features

- **Investigation Management:** Create, select, and persist case-scoped investigations.
- **Evidence Upload & Validation:** Multi-file upload with extension, size, and PIL image-integrity validation (`backend/file_validation.py`), SHA-256 hashing, metadata extraction (`backend/metadata.py`), and safe path-traversal-protected disk storage (raw bytes are never stored in SQLite).
- **Exact Duplicate Analysis:** Byte-for-byte duplicate detection using SHA-256 (`backend/hashing.py`) with grouping, persistence, and CSV export.
- **Perceptual Image Comparison & Clustering:** pHash similarity scoring (`backend/image_analysis.py`, `backend/similarity.py`) and BFS connected-component clustering (`backend/clustering.py`).
- **Evidence Integrity Verification:** Constant-time SHA-256 comparison against baseline hashes (`MATCH`, `MISMATCH`, `MISSING`, `ERROR`), persistent history, and status tracking without ever overwriting baseline hashes (`backend/integrity.py`).
- **Unified Analysis Pipeline:** `backend/analysis.py` provides `analyze_collection` and local-schema-compatible `run_and_save_investigation`.
- **Live Dashboard & Analytics:** Real-time SQLite metrics, file type/size distributions, integrity counts, and analysis history.
- **Reports (CSV & PDF):** ReportLab PDF reports and CSV exports with evidence traceability, duplicate groups, image clusters, integrity results, activity log hashes, and audit verification.
- **Tamper-Evident Forensic Activity Log & Signed Checkpoints:** Per-investigation SHA-256 hash chain plus optional external HMAC-SHA256 signed checkpoint manifests.

## Technologies

- **Language:** Python 3.11.9
- **UI:** Streamlit (`streamlit==1.68.0`, dark theme configured in `.streamlit/config.toml`)
- **Database:** SQLite (foreign keys enabled, `BEGIN IMMEDIATE` write locking, `busy_timeout = 5000`)
- **Hashing & Forensics:** `hashlib` (SHA-256), `hmac` (HMAC-SHA256), `ImageHash`, `Pillow`
- **Charts & Data:** `pandas`, `plotly`
- **Reporting:** `ReportLab`
- **Testing:** `pytest`, `pypdf`, Streamlit `AppTest`

## Architecture & Workflows

See [docs/FRONTEND_BACKEND_ARCHITECTURE.md](docs/FRONTEND_BACKEND_ARCHITECTURE.md), [docs/INTEGRATION_AUDIT.md](docs/INTEGRATION_AUDIT.md), and [docs/INTEGRATION_TEST_REPORT.md](docs/INTEGRATION_TEST_REPORT.md).

1. **Evidence Storage Workflow:** Files are validated (size, extension, PIL structure for images), written exclusively via `"xb"` under `data/evidence/<sha256(case_id)[:24]>/<upload_id><ext>`, hashed and inspected via `backend/metadata.py`, and registered in `evidence_files`.
2. **Analysis Workflow:** Duplicate analysis (`SHA-256`), image comparison (`pHash` + clustering), and integrity verification store JSON-safe results in `analysis_runs` and log audit events in `activity_logs`.
3. **Database Configuration:** SQLite database resides at `data/evidence_eye.db` (ignored by git). `initialize_database()` creates missing tables and runs safe, idempotent migrations on startup.

## Setup (Windows PowerShell)

```powershell
python -m venv venv
& .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Tamper-Evident Forensic Activity Log

The activity log is stored in SQLite (`activity_logs`) and maintains an
independent SHA-256 hash chain for each investigation. Every event is hashed
over its:

- `activity_id`
- `case_id`
- `event_type`
- `description`
- `details_json` (canonical JSON)
- `created_at`
- `previous_hash`

`GENESIS` is used as `previous_hash` for the first event in an investigation's
chain; every subsequent event links to the preceding event's `event_hash`.
Event hashes are never included in their own hash input.

Details JSON and hash payloads use UTF-8 canonical JSON (`sort_keys=True`,
compact separators `("," , ":")`). Log writes run inside an explicit
`BEGIN IMMEDIATE` SQLite transaction with rollback on error so concurrent
writes cannot branch from the same `previous_hash`. A per-investigation
checkpoint table (`activity_chain_metadata`) detects deleted events (including
deleted final events or deleted entire chains) that might otherwise leave a
linkable remaining prefix.

### Activity Event Coverage

Key forensic operations record structured metadata (without secrets or raw
evidence bytes):

- `INVESTIGATION_CREATED`
- `EVIDENCE_UPLOADED`
- `DUPLICATE_ANALYSIS`
- `IMAGE_ANALYSIS`
- `INTEGRITY_VERIFICATION`
- `INTEGRITY_FAILURE`
- `REPORT_GENERATED`

## Hash-Chain Verification Workflow

On the **Reports** page, click **Verify Activity Log** in the **Forensic Audit
Integrity** section. Verification:

1. Reads the complete chronological chain for the selected investigation (not
   just the UI display limit).
2. Validates `case_id`, `previous_hash` linkage, canonical `details_json`, and
   recomputed SHA-256 `event_hash` for every record.
3. Validates the final record and event count against `activity_chain_metadata`.
4. Never modifies records or automatically repairs tampering.
5. Invalidates cached UI results automatically if the underlying records or
   checkpoint metadata change.

PDF reports include a **Forensic Audit Integrity Verification** section and
never report a chain as `VALID` unless verification succeeded for the current
report data. Activity CSV exports include `Activity ID`, `Event`,
`Description`, `Timestamp`, `Previous Hash`, `Event Hash`, and canonical JSON
`Details`.

### Verification Statuses

- `VALID`: the complete chain and checkpoint verify.
- `EMPTY`: the investigation has no activity events (and no checkpoint expects events).
- `HASH_MISMATCH`: record content, canonical `details_json`, `case_id`, or an event hash differs.
- `CHAIN_BROKEN`: a link, checkpoint, or deletion/sequence is inconsistent.
- `INVALID_INPUT`: the case ID or stored details JSON is invalid.
- `VERIFICATION_ERROR`: SQLite or another verification operation failed.
- `NOT_VERIFIED` (PDF only): verification was not run for the report data.

### External Signed Checkpoints (HMAC-SHA256)

To defend against complete database rewrites, the **Reports** page includes an
**External Signed Checkpoint (HMAC-SHA256)** panel inside **Forensic Audit
Integrity**:

- Provide a secret signing key (never saved to SQLite or logged) and export a
  signed JSON checkpoint anchoring `total_events`, `last_activity_id`, and
  `last_event_hash`.
- Later, upload that checkpoint JSON with the same key to verify that the
  database still contains the exact anchored history (even if new valid events
  were appended afterward, status `VALID_WITH_NEW_EVENTS`).
- If an attacker rewrites the entire hash chain and metadata table, checkpoint
  verification fails with `CHECKPOINT_MISMATCH`.
- If the manifest was altered or the wrong key is supplied, verification fails
  with `SIGNATURE_INVALID`.

The UI cache invalidates using a SHA-256 fingerprint across **all** activity
records and checkpoint metadata (not only the latest 500 rows).

## Legacy Migration

`initialize_database()` safely adds missing hash columns and creates
`activity_chain_metadata` without deleting investigations, evidence, analysis
history, or activity records.

- Legacy investigations with no populated hashes are backfilled in
  `activity_id` order separately per investigation.
- Already populated chains (including tampered chains) are never silently
  re-baselined.
- A recognized interrupted legacy migration (empty prefix followed by a valid
  populated suffix starting at `GENESIS` with valid JSON prefix rows) is
  re-baselined atomically; arbitrary mixed or tampered chains are left
  untouched.
- Migration is idempotent and rolls back cleanly on error.
- Backfilling legacy records establishes a new integrity baseline; it cannot
  retroactively prove historical authenticity prior to migration.

## Security Limitations

This is a **tamper-evident** audit system, not **tamper-proof** storage:

- A database administrator with sufficient write access could rewrite records,
  hashes, and checkpoint metadata together.
- A hash chain detects post-write modification but does not independently
  authenticate the original event source.
- Legacy hash backfill creates a baseline rather than proving prior integrity.
- Stronger guarantees require external signed checkpoints or independently
  protected log exports.
- This system does not provide legally certified chain of custody.
- Original evidence files are never modified by verification or reporting.

## Running the App and Tests (PowerShell)

Activate the virtual environment and launch Streamlit:

```powershell
& .\venv\Scripts\Activate.ps1
streamlit run app.py --server.port 8502
```

Run the test suite:

```powershell
python -m pytest .\tests -v
python -m pytest .\tests -q
```

Run only the activity log test suite:

```powershell
python -m pytest .\tests\test_activity_log.py -v
```

Verify a saved investigation chain from PowerShell (read-only):

```powershell
python -c "from database.database import get_investigations, verify_activity_log; [print(c['case_id'], verify_activity_log(c['case_id'])) for c in get_investigations()]"
```