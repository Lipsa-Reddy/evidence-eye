import sqlite3

import database.database as db


def isolated_db(tmp_path, monkeypatch):
    database_file = tmp_path / "activity.db"
    monkeypatch.setattr(db, "DATABASE_PATH", database_file)
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    db.initialize_database()
    return database_file


def save_case(case_id):
    db.save_investigation({
        "case_id": case_id,
        "title": "Activity test",
        "created_at": "2026-01-01",
    })


def test_activity_chain_normal_operation(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("CASE-1")
    save_case("CASE-2")

    db.log_activity("CASE-1", "ONE", "first", {"n": 1})
    db.log_activity("CASE-1", "TWO", "second", {"n": 2})
    db.log_activity("CASE-1", "THREE", "third", {"n": 3})

    db.log_activity("CASE-2", "ONE", "independent", {})

    with db.get_connection() as connection:
        rows = connection.execute(
            "SELECT previous_hash, event_hash FROM activity_logs "
            "WHERE case_id='CASE-1' ORDER BY activity_id"
        ).fetchall()
        independent = connection.execute(
            "SELECT previous_hash FROM activity_logs WHERE case_id='CASE-2'"
        ).fetchone()

    assert rows[0]["previous_hash"] == "GENESIS"
    assert rows[1]["previous_hash"] == rows[0]["event_hash"]
    assert rows[2]["previous_hash"] == rows[1]["event_hash"]
    assert independent["previous_hash"] == "GENESIS"
    assert db.verify_activity_log("CASE-1")["status"] == "VALID"
    assert db.verify_activity_log("CASE-2")["status"] == "VALID"


def test_empty_and_invalid_cases(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    assert db.verify_activity_log("NO-CASE")["status"] == "EMPTY"
    assert db.verify_activity_log("")["status"] == "INVALID_INPUT"


def test_tampering_and_deletion_are_detected(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("TAMPER")
    db.log_activity("TAMPER", "ONE", "first", {})
    db.log_activity("TAMPER", "TWO", "second", {})

    with db.get_connection() as connection:
        activity_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='TAMPER' "
            "ORDER BY activity_id LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET description='changed' WHERE activity_id=?",
            (activity_id,),
        )
    assert db.verify_activity_log("TAMPER")["status"] == "HASH_MISMATCH"

    db.initialize_database()
    with db.get_connection() as connection:
        connection.execute("DELETE FROM activity_logs WHERE case_id='TAMPER'")
        connection.execute(
            "DELETE FROM activity_chain_metadata WHERE case_id='TAMPER'"
        )
    db.log_activity("TAMPER", "ONE", "first", {})
    db.log_activity("TAMPER", "TWO", "second", {})
    with db.get_connection() as connection:
        first_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='TAMPER' "
            "ORDER BY activity_id LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute("DELETE FROM activity_logs WHERE activity_id=?", (first_id,))
    assert db.verify_activity_log("TAMPER")["status"] == "CHAIN_BROKEN"


def test_legacy_table_migration(tmp_path, monkeypatch):
    database_file = tmp_path / "legacy.db"
    monkeypatch.setattr(db, "DATABASE_PATH", database_file)
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    with sqlite3.connect(database_file) as connection:
        connection.execute("""
            CREATE TABLE investigations (
                case_id TEXT PRIMARY KEY, title TEXT NOT NULL, investigator TEXT,
                reference TEXT, description TEXT, category TEXT, status TEXT,
                created_at TEXT, extra_json TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE activity_logs (
                activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL, event_type TEXT NOT NULL,
                description TEXT NOT NULL, details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        connection.execute(
            "INSERT INTO investigations "
            "(case_id,title,status,created_at,extra_json) VALUES (?,?,?, ?,?)",
            ("LEGACY", "Legacy", "Active", "2026-01-01", "{}"),
        )
        connection.execute("""
            INSERT INTO activity_logs
            (case_id,event_type,description,details_json,created_at)
            VALUES ('LEGACY','LEGACY','old','{\"b\":2,\"a\":1}','2026-01-01')
        """)

    db.initialize_database()
    result = db.verify_activity_log("LEGACY")
    assert result["status"] == "VALID"
    db.initialize_database()
    assert db.verify_activity_log("LEGACY")["status"] == "VALID"


def test_all_security_fields_are_tamper_detected(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("FIELDS")

    for event_type in ("ONE", "TWO"):
        db.log_activity("FIELDS", event_type, event_type.lower(), {"index": event_type})

    with db.get_connection() as connection:
        first = connection.execute(
            "SELECT * FROM activity_logs WHERE case_id='FIELDS' "
            "ORDER BY activity_id LIMIT 1"
        ).fetchone()
        activity_id = first["activity_id"]

    mutations = (
        ("description", "changed"),
        ("event_type", "CHANGED"),
        ("details_json", '{"changed":true}'),
        ("created_at", "1900-01-01"),
        ("previous_hash", "CHANGED"),
        ("event_hash", "CHANGED"),
    )

    for column, value in mutations:
        # Restore a clean chain before each mutation.
        db.initialize_database()
        with db.get_connection() as connection:
            connection.execute("DELETE FROM activity_logs WHERE case_id='FIELDS'")
            connection.execute("DELETE FROM activity_chain_metadata WHERE case_id='FIELDS'")
        db.log_activity("FIELDS", "ONE", "one", {"index": "ONE"})
        db.log_activity("FIELDS", "TWO", "two", {"index": "TWO"})
        with db.get_connection() as connection:
            activity_id = connection.execute(
                "SELECT activity_id FROM activity_logs WHERE case_id='FIELDS' "
                "ORDER BY activity_id LIMIT 1"
            ).fetchone()["activity_id"]
            connection.execute(
                f"UPDATE activity_logs SET {column}=? WHERE activity_id=?",
                (value, activity_id),
            )
        result = db.verify_activity_log("FIELDS")
        assert result["status"] in {"HASH_MISMATCH", "CHAIN_BROKEN", "INVALID_INPUT"}


def test_deleted_first_and_final_events_break_chain(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("DELETE")
    db.log_activity("DELETE", "ONE", "one", {})
    db.log_activity("DELETE", "TWO", "two", {})
    db.log_activity("DELETE", "THREE", "three", {})

    with db.get_connection() as connection:
        ids = [
            row["activity_id"]
            for row in connection.execute(
                "SELECT activity_id FROM activity_logs WHERE case_id='DELETE' "
                "ORDER BY activity_id"
            )
        ]

    with db.get_connection() as connection:
        connection.execute("DELETE FROM activity_logs WHERE activity_id=?", (ids[0],))
    assert db.verify_activity_log("DELETE")["status"] == "CHAIN_BROKEN"

    # Recreate and delete only the final event.
    with db.get_connection() as connection:
        connection.execute("DELETE FROM activity_logs WHERE case_id='DELETE'")
        connection.execute("DELETE FROM activity_chain_metadata WHERE case_id='DELETE'")
    db.log_activity("DELETE", "ONE", "one", {})
    db.log_activity("DELETE", "TWO", "two", {})
    with db.get_connection() as connection:
        final_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='DELETE' "
            "ORDER BY activity_id DESC LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute("DELETE FROM activity_logs WHERE activity_id=?", (final_id,))
    assert db.verify_activity_log("DELETE")["status"] == "CHAIN_BROKEN"


def test_malformed_details_missing_and_empty_hashes(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("INVALID")
    db.log_activity("INVALID", "ONE", "one", {})

    with db.get_connection() as connection:
        activity_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='INVALID'"
        ).fetchone()["activity_id"]

    with db.get_connection() as connection:
        connection.execute(
            "UPDATE activity_logs SET details_json='{' WHERE activity_id=?",
            (activity_id,),
        )
    assert db.verify_activity_log("INVALID")["status"] in {"INVALID_INPUT", "HASH_MISMATCH"}

    db.initialize_database()
    with db.get_connection() as connection:
        connection.execute("DELETE FROM activity_logs WHERE case_id='INVALID'")
        connection.execute("DELETE FROM activity_chain_metadata WHERE case_id='INVALID'")
    db.log_activity("INVALID", "ONE", "one", {})
    with db.get_connection() as connection:
        activity_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='INVALID'"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET event_hash='' WHERE activity_id=?",
            (activity_id,),
        )
    assert db.verify_activity_log("INVALID")["status"] == "HASH_MISMATCH"


def test_populated_legacy_chain_is_not_rebaselined(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("POPULATED")
    db.log_activity("POPULATED", "ONE", "one", {})

    with db.get_connection() as connection:
        original = connection.execute(
            "SELECT previous_hash,event_hash FROM activity_logs "
            "WHERE case_id='POPULATED'"
        ).fetchone()

    db.initialize_database()

    with db.get_connection() as connection:
        after = connection.execute(
            "SELECT previous_hash,event_hash FROM activity_logs "
            "WHERE case_id='POPULATED'"
        ).fetchone()

    assert tuple(original) == tuple(after)
    assert db.verify_activity_log("POPULATED")["status"] == "VALID"


def test_details_json_whitespace_and_key_order_tampering_detected(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("CANON")
    db.log_activity("CANON", "ONE", "first", {"b": 2, "a": 1})

    with db.get_connection() as connection:
        row_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='CANON'"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET details_json=? WHERE activity_id=?",
            ('{"b":2,"a":1}', row_id),
        )
        connection.commit()

    result = db.verify_activity_log("CANON")
    assert result["valid"] is False
    assert result["status"] == "HASH_MISMATCH"
    assert result["failed_activity_id"] == row_id

    with db.get_connection() as connection:
        connection.execute(
            "UPDATE activity_logs SET details_json=? WHERE activity_id=?",
            ('{"a": 1, "b": 2}', row_id),
        )
        connection.commit()

    result = db.verify_activity_log("CANON")
    assert result["valid"] is False
    assert result["status"] == "HASH_MISMATCH"


def test_modified_case_id_detected(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("SRC")
    save_case("DST")
    db.log_activity("SRC", "ONE", "first", {})
    db.log_activity("SRC", "TWO", "second", {})

    with db.get_connection() as connection:
        first_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='SRC' "
            "ORDER BY activity_id LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET case_id='DST' WHERE activity_id=?",
            (first_id,),
        )
        connection.commit()

    src_result = db.verify_activity_log("SRC")
    dst_result = db.verify_activity_log("DST")
    assert src_result["valid"] is False
    assert src_result["status"] == "CHAIN_BROKEN"
    assert dst_result["valid"] is False
    assert dst_result["status"] in {"HASH_MISMATCH", "CHAIN_BROKEN"}


def test_reordered_activity_ids_detected(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("ORDER")
    db.log_activity("ORDER", "ONE", "first", {})
    db.log_activity("ORDER", "TWO", "second", {})

    with db.get_connection() as connection:
        ids = [
            row["activity_id"]
            for row in connection.execute(
                "SELECT activity_id FROM activity_logs WHERE case_id='ORDER' "
                "ORDER BY activity_id"
            )
        ]
        connection.execute("UPDATE activity_logs SET activity_id=999 WHERE activity_id=?", (ids[0],))
        connection.execute("UPDATE activity_logs SET activity_id=? WHERE activity_id=?", (ids[0], ids[1]))
        connection.execute("UPDATE activity_logs SET activity_id=? WHERE activity_id=999", (ids[1],))
        connection.commit()

    result = db.verify_activity_log("ORDER")
    assert result["valid"] is False
    assert result["status"] in {"HASH_MISMATCH", "CHAIN_BROKEN"}


def test_deleted_middle_event_and_all_events_report_accurate_counts(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("MID")
    db.log_activity("MID", "ONE", "one", {})
    db.log_activity("MID", "TWO", "two", {})
    db.log_activity("MID", "THREE", "three", {})

    with db.get_connection() as connection:
        ids = [
            row["activity_id"]
            for row in connection.execute(
                "SELECT activity_id FROM activity_logs WHERE case_id='MID' "
                "ORDER BY activity_id"
            )
        ]
        connection.execute("DELETE FROM activity_logs WHERE activity_id=?", (ids[1],))
        connection.commit()

    result = db.verify_activity_log("MID")
    assert result["valid"] is False
    assert result["status"] == "CHAIN_BROKEN"
    assert result["checked_events"] == 1
    assert result["failed_activity_id"] == ids[2]

    with db.get_connection() as connection:
        connection.execute("DELETE FROM activity_logs WHERE case_id='MID'")
        connection.commit()

    all_deleted = db.verify_activity_log("MID")
    assert all_deleted["valid"] is False
    assert all_deleted["status"] == "CHAIN_BROKEN"
    assert all_deleted["checked_events"] == 0


def test_delete_final_event_detected_with_accurate_checked_count(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("TAIL")
    db.log_activity("TAIL", "ONE", "one", {})
    db.log_activity("TAIL", "TWO", "two", {})
    db.log_activity("TAIL", "THREE", "three", {})

    with db.get_connection() as connection:
        final_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='TAIL' "
            "ORDER BY activity_id DESC LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute("DELETE FROM activity_logs WHERE activity_id=?", (final_id,))
        connection.commit()

    result = db.verify_activity_log("TAIL")
    assert result["valid"] is False
    assert result["status"] == "CHAIN_BROKEN"
    assert result["checked_events"] == 2
    assert result["total_events"] == 2


def test_old_event_tampering_detected_even_with_valid_later_events(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("OLD")
    for idx in range(5):
        db.log_activity("OLD", f"E{idx}", f"event {idx}", {"i": idx})

    with db.get_connection() as connection:
        first_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='OLD' "
            "ORDER BY activity_id LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET description='tampered' WHERE activity_id=?",
            (first_id,),
        )
        connection.commit()

    result = db.verify_activity_log("OLD")
    assert result["valid"] is False
    assert result["status"] == "HASH_MISMATCH"
    assert result["failed_activity_id"] == first_id
    assert result["checked_events"] == 0


def test_legacy_migration_multiple_investigations_preserves_data(tmp_path, monkeypatch):
    database_file = tmp_path / "multi_legacy.db"
    monkeypatch.setattr(db, "DATABASE_PATH", database_file)
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    with sqlite3.connect(database_file) as connection:
        connection.execute("""
            CREATE TABLE investigations (
                case_id TEXT PRIMARY KEY, title TEXT NOT NULL, investigator TEXT,
                reference TEXT, description TEXT, category TEXT, status TEXT,
                created_at TEXT, extra_json TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE evidence_files (
                upload_id TEXT PRIMARY KEY, case_id TEXT NOT NULL,
                filename TEXT NOT NULL, extension TEXT, size_bytes INTEGER NOT NULL,
                sha256 TEXT, storage_path TEXT, uploaded_at TEXT,
                analysis_status TEXT DEFAULT 'Pending'
            )
        """)
        connection.execute("""
            CREATE TABLE activity_logs (
                activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL, event_type TEXT NOT NULL,
                description TEXT NOT NULL, details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        for cid in ("LEG-A", "LEG-B"):
            connection.execute(
                "INSERT INTO investigations (case_id,title,status,created_at,extra_json) "
                "VALUES (?,?,?,?,?)",
                (cid, f"Case {cid}", "Active", "2026-01-01", "{}"),
            )
            connection.execute(
                "INSERT INTO evidence_files (upload_id,case_id,filename,size_bytes) "
                "VALUES (?,?,?,?)",
                (f"EV-{cid}", cid, f"{cid}.jpg", 123),
            )
        connection.execute(
            "INSERT INTO activity_logs (case_id,event_type,description,details_json,created_at) "
            "VALUES ('LEG-A','E1','a1','{}','2026-01-01')"
        )
        connection.execute(
            "INSERT INTO activity_logs (case_id,event_type,description,details_json,created_at) "
            "VALUES ('LEG-B','E1','b1','{}','2026-01-02')"
        )
        connection.execute(
            "INSERT INTO activity_logs (case_id,event_type,description,details_json,created_at) "
            "VALUES ('LEG-A','E2','a2','{\"z\":1,\"a\":2}','2026-01-03')"
        )

    db.initialize_database()
    assert len(db.get_investigations()) == 2
    assert len(db.get_evidence_records("LEG-A")) == 1
    assert len(db.get_evidence_records("LEG-B")) == 1
    assert db.verify_activity_log("LEG-A")["status"] == "VALID"
    assert db.verify_activity_log("LEG-B")["status"] == "VALID"

    with db.get_connection() as connection:
        a_rows = connection.execute(
            "SELECT previous_hash, event_hash FROM activity_logs "
            "WHERE case_id='LEG-A' ORDER BY activity_id"
        ).fetchall()
        b_rows = connection.execute(
            "SELECT previous_hash, event_hash FROM activity_logs "
            "WHERE case_id='LEG-B' ORDER BY activity_id"
        ).fetchall()

    assert a_rows[0]["previous_hash"] == "GENESIS"
    assert a_rows[1]["previous_hash"] == a_rows[0]["event_hash"]
    assert b_rows[0]["previous_hash"] == "GENESIS"

    # Idempotency check
    db.initialize_database()
    with db.get_connection() as connection:
        a_after = connection.execute(
            "SELECT previous_hash, event_hash FROM activity_logs "
            "WHERE case_id='LEG-A' ORDER BY activity_id"
        ).fetchall()
    assert [tuple(r) for r in a_rows] == [tuple(r) for r in a_after]


def test_interrupted_migration_empty_prefix_valid_suffix(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("PARTIAL")

    with db.get_connection() as connection:
        connection.execute(
            "INSERT INTO activity_logs "
            "(case_id,event_type,description,details_json,created_at,previous_hash,event_hash) "
            "VALUES ('PARTIAL','LEGACY','old','{\"k\":1}','2026-01-01','GENESIS','')"
        )
        connection.commit()

    # Log a valid suffix starting at GENESIS (simulating interrupted migration shape)
    db.log_activity("PARTIAL", "NEW", "new event", {"k": 2})

    db.initialize_database()
    result = db.verify_activity_log("PARTIAL")
    assert result["status"] == "VALID"
    assert result["total_events"] == 2


def test_interrupted_migration_malformed_prefix_does_not_crash(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("BADPREFIX")

    with db.get_connection() as connection:
        connection.execute(
            "INSERT INTO activity_logs "
            "(case_id,event_type,description,details_json,created_at,previous_hash,event_hash) "
            "VALUES ('BADPREFIX','LEGACY','old','{bad','2026-01-01','GENESIS','')"
        )
        connection.commit()

    db.log_activity("BADPREFIX", "NEW", "new event", {})

    # Must not crash and must not claim VALID.
    db.initialize_database()
    result = db.verify_activity_log("BADPREFIX")
    assert result["valid"] is False


def test_tampered_populated_chain_not_rebaselined(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("NOTOUCH")
    db.log_activity("NOTOUCH", "ONE", "original", {})

    with db.get_connection() as connection:
        row_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='NOTOUCH'"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET description='tampered' WHERE activity_id=?",
            (row_id,),
        )
        connection.commit()

    db.initialize_database()
    result = db.verify_activity_log("NOTOUCH")
    assert result["valid"] is False
    assert result["status"] == "HASH_MISMATCH"


def test_concurrent_log_activity_produces_valid_linear_chain(tmp_path, monkeypatch):
    import threading

    isolated_db(tmp_path, monkeypatch)
    save_case("CONCURRENT")

    errors = []

    def writer(worker_id):
        try:
            for step in range(5):
                db.log_activity(
                    "CONCURRENT",
                    "CONCURRENT_EVENT",
                    f"worker {worker_id} step {step}",
                    {"worker": worker_id, "step": step},
                )
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    result = db.verify_activity_log("CONCURRENT")
    assert result["valid"] is True
    assert result["status"] == "VALID"
    assert result["total_events"] == 20

    with db.get_connection() as connection:
        prev_hashes = [
            row["previous_hash"]
            for row in connection.execute(
                "SELECT previous_hash FROM activity_logs WHERE case_id='CONCURRENT'"
            )
        ]
    assert len(prev_hashes) == len(set(prev_hashes))


def test_verify_activity_log_handles_sqlite_error(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)

    def broken_connection():
        raise sqlite3.OperationalError("simulated failure")

    monkeypatch.setattr(db, "get_connection", broken_connection)
    result = db.verify_activity_log("ANY-CASE")
    assert result["valid"] is False
    assert result["status"] == "VERIFICATION_ERROR"


def test_verify_checks_all_events_beyond_display_limit(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("MANY")
    for idx in range(505):
        db.log_activity("MANY", "BULK", f"event {idx}", {"i": idx})

    # Default get_activity_logs limit is 500, verify_activity_log checks all 505.
    assert len(db.get_activity_logs("MANY")) == 500
    valid_result = db.verify_activity_log("MANY")
    assert valid_result["valid"] is True
    assert valid_result["total_events"] == 505
    assert valid_result["checked_events"] == 505

    # Tamper with event #1 (outside the 500 most recent events).
    with db.get_connection() as connection:
        oldest_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='MANY' "
            "ORDER BY activity_id ASC LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET description='tampered oldest' WHERE activity_id=?",
            (oldest_id,),
        )
        connection.commit()

    tampered = db.verify_activity_log("MANY")
    assert tampered["valid"] is False
    assert tampered["status"] == "HASH_MISMATCH"
    assert tampered["failed_activity_id"] == oldest_id


def test_pdf_report_generation_includes_audit_verification(tmp_path, monkeypatch):
    from frontend.reports import create_pdf_report

    isolated_db(tmp_path, monkeypatch)
    case = {
        "case_id": "PDF-CASE",
        "title": "PDF Audit <Test> & Review",
        "investigator": "Inspector",
        "category": "Image Evidence",
        "status": "Active",
        "created_at": "2026-12-20T00:00:00+00:00",
        "description": "Testing PDF audit section with <special> & chars.",
    }
    db.save_investigation(case)
    db.log_activity("PDF-CASE", "INVESTIGATION_CREATED", "Created <case> & logged", {"k": "v"})
    activities = db.get_activity_logs("PDF-CASE")

    from pypdf import PdfReader
    import io

    expected_statuses = {
        0: "NOT_VERIFIED",
        1: "VALID",
        2: "HASH_MISMATCH",
    }
    for index, audit_state in enumerate((
        None,
        db.verify_activity_log("PDF-CASE"),
        {
            "valid": False,
            "status": "HASH_MISMATCH",
            "checked_events": 0,
            "total_events": 1,
            "failed_activity_id": 1,
            "message": "Activity record <content> & hash mismatch.",
        },
    )):
        pdf_bytes = create_pdf_report(
            case, [], None, None, None, [], activities, audit_state
        )
        assert pdf_bytes.startswith(b"%PDF")
        assert len(pdf_bytes) > 1000
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert "Forensic Audit Integrity Verification" in text
        assert expected_statuses[index] in text
        assert "tamper-evident, not tamper-proof" in text


def test_chain_fingerprint_detects_changes_beyond_display_limit(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("FP-CASE")
    for idx in range(505):
        db.log_activity("FP-CASE", "BULK", f"event {idx}", {"i": idx})

    before = db.get_activity_chain_fingerprint("FP-CASE")
    with db.get_connection() as connection:
        oldest_id = connection.execute(
            "SELECT activity_id FROM activity_logs WHERE case_id='FP-CASE' "
            "ORDER BY activity_id ASC LIMIT 1"
        ).fetchone()["activity_id"]
        connection.execute(
            "UPDATE activity_logs SET description='changed old' WHERE activity_id=?",
            (oldest_id,),
        )
        connection.commit()

    after = db.get_activity_chain_fingerprint("FP-CASE")
    assert before != after

    # Also detect checkpoint metadata change alone.
    with db.get_connection() as connection:
        connection.execute(
            "UPDATE activity_chain_metadata SET last_event_hash='fake' WHERE case_id='FP-CASE'"
        )
        connection.commit()
    after_meta = db.get_activity_chain_fingerprint("FP-CASE")
    assert after != after_meta


def test_signed_checkpoint_export_and_verification(tmp_path, monkeypatch):
    isolated_db(tmp_path, monkeypatch)
    save_case("CP-CASE")
    save_case("OTHER-CASE")
    key = "test-external-secret-key"

    # Cannot sign an empty chain.
    try:
        db.build_signed_checkpoint("CP-CASE", key)
        assert False, "Expected ValueError for empty chain"
    except ValueError:
        pass

    db.log_activity("CP-CASE", "ONE", "first", {"n": 1})
    db.log_activity("CP-CASE", "TWO", "second", {"n": 2})

    manifest = db.build_signed_checkpoint("CP-CASE", key)
    exact = db.verify_signed_checkpoint("CP-CASE", manifest, key)
    assert exact["valid"] is True
    assert exact["status"] == "VALID"
    assert exact["new_events_since_checkpoint"] == 0

    # Wrong signing key.
    wrong_key = db.verify_signed_checkpoint("CP-CASE", manifest, "wrong-key")
    assert wrong_key["valid"] is False
    assert wrong_key["status"] == "SIGNATURE_INVALID"

    # Tampered manifest payload.
    bad_manifest = {
        "checkpoint": {**manifest["checkpoint"], "total_events": 999},
        "signature": manifest["signature"],
    }
    tampered_manifest = db.verify_signed_checkpoint("CP-CASE", bad_manifest, key)
    assert tampered_manifest["valid"] is False
    assert tampered_manifest["status"] == "SIGNATURE_INVALID"

    # Case mismatch.
    wrong_case = db.verify_signed_checkpoint("OTHER-CASE", manifest, key)
    assert wrong_case["valid"] is False
    assert wrong_case["status"] == "INVALID_INPUT"

    # Appending valid new events after checkpoint stays valid with note.
    db.log_activity("CP-CASE", "THREE", "third", {"n": 3})
    appended = db.verify_signed_checkpoint("CP-CASE", manifest, key)
    assert appended["valid"] is True
    assert appended["status"] == "VALID_WITH_NEW_EVENTS"
    assert appended["new_events_since_checkpoint"] == 1

    # Simulated full DB rewrite (attacker recomputes entire chain + checkpoint).
    with db.get_connection() as connection:
        connection.execute("DELETE FROM activity_logs WHERE case_id='CP-CASE'")
        connection.execute("DELETE FROM activity_chain_metadata WHERE case_id='CP-CASE'")
        connection.commit()
    db.log_activity("CP-CASE", "ONE", "rewritten first", {"n": 1})
    db.log_activity("CP-CASE", "TWO", "rewritten second", {"n": 2})
    db.log_activity("CP-CASE", "THREE", "rewritten third", {"n": 3})
    assert db.verify_activity_log("CP-CASE")["status"] == "VALID"

    rewrite_check = db.verify_signed_checkpoint("CP-CASE", manifest, key)
    assert rewrite_check["valid"] is False
    assert rewrite_check["status"] == "CHECKPOINT_MISMATCH"


def test_streamlit_pages_load_live_sqlite_data(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    isolated_db(tmp_path, monkeypatch)
    save_case("UI-LIVE")
    db.save_evidence_record({
        "upload_id": "EV-1",
        "case_id": "UI-LIVE",
        "filename": "photo.jpg",
        "extension": ".jpg",
        "size": 2048,
        "sha256": "a" * 64,
        "storage_path": "missing.jpg",
    })
    db.save_analysis_run(
        "UI-LIVE",
        "duplicate",
        {
            "hash_rows": [{"filename": "photo.jpg", "size_bytes": 2048, "sha256": "a" * 64}],
            "duplicate_groups": {},
            "total_files": 1,
            "duplicate_file_count": 0,
        },
    )
    db.log_activity("UI-LIVE", "INVESTIGATION_CREATED", "Created UI-LIVE", {"case_id": "UI-LIVE"})

    at = AppTest.from_file(db.PROJECT_ROOT / "app.py")
    at.run()
    assert not at.exception

    for page in ("Analytics", "Integrity Verification", "Reports", "Dashboard"):
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, f"Exception on {page}: {at.exception}"

    # Verify activity log and confirm cache invalidation on direct DB edit.
    at.sidebar.radio[0].set_value("Reports").run()
    verify_btn = [b for b in at.button if b.label == "Verify Activity Log"][0]
    verify_btn.click().run()
    assert any("VALID" in s.value for s in at.success)

    with db.get_connection() as connection:
        connection.execute(
            "UPDATE activity_logs SET description='edited' WHERE case_id='UI-LIVE'"
        )
        connection.commit()
    at.run()
    assert not any("VALID" in s.value for s in at.success)
