import sqlite3
import json
from pathlib import Path


DATABASE_PATH = Path(__file__).resolve().parent / "evidence_eye.db"


def get_connection():
    """Create a connection to the SQLite database."""

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    return connection


def initialize_database():
    """Create the investigations table if it doesn't exist."""

    connection = get_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS investigations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_name TEXT NOT NULL,
            analysis_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            total_files INTEGER NOT NULL,
            valid_files INTEGER NOT NULL,
            results_json TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()


def save_investigation(case_name, analysis_results):
    """Save an investigation and its analysis results."""

    connection = get_connection()

    cursor = connection.execute(
        """
        INSERT INTO investigations (
            case_name,
            total_files,
            valid_files,
            results_json
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            case_name,
            analysis_results["total_files"],
            analysis_results["valid_files"],
            json.dumps(analysis_results)
        )
    )

    investigation_id = cursor.lastrowid

    connection.commit()
    connection.close()

    return investigation_id


def get_all_investigations():
    """Retrieve all saved investigations."""

    connection = get_connection()

    rows = connection.execute(
        """
        SELECT id, case_name, analysis_date,
               total_files, valid_files
        FROM investigations
        ORDER BY id DESC
        """
    ).fetchall()

    connection.close()

    return [dict(row) for row in rows]


def get_investigation_by_id(investigation_id):
    """Retrieve one investigation with its complete results."""

    connection = get_connection()

    row = connection.execute(
        """
        SELECT * FROM investigations
        WHERE id = ?
        """,
        (investigation_id,)
    ).fetchone()

    connection.close()

    if row is None:
        return None

    investigation = dict(row)
    investigation["results"] = json.loads(
        investigation.pop("results_json")
    )

    return investigation