
import hmac
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import hashlib

# Project storage locations
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "evidence_eye.db"


def get_connection():
    """Create a SQLite connection with foreign keys enabled."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH, timeout=10.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")

    return connection


def current_timestamp():
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc).isoformat()


def _canonical_json(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _canonical_details_json(details_json):
    """Validate and canonicalize a stored details JSON value."""
    if isinstance(details_json, str):
        details = json.loads(details_json)
    else:
        details = details_json
    return _canonical_json(details)


def _calculate_activity_hash(record):
    """Calculate the canonical SHA-256 hash for an activity event."""
    details_json = _canonical_details_json(record["details_json"])
    payload = {
        "activity_id": record["activity_id"],
        "case_id": record["case_id"],
        "event_type": record["event_type"],
        "description": record["description"],
        "details_json": details_json,
        "created_at": record["created_at"],
        "previous_hash": record["previous_hash"],
    }
    return hashlib.sha256(
        _canonical_json(payload).encode("utf-8")
    ).hexdigest()


def _migrate_activity_hashes(connection):
    """Create baselines for legacy activity chains without overwriting hashes."""
    rows = connection.execute("""
        SELECT activity_id, case_id, event_type, description, details_json,
               created_at, previous_hash, event_hash
        FROM activity_logs
        ORDER BY activity_id ASC
    """).fetchall()

    by_case = {}
    for row in rows:
        by_case.setdefault(row["case_id"], []).append(dict(row))

    for case_id, case_rows in by_case.items():
        hashes = [row["event_hash"] for row in case_rows]
        populated = [hash_value for hash_value in hashes if hash_value]
        # Mixed/partially populated chains are deliberately left untouched.
        if populated and len(populated) != len(case_rows):
            # An interrupted legacy migration can leave an empty prefix and a
            # separately valid populated suffix (for example, because hashing
            # started after the legacy records). Rebaseline only that recognized
            # safe shape; never overwrite arbitrary mixed or tampered chains.
            first_populated = next(
                (index for index, hash_value in enumerate(hashes) if hash_value),
                None,
            )
            if (first_populated is not None and first_populated > 0 and
                    all(not hash_value for hash_value in hashes[:first_populated]) and
                    all(hash_value for hash_value in hashes[first_populated:]) and
                    case_rows[first_populated]["previous_hash"] == "GENESIS"):
                suffix_valid = True
                previous_hash = "GENESIS"
                for row in case_rows[first_populated:]:
                    if row["previous_hash"] != previous_hash:
                        suffix_valid = False
                        break
                    try:
                        if _calculate_activity_hash(row) != row["event_hash"]:
                            suffix_valid = False
                            break
                    except (json.JSONDecodeError, TypeError, ValueError):
                        suffix_valid = False
                        break
                    previous_hash = row["event_hash"]
                if suffix_valid:
                    # Verify every prefix row has valid JSON before mutating anything.
                    canonical_prefixes = {}
                    prefixes_valid = True
                    for row in case_rows[:first_populated]:
                        try:
                            canonical_prefixes[row["activity_id"]] = (
                                _canonical_details_json(row["details_json"])
                            )
                        except (json.JSONDecodeError, TypeError, ValueError):
                            prefixes_valid = False
                            break
                    if not prefixes_valid:
                        continue

                    previous_hash = "GENESIS"
                    for row in case_rows:
                        canonical_details = canonical_prefixes.get(
                            row["activity_id"],
                            _canonical_details_json(row["details_json"]),
                        )
                        record = dict(row)
                        record["details_json"] = canonical_details
                        record["previous_hash"] = previous_hash
                        event_hash = _calculate_activity_hash(record)
                        connection.execute("""
                            UPDATE activity_logs
                            SET details_json = ?, previous_hash = ?, event_hash = ?
                            WHERE activity_id = ?
                        """, (canonical_details, previous_hash, event_hash, row["activity_id"]))
                        previous_hash = event_hash
                    connection.execute("""
                        INSERT INTO activity_chain_metadata
                            (case_id, total_events, last_activity_id, last_event_hash)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(case_id) DO UPDATE SET
                            total_events = excluded.total_events,
                            last_activity_id = excluded.last_activity_id,
                            last_event_hash = excluded.last_event_hash
                    """, (case_id, len(case_rows), case_rows[-1]["activity_id"], previous_hash))
            continue
        if populated:
            continue

        previous_hash = "GENESIS"
        for row in case_rows:
            try:
                canonical_details = _canonical_details_json(row["details_json"])
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
            record = dict(row)
            record["details_json"] = canonical_details
            record["previous_hash"] = previous_hash
            event_hash = _calculate_activity_hash(record)
            connection.execute("""
                UPDATE activity_logs
                SET details_json = ?, previous_hash = ?, event_hash = ?
                WHERE activity_id = ?
            """, (canonical_details, previous_hash, event_hash, row["activity_id"]))
            previous_hash = event_hash

    # Metadata is used to detect deletion even when the remaining links still verify.
    for case_id in by_case:
        case_rows = connection.execute("""
            SELECT activity_id, event_hash
            FROM activity_logs
            WHERE case_id = ?
            ORDER BY activity_id ASC
        """, (case_id,)).fetchall()
        if not case_rows:
            continue
        last = case_rows[-1]
        existing = connection.execute(
            "SELECT total_events, last_activity_id, last_event_hash FROM activity_chain_metadata WHERE case_id = ?",
            (case_id,),
        ).fetchone()
        if existing is None:
            connection.execute("""
                INSERT INTO activity_chain_metadata
                    (case_id, total_events, last_activity_id, last_event_hash)
                VALUES (?, ?, ?, ?)
            """, (case_id, len(case_rows), last["activity_id"], last["event_hash"]))
        elif (existing["total_events"] == len(case_rows) and
              (existing["last_activity_id"] != last["activity_id"] or
               existing["last_event_hash"] != last["event_hash"])):
            # Refresh a stale checkpoint only when the complete chain is valid.
            # This repairs migration baselines; tampered/deleted chains do not
            # satisfy the following independent check.
            previous_hash = "GENESIS"
            chain_valid = True
            for chain_row in case_rows:
                full_row = dict(connection.execute("""
                    SELECT activity_id, case_id, event_type, description,
                           details_json, created_at, previous_hash, event_hash
                    FROM activity_logs WHERE activity_id = ?
                """, (chain_row["activity_id"],)).fetchone())
                if full_row["previous_hash"] != previous_hash:
                    chain_valid = False
                    break
                try:
                    if _calculate_activity_hash(full_row) != full_row["event_hash"]:
                        chain_valid = False
                        break
                except (json.JSONDecodeError, TypeError, ValueError):
                    chain_valid = False
                    break
                previous_hash = full_row["event_hash"]
            if chain_valid:
                connection.execute("""
                    UPDATE activity_chain_metadata
                    SET last_activity_id = ?, last_event_hash = ?
                    WHERE case_id = ?
                """, (last["activity_id"], last["event_hash"], case_id))

def initialize_database():
    """Create all required database tables."""

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS investigations (
                case_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                investigator TEXT,
                reference TEXT,
                description TEXT,
                category TEXT,
                status TEXT DEFAULT 'Active',
                created_at TEXT,
                extra_json TEXT DEFAULT '{}'
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS evidence_files (
                upload_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                extension TEXT,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT,
                storage_path TEXT,
                uploaded_at TEXT,
                analysis_status TEXT DEFAULT 'Pending',
integrity_status TEXT NOT NULL DEFAULT 'Not Checked',

                FOREIGN KEY (case_id)
                    REFERENCES investigations(case_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_evidence_case
            ON evidence_files(case_id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS analysis_runs (
                analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL,
                analysis_type TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL,

                FOREIGN KEY (case_id)
                    REFERENCES investigations(case_id)
                    ON DELETE CASCADE
            )
        """)

        # Persistent forensic activity log.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS activity_logs (
                activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                description TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                previous_hash TEXT NOT NULL DEFAULT 'GENESIS',
                event_hash TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (case_id)
                    REFERENCES investigations(case_id)
                    ON DELETE CASCADE
            )
        """)

        # Migrate existing databases without deleting evidence records.
        evidence_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(evidence_files)"
            ).fetchall()
        }

        if "integrity_status" not in evidence_columns:
            connection.execute("""
                ALTER TABLE evidence_files
                ADD COLUMN integrity_status TEXT
                NOT NULL DEFAULT 'Not Checked'
            """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_analysis_case
            ON analysis_runs(case_id, analysis_type)
        """)

        # Migrate existing activity logs without deleting records.
        activity_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(activity_logs)"
            ).fetchall()
        }

        if "previous_hash" not in activity_columns:
            connection.execute("""
                ALTER TABLE activity_logs
                ADD COLUMN previous_hash TEXT NOT NULL DEFAULT 'GENESIS'
            """)

        if "event_hash" not in activity_columns:
            connection.execute("""
                ALTER TABLE activity_logs
                ADD COLUMN event_hash TEXT NOT NULL DEFAULT ''
            """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS activity_chain_metadata (
                case_id TEXT PRIMARY KEY,
                total_events INTEGER NOT NULL,
                last_activity_id INTEGER,
                last_event_hash TEXT,
                FOREIGN KEY (case_id)
                    REFERENCES investigations(case_id)
                    ON DELETE CASCADE
            )
        """)

        try:
            _migrate_activity_hashes(connection)
            connection.commit()
        except Exception:
            connection.rollback()
            raise

def save_investigation(case):
    """Insert or update an investigation."""

    if not case.get("case_id"):
        raise ValueError("Investigation case_id is required.")

    if not case.get("title"):
        raise ValueError("Investigation title is required.")

    known_fields = {
        "case_id",
        "title",
        "investigator",
        "reference",
        "description",
        "category",
        "status",
        "created_at",
    }

    extra_fields = {
        key: value
        for key, value in case.items()
        if key not in known_fields
    }

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO investigations (
                case_id,
                title,
                investigator,
                reference,
                description,
                category,
                status,
                created_at,
                extra_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(case_id) DO UPDATE SET
                title = excluded.title,
                investigator = excluded.investigator,
                reference = excluded.reference,
                description = excluded.description,
                category = excluded.category,
                status = excluded.status,
                extra_json = excluded.extra_json
        """, (
            case["case_id"],
            case["title"],
            case.get("investigator"),
            case.get("reference"),
            case.get("description"),
            case.get("category"),
            case.get("status", "Active"),
            case.get("created_at", current_timestamp()),
            json.dumps(extra_fields),
        ))

        connection.commit()


