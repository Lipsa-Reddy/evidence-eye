# EVIDENCE EYE
**Digital forensic evidence analysis workspace**
HackDay 2.0 | Problem Statement **FOR05: Evidence Duplicate and Near-Duplicate Detector**

## Problem
Investigators often receive the same evidence under different file names,
resolutions and compression settings. It is hard to tell which files are
exact copies, which are edited versions, and whether the evidence was
tampered with while being handled.

## Solution
EVIDENCE EYE analyses a batch of files and shows, in one dashboard, which
are exact copies, which are visually similar, and which look suspicious.
Every action is recorded in a tamper-evident chain of custody.

## Features
- **Exact duplicate detection** using SHA-256 hashes
- **Near-duplicate image detection** using perceptual hashing, with similarity scores
- **Risk score (0-100)** for every file, with explained forensic flags:
  - file extension that does not match the real file content
  - image edited with editing software (EXIF)
  - capture date later than the file modified time
  - GPS data present
- **Image forensics:** difference heatmaps and Error Level Analysis (ELA)
- **Chain of custody:** hash-linked audit log; editing any entry turns the chain BROKEN
- **File integrity verification** against the stored hash
- **Exports:** PDF report, JSON report, CSV results
- **Investigation history** and one-click demo data

## Screenshots
| Workspace | Results overview |
|---|---|
| ![Workspace](screenshots/workspace.png) | ![Overview](screenshots/overview.png) |

| ELA heatmap | Chain of custody |
|---|---|
| ![ELA](screenshots/ela.png) | ![Custody](screenshots/custody.png) |

## How it works
```
Upload files
    |
    v
Backend analysis ---> SHA-256 + perceptual hashes
    |
    v
Forensic checks ----> EXIF, file-type, ELA, risk score
    |
    v
SQLite ----> investigations + hash-linked custody log
    |
    v
Streamlit dashboard ----> tabs, charts, PDF/JSON/CSV export
```
Tech: Python, Streamlit, SQLite, Pillow, pandas, ReportLab.

## How to run
```bash
git clone https://github.com/Lipsa-Reddy/evidence-eye.git
cd evidence-eye
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Open http://localhost:8501 and click **Run Demo Data**, or upload your
own synthetic files.

## Limitations
- Similarity scores and risk scores are **candidate signals, not proof** of
  identical origin or authenticity. The tool assists human investigators.
- Currently compares files within one investigation.

## Future scope
Evidence registry across cases, "likely original" estimate, evidence graph,
ZIP upload, role-based access.

## Data note
All data is synthetic. No real evidence or personal data is used.
