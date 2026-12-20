# EVIDENCE EYE — Frontend–Backend Architecture

## High-Level Data Flow

```text
Streamlit UI (frontend/*.py)
    │
    ├──► Backend Forensic Logic (backend/*.py)
    │      ├── file_validation.py   — File existence, size, PIL image verification
    │      ├── metadata.py          — File stats, UTC timestamps, SHA-256
    │      ├── hashing.py           — SHA-256 calculation & exact duplicate detection
    │      ├── image_analysis.py    — pHash calculation (path or bytes)
    │      ├── similarity.py        — Hamming distance, similarity %, near-duplicate pairs
    │      ├── clustering.py        — BFS connected-component near-duplicate clustering
    │      ├── integrity.py         — Baseline creation & constant-time verification
    │      └── analysis.py          — Unified pipeline adapted to local SQLite schema
    │
    ├──► SQLite Persistence & Audit Layer (database/database.py)
    │      ├── investigations
    │      ├── evidence_files       (metadata + storage_path; no raw bytes)
    │      ├── analysis_runs        (duplicate, image, integrity history)
    │      ├── activity_logs        (per-case SHA-256 hash chain)
    │      └── activity_chain_metadata
    │
    └──► Safe File Storage (data/evidence/<sha256(case_id)[:24]>/<upload_id><ext>)
```

## Page-by-Page Integration Map

| Page (`frontend/`) | Backend Modules | Database Functions | Audit Events |
|---|---|---|---|
| `dashboard.py` | — | `get_investigations`, `get_evidence_records`, `get_latest_analysis` | — |
| `new_investigation.py` | — | `get_investigations`, `save_investigation`, `log_activity` | `INVESTIGATION_CREATED` |
| `upload_evidence.py` | `backend.file_validation.validate_file`, `backend.metadata.extract_file_metadata` | `get_evidence_records`, `save_evidence_record`, `log_activity` | `EVIDENCE_UPLOADED` |
| `duplicate_analysis.py` | `backend.hashing.calculate_sha256`, `backend.hashing.detect_exact_duplicates` | `get_latest_analysis`, `save_analysis_run`, `log_activity` | `DUPLICATE_ANALYSIS` |
| `image_comparison.py` | `backend.image_analysis.calculate_phash_from_bytes`, `backend.similarity.compare_phashes`, `backend.clustering.group_near_duplicates` | `get_latest_analysis`, `save_analysis_run`, `log_activity` | `IMAGE_ANALYSIS` |
| `integrity_verification.py` | `backend.integrity.verify_evidence_records` | `get_evidence_records`, `get_analysis_history`, `save_analysis_run`, `update_evidence_integrity_status`, `log_activity` | `INTEGRITY_VERIFICATION`, `INTEGRITY_FAILURE` |
| `analytics.py` | — | `get_investigations`, `get_evidence_records`, `get_analysis_history`, `get_latest_analysis` | — |
| `reports.py` | ReportLab PDF + CSV builders | `get_evidence_records`, `get_analysis_history`, `get_activity_logs`, `get_activity_chain_checkpoint`, `get_activity_chain_fingerprint`, `verify_activity_log`, `build_signed_checkpoint`, `verify_signed_checkpoint`, `log_activity` | `REPORT_GENERATED` |

## Storage & Integrity Guarantees

- Original uploaded evidence files are opened exclusively with mode `"xb"` (never overwritten).
- Raw evidence bytes are never stored inside SQLite.
- Paths are sanitized using hashed case folders, UUID filenames, and `Path.resolve().is_relative_to(DATA_DIR)` traversal checks.
- Evidence integrity verification uses constant-time `hmac.compare_digest` and never overwrites the originally recorded SHA-256 hash.
- The `activity_logs` hash chain is **tamper-evident, not tamper-proof**; optional external HMAC-SHA256 signed checkpoints add protection against full-database rewrites.
- Perceptual hashing (pHash) identifies visually similar candidates and is explicitly distinguished from exact SHA-256 byte equality.

## Remote Backend Compatibility

All remote backend capabilities from `origin/main` (`55aeff1`) are integrated while keeping the richer local normalized SQLite schema:

- `backend/file_validation.py` preserves `.webp` support alongside remote image extensions.
- `backend/similarity.py` keeps local `hamming_distance`/`compare_phashes` and adds remote-compatible `calculate_hamming_distance` and `detect_near_duplicates`.
- `backend/integrity.py` keeps local `verify_file_integrity(file_path, expected_sha256)` and `verify_evidence_records`, and adds `create_integrity_record(file_path)`.
- `backend/analysis.py` preserves `analyze_collection` and adapts `run_and_save_investigation` to persist into the local `investigations`, `analysis_runs`, and `activity_logs` tables.