def get_investigations():
    """Return all saved investigations."""

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT * FROM investigations
            ORDER BY created_at DESC
        """).fetchall()

    investigations = []

    for row in rows:
        record = dict(row)
        extra_fields = json.loads(record.pop("extra_json") or "{}")
        record.update(extra_fields)
        investigations.append(record)

    return investigations


def save_evidence_record(record):
    """
    Save evidence metadata.

    File bytes are deliberately not stored in SQLite.
    storage_path should refer to a separately managed evidence file.
    """

    required_fields = ("upload_id", "case_id", "filename", "size")

    for field in required_fields:
        if field not in record:
            raise ValueError(f"Missing evidence field: {field}")

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO evidence_files (
                upload_id,
                case_id,
                filename,
                extension,
                size_bytes,
                sha256,
                storage_path,
                uploaded_at,
                analysis_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(upload_id) DO UPDATE SET
                sha256 = excluded.sha256,
                storage_path = excluded.storage_path,
                analysis_status = excluded.analysis_status
        """, (
            record["upload_id"],
            record["case_id"],
            record["filename"],
            record.get("extension"),
            record["size"],
            record.get("sha256"),
            record.get("storage_path"),
            record.get("uploaded_at", current_timestamp()),
            record.get("analysis_status", "Pending"),
        ))

        connection.commit()


