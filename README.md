 # EVIDENCE EYE

Digital forensics platform built with Python, Streamlit, and SQLite.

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