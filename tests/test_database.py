import json
import pytest

import database.database as db


@pytest.fixture
def test_database(tmp_path, monkeypatch):

    test_db_path = tmp_path / "test_evidence_eye.db"

    monkeypatch.setattr(db, "DATABASE_PATH", test_db_path)

    db.initialize_database()

    return test_db_path


def sample_analysis():

    return {
        "total_files": 5,
        "valid_files": 4,
        "rejected_files": [
            {
                "file_path": "empty.txt",
                "errors": ["File is empty."]
            }
        ],
        "exact_duplicates": {},
        "metadata": [],
        "integrity_records": [],
        "image_analysis": {
            "valid_images": 2,
            "near_duplicate_pairs": [],
            "clusters": [],
            "total_clusters": 0
        }
    }


def test_database_initialization(test_database):

    assert test_database.exists()


def test_save_investigation(test_database):

    analysis = sample_analysis()

    investigation_id = db.save_investigation(
        "Test Case",
        analysis
    )

    assert investigation_id == 1


def test_get_all_investigations(test_database):

    db.save_investigation(
        "Case One",
        sample_analysis()
    )

    db.save_investigation(
        "Case Two",
        sample_analysis()
    )

    investigations = db.get_all_investigations()

    assert len(investigations) == 2
    assert investigations[0]["case_name"] == "Case Two"


def test_get_investigation_by_id(test_database):

    analysis = sample_analysis()

    investigation_id = db.save_investigation(
        "Evidence Test",
        analysis
    )

    result = db.get_investigation_by_id(investigation_id)

    assert result["case_name"] == "Evidence Test"
    assert result["total_files"] == 5
    assert result["results"] == analysis


def test_nonexistent_investigation(test_database):

    result = db.get_investigation_by_id(999)

    assert result is None