def get_evidence_records(case_id):
    """Return evidence metadata for one investigation."""

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT * FROM evidence_files
            WHERE case_id = ?
            ORDER BY uploaded_at DESC
        """, (case_id,)).fetchall()

    return [dict(row) for row in rows]

def update_evidence_integrity_status(results):
    """Update integrity status for verified evidence records."""

    status_mapping = {
        "MATCH": "Verified",
        "MISMATCH": "Failed",
        "MISSING": "Failed",
        "ERROR": "Failed",
    }

    with get_connection() as connection:
        for result in results:
            upload_id = result.get("upload_id")
            verification_status = result.get("status")

            if not upload_id or verification_status not in status_mapping:
                continue

            connection.execute("""
                UPDATE evidence_files
                SET integrity_status = ?
                WHERE upload_id = ?
            """, (
                status_mapping[verification_status],
                upload_id,
            ))

        connection.commit()

def save_analysis_run(case_id, analysis_type, results):
    """Persist a duplicate or image analysis result."""

    allowed_types = {"duplicate", "image", "integrity"}

    if analysis_type not in allowed_types:
        raise ValueError(
            f"Unsupported analysis type: {analysis_type}"
        )

    result_json = json.dumps(results)

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO analysis_runs (
                case_id,
                analysis_type,
                result_json,
                created_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            case_id,
            analysis_type,
            result_json,
            current_timestamp(),
        ))

        connection.commit()


def get_analysis_history(case_id, analysis_type=None):
    """Return analysis history for an investigation."""

    with get_connection() as connection:

        if analysis_type:
            rows = connection.execute("""
                SELECT * FROM analysis_runs
                WHERE case_id = ? AND analysis_type = ?
                ORDER BY created_at DESC
            """, (case_id, analysis_type)).fetchall()

        else:
            rows = connection.execute("""
                SELECT * FROM analysis_runs
                WHERE case_id = ?
                ORDER BY created_at DESC
            """, (case_id,)).fetchall()

    history = []

    for row in rows:
        record = dict(row)
        record["results"] = json.loads(record.pop("result_json"))
        history.append(record)

    return history


def get_latest_analysis(case_id, analysis_type):
    """Return the latest analysis result for one investigation."""

    history = get_analysis_history(case_id, analysis_type)

    return history[0]["results"] if history else None

def log_activity(case_id, event_type, description, details=None):
    """Save an activity event linked to the previous event's hash."""

    if not case_id:
        raise ValueError("Activity log requires a case_id.")

    if not event_type:
        raise ValueError("Activity event_type is required.")

    if not description:
        raise ValueError("Activity description is required.")

    try:
        details_json = _canonical_json(details or {})
    except (TypeError, ValueError) as error:
        raise ValueError("Activity details must be JSON serializable.") from error
    created_at = current_timestamp()

    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        try:
            previous = connection.execute("""
                SELECT event_hash
                FROM activity_logs
                WHERE case_id = ?
                ORDER BY activity_id DESC
                LIMIT 1
            """, (case_id,)).fetchone()

            previous_hash = (
                previous["event_hash"]
                if previous and previous["event_hash"]
                else "GENESIS"
            )

            cursor = connection.execute("""
                INSERT INTO activity_logs (
                    case_id,
                    event_type,
                    description,
                    details_json,
                    created_at,
                    previous_hash,
                    event_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, '')
            """, (
                case_id,
                event_type,
                description,
                details_json,
                created_at,
                previous_hash,
            ))

            activity_id = cursor.lastrowid
            record = {
                "activity_id": activity_id,
                "case_id": case_id,
                "event_type": event_type,
                "description": description,
                "details_json": details_json,
                "created_at": created_at,
                "previous_hash": previous_hash,
            }
            event_hash = _calculate_activity_hash(record)
            connection.execute("""
                UPDATE activity_logs
                SET event_hash = ?
                WHERE activity_id = ?
            """, (event_hash, activity_id))

            count = connection.execute("""
                SELECT COUNT(*) AS count FROM activity_logs WHERE case_id = ?
            """, (case_id,)).fetchone()["count"]
            connection.execute("""
                INSERT INTO activity_chain_metadata
                    (case_id, total_events, last_activity_id, last_event_hash)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(case_id) DO UPDATE SET
                    total_events = excluded.total_events,
                    last_activity_id = excluded.last_activity_id,
                    last_event_hash = excluded.last_event_hash
            """, (case_id, count, activity_id, event_hash))
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    finally:
        connection.close()


