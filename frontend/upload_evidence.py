
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import uuid

import streamlit as st
from PIL import Image, UnidentifiedImageError

from backend.file_validation import (
    IMAGE_EXTENSIONS,
    validate_file as backend_validate_file,
)
from backend.metadata import extract_file_metadata
from database.database import (
    DATA_DIR,
    get_evidence_records,
    save_evidence_record,
    log_activity,
)


MAX_FILE_SIZE_MB = 100

ALLOWED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff",
    ".pdf", ".txt", ".csv", ".json", ".xml",
    ".doc", ".docx", ".xls", ".xlsx",
    ".zip", ".mp3", ".wav", ".mp4", ".mov", ".eml",
}

EVIDENCE_STORAGE_DIR = DATA_DIR / "evidence"


def format_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.1f} KB"
    if size_bytes < 1024 ** 3:
        return f"{size_bytes / (1024 ** 2):.2f} MB"
    return f"{size_bytes / (1024 ** 3):.2f} GB"


def validate_file(uploaded_file):
    """Validate the filename, extension, size, and image integrity."""

    filename = Path(uploaded_file.name).name
    extension = Path(filename).suffix.lower()

    if not filename or filename in {".", ".."}:
        return False, "Invalid filename."

    if extension not in ALLOWED_EXTENSIONS:
        return False, f"Unsupported file type: {extension or 'no extension'}"

    if uploaded_file.size == 0:
        return False, "File is empty."

    if uploaded_file.size > MAX_FILE_SIZE_MB * 1024 * 1024:
        return False, f"File exceeds the {MAX_FILE_SIZE_MB} MB limit."

    # Validate actual image structure using backend.file_validation.
    if extension in IMAGE_EXTENSIONS:
        with TemporaryDirectory(prefix="evidence_eye_val_") as temp_dir:
            temp_file = Path(temp_dir) / filename
            temp_file.write_bytes(uploaded_file.getvalue())
            result = backend_validate_file(temp_file)
            if not result["valid"]:
                return False, "; ".join(result["errors"])

    return True, "File passed upload validation."


def calculate_sha256(content):
    """Calculate SHA-256 directly from uploaded bytes."""
    return hashlib.sha256(content).hexdigest()


def get_case_storage_directory(case_id):
    """
    Generate a safe directory name from the case ID.
    The original case ID is never used as a filesystem path.
    """
    case_folder = hashlib.sha256(
        case_id.encode("utf-8")
    ).hexdigest()[:24]

    return EVIDENCE_STORAGE_DIR / case_folder


def resolve_storage_path(relative_path):
    """Resolve a database storage path safely inside DATA_DIR."""

    root = Path(DATA_DIR).resolve()
    target = (root / relative_path).resolve()

    if not target.is_relative_to(root):
        raise ValueError("Invalid evidence storage path.")

    return target


def load_persisted_evidence():
    """Load saved evidence records and their file contents."""

    loaded_records = []

    cases = st.session_state.get("investigations", [])

    for case in cases:
        case_id = case["case_id"]

        records = get_evidence_records(case_id)

        for record in records:
            try:
                storage_path = record.get("storage_path")

                if not storage_path:
                    continue

                file_path = resolve_storage_path(storage_path)

                if not file_path.is_file():
                    record["content"] = None
                    record["analysis_status"] = "File Missing"
                else:
                    record["content"] = file_path.read_bytes()

                record["size"] = record["size_bytes"]

                loaded_records.append(record)

            except (OSError, ValueError) as error:
                st.warning(
                    f"Could not load {record['filename']}: {error}"
                )

    return loaded_records


