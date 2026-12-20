# EVIDENCE EYE — Frontend & Backend Integration Audit

**Audit date:** 2026-12-20  
**Local branch / commit:** `frontend-dev` (`751c303`)  
**Remote repository:** `https://github.com/Lipsa-Reddy/evidence-eye.git`  
**Remote ref compared:** `origin/main` (`55aeff1`)

> Note: No local files were overwritten with remote versions, no commits or
> pushes were made, and the local production database (`data/evidence_eye.db`)
> was left untouched during this audit.

---

## 1. Repository & Module Comparison

| Module / File | Local (`frontend-dev`) | Remote (`origin/main`) | Status / Action |
|---|---|---|---|
| `app.py` | 8-page sidebar router, calls `initialize_database()` | Minimal wrapper calling `frontend.dashboard.main()` | Preserve local; keep routing consistent |
| `.streamlit/config.toml` | Missing | Dark theme config (`#0b1220` / `#38bdf8`) | Adopt from remote |
| `backend/hashing.py` | `calculate_sha256`, `detect_exact_duplicates` | Same + unused `combinations` and `calculate_phash` imports | Preserve clean local version |
| `backend/image_analysis.py` | `calculate_phash` (path or bytes) + `calculate_phash_from_bytes` | `calculate_phash` (path only) | Preserve local (superset) |
| `backend/similarity.py` | `hamming_distance`, `calculate_similarity`, `compare_phashes` | `calculate_hamming_distance`, `calculate_similarity`, `detect_near_duplicates` | Unify: keep local + add remote `calculate_hamming_distance` & `detect_near_duplicates` |
| `backend/integrity.py` | `verify_file_integrity(file_path, expected_sha256)`, `verify_evidence_records` (`MATCH`/`MISMATCH`/`MISSING`/`ERROR`, `hmac.compare_digest`) | `create_integrity_record(file_path)`, `verify_file_integrity(integrity_record)` (`UNCHANGED`/`MODIFIED`/`FILE_MISSING`) | Preserve local signature; add `create_integrity_record` |
| `backend/file_validation.py` | **Missing** | `validate_file(file_path)` (checks exists, regular file, non-empty, `PIL.Image.verify()`) | Integrate locally (add `.webp` to preserve local support) |
| `backend/metadata.py` | **Empty (0 bytes)** | `extract_file_metadata(file_path)` (name, ext, size, UTC timestamps, SHA-256) | Integrate from remote |
| `backend/clustering.py` | **Empty (0 bytes)** | `group_near_duplicates`, `analyze_image_collection` | Integrate from remote |
| `backend/analysis.py` | **Missing** | `analyze_collection`, `run_and_save_investigation` | Integrate; adapt `run_and_save_investigation` to local SQLite schema |
| `database/database.py` | Normalized multi-table schema (`investigations`, `evidence_files`, `analysis_runs`, `activity_logs`, `activity_chain_metadata`), hash chain & HMAC checkpoints | Single flat `investigations(id, case_name, analysis_date, total_files, valid_files, results_json)` | **Preserve local schema & data**; do not downgrade |
| `frontend/dashboard.py` | Live SQLite metrics, charts, recent cases | Empty (0 bytes) | Preserve local |
| `frontend/new_investigation.py` | Form, validation, SQLite save, `INVESTIGATION_CREATED` log | Missing | Preserve local; ensure DB sync |
| `frontend/upload_evidence.py` | Multi-file upload, SHA-256, safe storage, SQLite metadata | Missing | Connect to `backend/file_validation.py` & `backend/metadata.py` |
| `frontend/duplicate_analysis.py` | Calls `backend/hashing.py`, persists to SQLite, CSV export | Missing | Preserve local |
| `frontend/image_comparison.py` | Calls `backend/image_analysis.py` & `backend/similarity.py`, persists to SQLite | Missing | Integrate `backend/clustering.py` (`group_near_duplicates`) |
| `frontend/integrity_verification.py` | Calls `backend/integrity.py`, persists history, updates `integrity_status` | Missing | Preserve local |
| `frontend/analytics.py` | Loads live evidence & duplicate/image runs from SQLite | Missing | Add verified/failed integrity metrics & analysis history table |
| `frontend/reports.py` | Live summary, evidence register, CSV, PDF, activity log, hash-chain & HMAC checkpoints | Missing | Include image clusters in UI/PDF if present |

---

## 2. Feature Classification (Pre-Integration)