def get_activity_chain_checkpoint(case_id):
    """Return the stored hash-chain checkpoint metadata for one investigation."""

    if not case_id or not isinstance(case_id, str):
        return None

    connection = get_connection()
    try:
        row = connection.execute("""
            SELECT case_id, total_events, last_activity_id, last_event_hash
            FROM activity_chain_metadata
            WHERE case_id = ?
        """, (case_id,)).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def get_activity_chain_fingerprint(case_id):
    """
    Compute a lightweight SHA-256 fingerprint across all activity rows and
    checkpoint metadata for one investigation.

    Unlike the UI display slice (which may be capped), this covers the full
    chain so cached verification results are invalidated if any event changes.
    """

    if not case_id or not isinstance(case_id, str):
        return None

    connection = get_connection()
    try:
        digest = hashlib.sha256()
        cursor = connection.execute("""
            SELECT activity_id, case_id, event_type, description,
                   details_json, created_at, previous_hash, event_hash
            FROM activity_logs
            WHERE case_id = ?
            ORDER BY activity_id ASC
        """, (case_id,))
        for row in cursor:
            digest.update(_canonical_json(dict(row)).encode("utf-8"))
            digest.update(b"\n")

        metadata = connection.execute("""
            SELECT case_id, total_events, last_activity_id, last_event_hash
            FROM activity_chain_metadata
            WHERE case_id = ?
        """, (case_id,)).fetchone()
        digest.update(_canonical_json(dict(metadata) if metadata else None).encode("utf-8"))
        return digest.hexdigest()
    finally:
        connection.close()