def save_uploaded_evidence(case_id, uploaded_file):
    """Save original file bytes to disk and metadata to SQLite."""

    content = uploaded_file.getvalue()

    filename = Path(uploaded_file.name).name
    extension = Path(filename).suffix.lower()

    upload_id = uuid.uuid4().hex

    sha256_hash = calculate_sha256(content)

    case_directory = get_case_storage_directory(case_id)
    case_directory.mkdir(parents=True, exist_ok=True)

    # The generated filename prevents unsafe paths and collisions.
    stored_filename = f"{upload_id}{extension}"

    file_path = case_directory / stored_filename

    relative_path = (
        file_path.relative_to(DATA_DIR).as_posix()
    )

    record = {
        "upload_id": upload_id,
        "case_id": case_id,
        "filename": filename,
        "extension": extension,
        "size": len(content),
        "sha256": sha256_hash,
        "storage_path": relative_path,
        "uploaded_at": datetime.now().strftime(
            "%d %b %Y, %I:%M %p"
        ),
        "analysis_status": "Pending",
    }

    try:
        # Preserve the original uploaded bytes.
        with open(file_path, "xb") as evidence_file:
            evidence_file.write(content)

        # Confirm SHA-256 and metadata via backend.metadata without exposing server path.
        extracted_metadata = extract_file_metadata(file_path)
        record["sha256"] = extracted_metadata["sha256"]
        record["size"] = extracted_metadata["file_size_bytes"]
        sha256_hash = extracted_metadata["sha256"]

        # Save metadata only after the file is safely written.
        save_evidence_record(record)

    except Exception:
        # Avoid leaving an unregistered file behind.
        if file_path.exists():
            file_path.unlink()

        raise

    # Record successful evidence registration.
    log_activity(
        case_id,
        "EVIDENCE_UPLOADED",
        f"Evidence file '{filename}' was uploaded.",
        {
            "case_id": case_id,
            "upload_id": upload_id,
            "filename": filename,
            "extension": extension,
            "size_bytes": len(content),
            "sha256": sha256_hash,
        },
    )

    # Add bytes to the session record for existing analysis functions.
    record["content"] = content

    return record