| Feature | Classification | Notes |
|---|---|---|
| Investigation management | COMPLETE | Case CRUD (create/read/select) backed by SQLite; case-scoped IDs |
| Evidence upload & storage | PARTIALLY IMPLEMENTED | Safe paths, SHA-256, persistence work; does not yet use `backend/file_validation.py` (`Image.verify()`) or `backend/metadata.py` |
| Exact duplicate detection | COMPLETE | Uses `backend/hashing.py`, persists to `analysis_runs`, CSV export, logs `DUPLICATE_ANALYSIS` |
| Perceptual image comparison | PARTIALLY IMPLEMENTED | Uses `image_analysis.py` & `similarity.py`, persists results; missing connected-component clustering (`backend/clustering.py`) |
| Near-duplicate clustering | NOT IMPLEMENTED (locally) | Exists on `origin/main`, empty file locally |
| File validation backend | NOT IMPLEMENTED (locally) | Exists on `origin/main`, missing locally |
| Metadata extraction backend | NOT IMPLEMENTED (locally) | Exists on `origin/main`, empty file locally |
| Unified analysis pipeline | NOT IMPLEMENTED (locally) | `backend/analysis.py` exists on `origin/main`, missing locally and uses incompatible DB signature |
| Evidence integrity verification | COMPLETE | Uses `hmac.compare_digest`, persists history, updates `integrity_status`, logs `INTEGRITY_VERIFICATION` / `INTEGRITY_FAILURE` |
| Analytics dashboard | PARTIALLY IMPLEMENTED | Live SQLite evidence/duplicate/image data connected; missing verified count, failed integrity count, and analysis history |
| Reports (CSV & PDF) | COMPLETE | Live data, ReportLab PDF, activity log hashes, audit verification status, HMAC checkpoint panel; can also surface image clusters |
| Forensic activity log & hash chain | COMPLETE | Canonical JSON SHA-256 chain, checkpoints, migration, full-chain fingerprint cache invalidation |
| External signed checkpoints | COMPLETE | HMAC-SHA256 export/verify in `database.py` and `frontend/reports.py` |
| Dashboard | COMPLETE | Connected to live SQLite metrics and charts |
| Streamlit dark theme config | NOT IMPLEMENTED (locally) | `.streamlit/config.toml` exists on `origin/main`, missing locally |
| Remote backend unit & integration tests | NOT IMPLEMENTED (locally) | `test_file_validation.py`, `test_metadata.py`, `test_clustering.py`, `test_analysis.py`, `test_integration.py` |

---

## 3. Incompatibilities & Risks Identified

1. **Database schema incompatibility:** Remote `database/database.py` expects a single table with `save_investigation(case_name, analysis_results)` returning an integer row ID. Local `database/database.py` uses `save_investigation(case_dict)` with string `case_id` primary keys, foreign keys, `evidence_files`, `analysis_runs`, `activity_logs`, and `activity_chain_metadata`. Replacing the local database module would break all local features and risk existing data.
2. **Function signature mismatch in `backend/integrity.py`:** Remote `verify_file_integrity(integrity_record)` takes a dict and returns `UNCHANGED`/`MODIFIED`/`FILE_MISSING`, whereas local `verify_file_integrity(file_path, expected_sha256)` takes two arguments and returns `MATCH`/`MISMATCH`/`MISSING` (with constant-time comparison and SHA-256 format validation). Keep the local signature intact and add `create_integrity_record(file_path)`.
3. **Function name/key mismatch in `backend/similarity.py`:** Remote uses `calculate_hamming_distance` and key `hash_similarity`; local uses `hamming_distance` and key `similarity_percent`. Keep local names intact and add `calculate_hamming_distance` and `detect_near_duplicates` so `backend/clustering.py` works cleanly.
4. **Extension coverage mismatch in `backend/file_validation.py`:** Remote `IMAGE_EXTENSIONS` omits `.webp`, while local `upload_evidence.py` and `image_comparison.py` support `.webp`. Include `.webp` in `backend/file_validation.py`.
5. **Security considerations:**
   - Upload validation should verify image bytes via `backend/file_validation.py` before accepting corrupted files disguised with image extensions.
   - `backend/metadata.py` exposes `file_path`; UI/reports should avoid unnecessarily surfacing internal server filesystem paths when showing evidence metadata.
   - `backend/analysis.py` `run_and_save_investigation` must safely save to the local normalized SQLite schema without storing raw file bytes.
   - pHash and SHA-256 limitations must remain explicitly documented in UI/reports (tamper-evident, not tamper-proof; pHash is visual similarity, not proof of identity).

---

## 4. Required Implementation Plan

1. Add `.streamlit/config.toml` from remote.
2. Implement `backend/file_validation.py` (including `.webp`), `backend/metadata.py`, `backend/clustering.py`, and `backend/analysis.py` (adapted to local DB schema).
3. Update `backend/similarity.py` (add `calculate_hamming_distance`, `detect_near_duplicates`) and `backend/integrity.py` (add `create_integrity_record`).
4. Connect `frontend/upload_evidence.py` to `backend/file_validation.py` and `backend/metadata.py` (keeping original uploaded bytes unmodified and safe path checks intact).
5. Connect `frontend/image_comparison.py` to `backend/clustering.py` (`group_near_duplicates`) and persist clusters in `analysis_runs`.
6. Upgrade `frontend/analytics.py` with verified evidence count, failed integrity check count, and analysis history table from SQLite.
7. Surface saved similar-image clusters in `frontend/reports.py` (UI and PDF).
8. Add automated tests: `test_file_validation.py`, `test_metadata.py`, `test_clustering.py`, `test_analysis.py`, and `test_integration.py`.
9. Verify with `py_compile`, `pytest -v`, `pytest -q`, and Streamlit `AppTest` end-to-end checks.
10. Update `README.md` and create `docs/FRONTEND_BACKEND_ARCHITECTURE.md` and `docs/INTEGRATION_TEST_REPORT.md`.