def _sign_checkpoint_payload(payload, signing_key):
    """Compute an HMAC-SHA256 hex signature over a canonical checkpoint payload."""
    canonical = _canonical_json(payload).encode("utf-8")
    return hmac.new(
        signing_key.encode("utf-8"),
        canonical,
        hashlib.sha256,
    ).hexdigest()


def build_signed_checkpoint(case_id, signing_key):
    """
    Create an externally verifiable HMAC-SHA256 signed checkpoint manifest for
    a verified activity log chain.

    The signing key is never stored in SQLite or written to the activity log.
    """

    if not case_id or not isinstance(case_id, str):
        raise ValueError("A valid case ID is required.")

    if not isinstance(signing_key, str) or not signing_key.strip():
        raise ValueError("A non-empty signing key is required.")

    verification = verify_activity_log(case_id)
    if not verification.get("valid"):
        raise ValueError(
            f"Cannot sign checkpoint because chain status is "
            f"{verification.get('status')}: {verification.get('message')}"
        )

    checkpoint = get_activity_chain_checkpoint(case_id)
    if not checkpoint:
        raise ValueError("No chain checkpoint metadata exists for this investigation.")

    payload = {
        "schema_version": 1,
        "case_id": case_id,
        "total_events": checkpoint["total_events"],
        "last_activity_id": checkpoint["last_activity_id"],
        "last_event_hash": checkpoint["last_event_hash"],
        "chain_status": verification["status"],
        "exported_at": current_timestamp(),
        "algorithm": "HMAC-SHA256",
    }

    return {
        "checkpoint": payload,
        "signature": _sign_checkpoint_payload(payload, signing_key),
    }