def render_upload_evidence():
    """Render the persistent evidence upload interface."""

    if "investigations" not in st.session_state:
        st.session_state.investigations = []

    # Load evidence from disk only once per Streamlit session.
    if "evidence_uploads" not in st.session_state:
        st.session_state.evidence_uploads = load_persisted_evidence()

    if "upload_widget_version" not in st.session_state:
        st.session_state.upload_widget_version = 0

    st.markdown(
        """
        <style>
        .upload-intro {
            color: #94a3b8;
            margin-top: -10px;
            margin-bottom: 22px;
        }
        .upload-panel {
            background: #151f32;
            border: 1px solid #29364b;
            border-radius: 12px;
            padding: 18px;
            margin-bottom: 14px;
        }
        .upload-label {
            color: #94a3b8;
            font-size: 13px;
        }
        .upload-value {
            color: #f8fafc;
            font-size: 24px;
            font-weight: 700;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.title("Upload Evidence")

    st.markdown(
        '<p class="upload-intro">'
        "Add digital files to an investigation for forensic examination."
        "</p>",
        unsafe_allow_html=True,
    )

    cases = st.session_state.investigations
    uploads = st.session_state.evidence_uploads

    total_size = sum(
        item.get("size", 0) for item in uploads
    )

    metric1, metric2, metric3 = st.columns(3)

    with metric1:
        st.metric("Uploaded Files", len(uploads))

    with metric2:
        st.metric("Total Upload Size", format_size(total_size))

    with metric3:
        st.metric("Supported Formats", len(ALLOWED_EXTENSIONS))

    st.divider()
    st.subheader("1. Select Investigation")

    if not cases:
        st.warning(
            "No investigation is available. Create an investigation "
            "before uploading evidence."
        )

        st.button(
            "Go to New Investigation",
            type="primary",
            on_click=lambda: st.session_state.update(
                {"current_page": "New Investigation"}
            ),
        )
        return

    case_options = {
        f"{case['case_id']} — {case['title']}": case["case_id"]
        for case in cases
    }

    labels = list(case_options.keys())

    selected_case_id_default = st.session_state.get(
        "selected_case_id"
    )

    default_index = 0

    for index, label in enumerate(labels):
        if case_options[label] == selected_case_id_default:
            default_index = index
            break

    selected_case_label = st.selectbox(
        "Choose the investigation for these files",
        labels,
        index=default_index,
    )

    selected_case_id = case_options[selected_case_label]

    st.session_state.selected_case_id = selected_case_id

    st.divider()
    st.subheader("2. Choose Evidence Files")

    st.caption(
        f"Maximum size: {MAX_FILE_SIZE_MB} MB per file. "
        "Multiple files can be selected together."
    )

    uploaded_files = st.file_uploader(
        "Select files from your computer",
        type=sorted(
            ext.lstrip(".") for ext in ALLOWED_EXTENSIONS
        ),
        accept_multiple_files=True,
        key=f"evidence_uploader_{st.session_state.upload_widget_version}",
    )

    if uploaded_files:
        st.markdown("#### Selected files")

        valid_files = []
        invalid_files = []

        for uploaded_file in uploaded_files:
            valid, message = validate_file(uploaded_file)

            if valid:
                valid_files.append(uploaded_file)
            else:
                invalid_files.append(
                    (uploaded_file.name, message)
                )

        for uploaded_file in valid_files:
            extension = Path(uploaded_file.name).suffix.lower()

            with st.container(border=True):
                col1, col2 = st.columns([3, 1])

                with col1:
                    st.write(f"**{uploaded_file.name}**")
                    st.caption(
                        f"{extension.upper()} · "
                        f"{format_size(uploaded_file.size)}"
                    )

                with col2:
                    st.success("Valid")

                if extension in IMAGE_EXTENSIONS:
                    try:
                        image = Image.open(
                            BytesIO(uploaded_file.getvalue())
                        )

                        st.image(
                            image,
                            caption=uploaded_file.name,
                            width=300,
                        )

                    except (UnidentifiedImageError, OSError):
                        st.warning(
                            "The file extension is supported, but "
                            "the image could not be previewed."
                        )

        for filename, message in invalid_files:
            st.error(f"{filename}: {message}")

        st.caption(
            f"{len(valid_files)} valid file(s), "
            f"{len(invalid_files)} rejected file(s)."
        )

        if st.button(
            "Add Valid Files to Investigation",
            type="primary",
            width="stretch",
            disabled=not valid_files,
        ):
            added_count = 0
            failed_count = 0

            for uploaded_file in valid_files:
                try:
                    record = save_uploaded_evidence(
                        selected_case_id,
                        uploaded_file,
                    )

                    uploads.append(record)
                    added_count += 1

                except Exception as error:
                    failed_count += 1
                    st.error(
                        f"Could not save {uploaded_file.name}: {error}"
                    )

            st.session_state.evidence_uploads = uploads
            st.session_state.upload_widget_version += 1

            if added_count:
                st.success(
                    f"{added_count} file(s) permanently saved "
                    f"to {selected_case_id}."
                )

            if failed_count:
                st.warning(
                    f"{failed_count} file(s) could not be saved."
                )

            st.rerun()

    st.divider()
    st.subheader("3. Evidence Register")

    case_uploads = [
        item for item in uploads
        if item["case_id"] == selected_case_id
    ]

    if not case_uploads:
        st.info(
            "No files have been added to this investigation yet."
        )

    else:
        for item in case_uploads:
            with st.container(border=True):
                col1, col2 = st.columns([3, 1])

                with col1:
                    st.markdown(f"**{item['filename']}**")

                    st.caption(
                        f"{format_size(item['size'])} · "
                        f"Uploaded {item['uploaded_at']}"
                    )

                    st.caption(
                        f"Analysis status: {item['analysis_status']}"
                    )

                    if item.get("sha256"):
                        st.caption(
                            f"SHA-256: `{item['sha256']}`"
                        )

                with col2:
                    content = item.get("content")

                    if content is not None:
                        st.download_button(
                            "Download",
                            data=content,
                            file_name=item["filename"],
                            key=f"download_{item['upload_id']}",
                            width="stretch",
                        )
                    else:
                        st.error("File unavailable")

        st.success(
            "Evidence metadata is stored in SQLite and original "
            "file contents are stored on disk."
        )
