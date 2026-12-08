"""
Original marksheet files (Supabase Storage bucket + table academic_marksheet_uploads).

Files live at   elevora-marksheets / <auth user id> / <random>.<ext>
The first folder is the user's auth id, which is what the storage policy in
sql/01_elevora_migration.sql checks, so nobody can open someone else's file.
"""

import hashlib
import os
import uuid

import config
from services.db import DatabaseError, client, fetch, friendly_error, table, write, write_one

ALLOWED_EXTENSIONS = {".pdf": "application/pdf", ".png": "image/png",
                      ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}

RESUME_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def validate_file(file_name, file_bytes, allowed=None):
    allowed = allowed or ALLOWED_EXTENSIONS
    extension = os.path.splitext(file_name or "")[1].lower()
    if extension not in allowed:
        names = ", ".join(e.strip(".").upper() for e in allowed)
        raise ValueError(f"Unsupported file. Upload one of: {names}.")
    if not file_bytes:
        raise ValueError(f"{file_name} is empty.")
    if len(file_bytes) > config.MAX_UPLOAD_BYTES:
        raise ValueError(f"{file_name} is larger than 10 MB.")
    return extension


def file_hash(file_bytes):
    return hashlib.sha256(file_bytes).hexdigest()


def upload_file(bucket, user_id, file_name, file_bytes, mime_type=None,
                prefix="", allowed=None):
    """Upload bytes to <bucket>/<user_id>/<prefix><uuid><ext>. Returns the path."""
    allowed = allowed or ALLOWED_EXTENSIONS
    extension = validate_file(file_name, file_bytes, allowed)
    mime_type = mime_type or allowed[extension]
    path = f"{user_id}/{prefix}{uuid.uuid4().hex}{extension}"
    try:
        client().storage.from_(bucket).upload(
            path=path, file=file_bytes,
            file_options={"content-type": mime_type, "upsert": "false"})
    except Exception as error:  # noqa: BLE001
        raise DatabaseError(f"Could not upload {file_name}: {friendly_error(error)}") from error
    return path


def download_file(bucket, path):
    try:
        return client().storage.from_(bucket).download(path)
    except Exception as error:  # noqa: BLE001
        raise DatabaseError(f"Could not download the file: {friendly_error(error)}") from error


def remove_file(bucket, path):
    try:
        client().storage.from_(bucket).remove([path])
    except Exception as error:  # noqa: BLE001
        raise DatabaseError(f"Could not delete the file: {friendly_error(error)}") from error


# --------------------------------------------------
# MARKSHEET RECORDS
# --------------------------------------------------

def list_marksheets(user_id):
    return fetch(
        table("academic_marksheet_uploads").select("*")
        .eq("user_id", str(user_id)).order("created_at", desc=True),
        "load your marksheets")


def find_by_hash(user_id, sha256):
    for row in list_marksheets(user_id):
        data = row.get("reviewed_student_data") or {}
        if isinstance(data, dict) and data.get("sha256") == sha256:
            return row
    return None


def save_marksheet(user_id, student_id, file_name, file_bytes,
                   semester_number=None, exam_session=None,
                   extraction_method=None, reviewed_data=None):
    """Upload the original file and record it. Returns the new database row."""
    extension = validate_file(file_name, file_bytes)
    sha = file_hash(file_bytes)
    path = upload_file(config.MARKSHEET_BUCKET, user_id, file_name, file_bytes)

    payload = {
        "user_id": str(user_id),
        "student_id": str(student_id),
        "source_file_name": file_name,
        "storage_path": path,
        "mime_type": ALLOWED_EXTENSIONS[extension],
        "file_size_bytes": len(file_bytes),
        "semester_number": semester_number,
        "exam_session": exam_session or None,
        "extraction_method": extraction_method,
        "reviewed_student_data": {**(reviewed_data or {}), "sha256": sha},
    }
    try:
        return write_one(table("academic_marksheet_uploads").insert(payload),
                         "record the marksheet")
    except DatabaseError:
        try:  # do not leave an orphan file behind
            remove_file(config.MARKSHEET_BUCKET, path)
        except DatabaseError:
            pass
        raise


def delete_marksheet(user_id, marksheet_id):
    """
    Delete the stored file and its record.
    Saved exam attempts are KEPT; only their link to the file is cleared.
    """
    rows = fetch(
        table("academic_marksheet_uploads").select("*")
        .eq("id", str(marksheet_id)).eq("user_id", str(user_id)).limit(1),
        "find the marksheet")
    if not rows:
        raise DatabaseError("Marksheet not found.")
    record = rows[0]

    write(table("academic_exam_attempts").update({"marksheet_upload_id": None})
          .eq("marksheet_upload_id", str(marksheet_id)),
          "unlink saved marks from the marksheet", expect_rows=False)
    remove_file(config.MARKSHEET_BUCKET, record["storage_path"])
    write(table("academic_marksheet_uploads").delete()
          .eq("id", str(marksheet_id)).eq("user_id", str(user_id)),
          "delete the marksheet record")
    return True


def download_marksheet(record):
    return download_file(config.MARKSHEET_BUCKET, record["storage_path"])