def verify_signed_checkpoint(case_id, manifest, signing_key):
    """
    Verify an externally stored signed checkpoint manifest against both the
    signing key and the current SQLite activity log hash chain.

    Detects full-chain rewrites that an internal DB hash chain alone cannot catch.
    """

    if not case_id or not isinstance(case_id, str):
        return {
            "valid": False,
            "status": "INVALID_INPUT",
            "signature_valid": False,
            "checkpoint_matches_db": False,
            "message": "A valid case ID is required.",
        }

    if not isinstance(signing_key, str) or not signing_key.strip():
        return {
            "valid": False,
            "status": "INVALID_INPUT",
            "signature_valid": False,
            "checkpoint_matches_db": False,
            "message": "A non-empty signing key is required.",
        }

    if not isinstance(manifest, dict):
        return {
            "valid": False,
            "status": "INVALID_INPUT",
            "signature_valid": False,
            "checkpoint_matches_db": False,
            "message": "Checkpoint manifest must be a JSON object.",
        }

    payload = manifest.get("checkpoint")
    provided_signature = manifest.get("signature")
    required_keys = {
        "schema_version",
        "case_id",
        "total_events",
        "last_activity_id",
        "last_event_hash",
        "chain_status",
        "exported_at",
        "algorithm",
    }
    if (not isinstance(payload, dict) or
            not isinstance(provided_signature, str) or
            not required_keys.issubset(payload.keys())):
        return {
            "valid": False,
            "status": "INVALID_INPUT",
            "signature_valid": False,
            "checkpoint_matches_db": False,
            "message": "Checkpoint manifest is missing required fields.",
        }

    if payload.get("algorithm") != "HMAC-SHA256":
        return {
            "valid": False,
            "status": "INVALID_INPUT",
            "signature_valid": False,
            "checkpoint_matches_db": False,
            "message": f"Unsupported checkpoint algorithm: {payload.get('algorithm')}",
        }

    expected_signature = _sign_checkpoint_payload(payload, signing_key)
    if not hmac.compare_digest(provided_signature, expected_signature):
        return {
            "valid": False,
            "status": "SIGNATURE_INVALID",
            "signature_valid": False,
            "checkpoint_matches_db": False,
            "message": "Checkpoint signature is invalid or signing key does not match.",
        }

    if payload.get("case_id") != case_id:
        return {
            "valid": False,
            "status": "INVALID_INPUT",
            "signature_valid": True,
            "checkpoint_matches_db": False,
            "message": (
                f"Checkpoint belongs to case '{payload.get('case_id')}', "
                f"not '{case_id}'."
            ),
        }

    chain_verification = verify_activity_log(case_id)
    if not chain_verification.get("valid"):
        return {
            "valid": False,
            "status": "CHECKPOINT_MISMATCH",
            "signature_valid": True,
            "checkpoint_matches_db": False,
            "chain_verification": chain_verification,
            "message": (
                f"Current activity chain failed verification "
                f"({chain_verification.get('status')}): "
                f"{chain_verification.get('message')}"
            ),
        }

    connection = get_connection()
    try:
        anchor_row = connection.execute("""
            SELECT activity_id, event_hash
            FROM activity_logs
            WHERE case_id = ? AND activity_id = ?
        """, (case_id, payload["last_activity_id"])).fetchone()

        count_up_to_anchor = connection.execute("""
            SELECT COUNT(*) AS count
            FROM activity_logs
            WHERE case_id = ? AND activity_id <= ?
        """, (case_id, payload["last_activity_id"])).fetchone()["count"]
    finally:
        connection.close()

    if (not anchor_row or
            anchor_row["event_hash"] != payload["last_event_hash"] or
            count_up_to_anchor != payload["total_events"]):
        return {
            "valid": False,
            "status": "CHECKPOINT_MISMATCH",
            "signature_valid": True,
            "checkpoint_matches_db": False,
            "chain_verification": chain_verification,
            "message": (
                "Database activity chain does not match the signed checkpoint. "
                "Records may have been rewritten, deleted, or inserted before the anchor."
            ),
        }

    new_events = chain_verification["total_events"] - payload["total_events"]
    if new_events == 0:
        return {
            "valid": True,
            "status": "VALID",
            "signature_valid": True,
            "checkpoint_matches_db": True,
            "new_events_since_checkpoint": 0,
            "chain_verification": chain_verification,
            "message": "Signed checkpoint signature and complete activity chain match exactly.",
        }

    return {
        "valid": True,
        "status": "VALID_WITH_NEW_EVENTS",
        "signature_valid": True,
        "checkpoint_matches_db": True,
        "new_events_since_checkpoint": new_events,
        "chain_verification": chain_verification,
        "message": (
            f"Signed checkpoint matches history; {new_events} new valid "
            f"event(s) have been appended since the checkpoint."
        ),
    }


def verify_activity_log(case_id):
    """
    Verify the complete hash chain for one investigation.

    Returns an overall status and the first detected problem.
    Does not modify any activity records or chain metadata.
    """

    if not case_id or not isinstance(case_id, str):
        return {
            "valid": False,
            "status": "INVALID_INPUT",
            "checked_events": 0,
            "total_events": 0,
            "failed_activity_id": None,
            "message": "A valid case ID is required.",
        }

    connection = None
    try:
        connection = get_connection()
        rows = connection.execute("""
            SELECT activity_id, case_id, event_type, description,
                   details_json, created_at, previous_hash, event_hash
            FROM activity_logs
            WHERE case_id = ?
            ORDER BY activity_id ASC
        """, (case_id,)).fetchall()

        metadata = connection.execute("""
            SELECT total_events, last_activity_id, last_event_hash
            FROM activity_chain_metadata
            WHERE case_id = ?
        """, (case_id,)).fetchone()
    except sqlite3.Error as error:
        return {
            "valid": False,
            "status": "VERIFICATION_ERROR",
            "checked_events": 0,
            "total_events": 0,
            "failed_activity_id": None,
            "message": f"Database verification error: {error}",
        }
    finally:
        if connection is not None:
            connection.close()

    if not rows:
        if metadata and metadata["total_events"] > 0:
            return {
                "valid": False,
                "status": "CHAIN_BROKEN",
                "checked_events": 0,
                "total_events": 0,
                "failed_activity_id": metadata["last_activity_id"],
                "message": (
                    "All activity records are missing; the chain checkpoint "
                    f"expects {metadata['total_events']} event(s)."
                ),
            }
        return {
            "valid": False,
            "status": "EMPTY",
            "checked_events": 0,
            "total_events": 0,
            "failed_activity_id": None,
            "message": "No activity events have been recorded.",
        }

    previous_hash = "GENESIS"
    checked = 0
    for row in rows:
        record = dict(row)
        if record["case_id"] != case_id:
            return {
                "valid": False,
                "status": "HASH_MISMATCH",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": record["activity_id"],
                "message": "Activity record case ID does not match the investigation.",
            }
        if record["previous_hash"] != previous_hash:
            return {
                "valid": False,
                "status": "CHAIN_BROKEN",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": record["activity_id"],
                "message": "Previous hash does not match the preceding event.",
            }
        if not record["event_hash"] or not isinstance(record["event_hash"], str):
            return {
                "valid": False,
                "status": "HASH_MISMATCH",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": record["activity_id"],
                "message": "Activity event hash is missing.",
            }
        try:
            canonical_details = _canonical_details_json(record["details_json"])
        except (json.JSONDecodeError, TypeError, ValueError):
            return {
                "valid": False,
                "status": "INVALID_INPUT",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": record["activity_id"],
                "message": "Activity details JSON is malformed.",
            }
        if record["details_json"] != canonical_details:
            return {
                "valid": False,
                "status": "HASH_MISMATCH",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": record["activity_id"],
                "message": "Activity details JSON representation has been modified.",
            }
        try:
            expected_hash = _calculate_activity_hash(record)
        except (json.JSONDecodeError, TypeError, ValueError):
            return {
                "valid": False,
                "status": "INVALID_INPUT",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": record["activity_id"],
                "message": "Activity details JSON is malformed.",
            }
        if record["event_hash"] != expected_hash:
            return {
                "valid": False,
                "status": "HASH_MISMATCH",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": record["activity_id"],
                "message": "Activity record content has been modified.",
            }
        checked += 1
        previous_hash = record["event_hash"]

    if metadata:
        last = dict(rows[-1])
        if metadata["total_events"] != len(rows):
            return {
                "valid": False,
                "status": "CHAIN_BROKEN",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": last["activity_id"],
                "message": (
                    "Activity count differs from the chain checkpoint; "
                    "records may have been deleted."
                ),
            }
        if (metadata["last_activity_id"] != last["activity_id"] or
                metadata["last_event_hash"] != last["event_hash"]):
            return {
                "valid": False,
                "status": "CHAIN_BROKEN",
                "checked_events": checked,
                "total_events": len(rows),
                "failed_activity_id": last["activity_id"],
                "message": "Activity chain checkpoint does not match the last event.",
            }

    return {
        "valid": True,
        "status": "VALID",
        "checked_events": checked,
        "total_events": len(rows),
        "failed_activity_id": None,
        "message": "Activity log hash chain is valid.",
    }


def get_activity_logs(case_id, limit=500):
    """Return recent activity events for one investigation."""

    if not case_id:
        return []

    limit = max(1, min(int(limit), 5000))

    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT
                activity_id,
                case_id,
                event_type,
                description,
                details_json,
                created_at,
                previous_hash,
                event_hash
            FROM activity_logs
            WHERE case_id = ?
            ORDER BY created_at DESC, activity_id DESC
            LIMIT ?
        """, (case_id, limit)).fetchall()
    finally:
        connection.close()

    activities = []

    for row in rows:
        record = dict(row)

        try:
            record["details"] = json.loads(
                record.pop("details_json") or "{}"
            )
        except (json.JSONDecodeError, TypeError):
            record["details"] = {}

        activities.append(record)

    return activities