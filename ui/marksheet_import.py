"""
Marksheet import: upload -> read -> REVIEW AND CORRECT -> save.
Used by Academic Onboarding and by Settings > Marksheets (upload more).
Nothing is saved until the student presses the final Save button.
"""

import pandas as pd
import streamlit as st

from services import academic_service, marksheet_storage_service as storage
from ui.components import handle_errors
from utils import academic_calc as calc
from utils.helpers import to_float
from utils.marksheet_parser import parse_marksheet, result_to_json

COLUMNS = ["subject_code", "subject_name", "credits", "internal_marks",
           "external_marks", "total_marks", "maximum_marks", "result_status",
           "grade", "grade_points"]
NUMERIC = ["credits", "internal_marks", "external_marks", "total_marks",
           "maximum_marks", "grade_points"]


def _frame(rows):
    df = pd.DataFrame(rows, columns=COLUMNS)
    for column in NUMERIC:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    for column in ("subject_code", "subject_name", "result_status", "grade"):
        df[column] = df[column].astype("object")
    return df


def _records(df):
    """DataFrame -> list of dicts with blanks as None (NOT zero)."""
    records = []
    for row in df.to_dict(orient="records"):
        clean = {}
        for key, value in row.items():
            if value is None or (isinstance(value, float) and pd.isna(value)):
                clean[key] = None
            elif isinstance(value, str) and not value.strip():
                clean[key] = None
            else:
                clean[key] = value
        if clean.get("subject_code"):
            records.append(clean)
    return records


def _optional_number(label, key, help_text):
    text = st.text_input(label, key=key, help=help_text, placeholder="optional")
    if not text.strip():
        return None
    value = to_float(text)
    if value is None:
        raise ValueError(f"{label} must be a number.")
    return value


def marksheet_import_flow(prefix, user_id, student_id, profile):
    """Draw the whole import flow. Returns True once records have been saved."""
    parsed_key = f"{prefix}_parsed"

    uploads = st.file_uploader(
        "Upload one or more marksheets (PDF, PNG or JPG, up to 10 MB each)",
        type=["pdf", "png", "jpg", "jpeg"], accept_multiple_files=True,
        key=f"{prefix}_uploader")

    if uploads and st.button("Read marksheets", key=f"{prefix}_read",
                             use_container_width=True):
        with handle_errors():
            items = []
            existing = {}
            try:
                for row in storage.list_marksheets(user_id):
                    sha = (row.get("reviewed_student_data") or {}).get("sha256")
                    if sha:
                        existing[sha] = row
            except Exception:  # noqa: BLE001 - duplicate check is a convenience
                pass
            with st.spinner("Reading your marksheets..."):
                for upload in uploads:
                    data = upload.getvalue()
                    storage.validate_file(upload.name, data)
                    sha = storage.file_hash(data)
                    items.append({
                        "name": upload.name, "bytes": data, "sha": sha,
                        "result": parse_marksheet(upload.name, data),
                        "already": existing.get(sha),
                    })
            st.session_state[parsed_key] = items

    items = st.session_state.get(parsed_key) or []
    if not items:
        st.info("Upload your marksheets and press **Read marksheets**. "
                "You can correct everything before it is saved.")
        return False

    st.subheader("Review and correct")
    st.caption("Check every value against your marksheet. Leave a mark blank if it "
               "is not printed (blank is NOT treated as a failure).")

    reviews = []
    with handle_errors():
        for index, item in enumerate(items):
            result = item["result"]
            box = st.expander(f"📄 {item['name']}", expanded=True)
            with box:
                if item["already"]:
                    st.warning("This exact file was already uploaded before. "
                               "Untick the box below to skip it.")
                for warning in result.get("warnings", []):
                    st.caption(f"⚠️ {warning}")
                include = st.checkbox("Save this marksheet", value=not item["already"],
                                      key=f"{prefix}_inc_{index}")

                found_usn = (result["student"].get("usn") or "").upper()
                profile_usn = (profile.get("usn") or "").upper()
                if found_usn and profile_usn and found_usn != profile_usn:
                    st.error(f"USN on the marksheet ({found_usn}) is different from "
                             f"your profile USN ({profile_usn}). Make sure this is "
                             "your own marksheet.")

                c1, c2, c3 = st.columns(3)
                semester = c1.selectbox(
                    "Semester", list(range(1, 9)),
                    index=(result.get("semester") or min(index + 1, 8)) - 1,
                    key=f"{prefix}_sem_{index}")
                session = c2.text_input("Exam session", value=result.get("exam_session") or "",
                                        placeholder="e.g. June 2024", key=f"{prefix}_ses_{index}")
                exam_type = c3.selectbox("Exam type", academic_service.EXAM_TYPES,
                                         key=f"{prefix}_type_{index}")
                c4, c5 = st.columns(2)
                with c4:
                    sgpa_text = st.text_input(
                        "SGPA printed on marksheet", key=f"{prefix}_sgpa_{index}",
                        value="" if result.get("sgpa") is None else str(result["sgpa"]),
                        placeholder="optional")
                with c5:
                    credits_text = st.text_input(
                        "Total credits of the semester", key=f"{prefix}_cred_{index}",
                        placeholder="optional")

                edited = st.data_editor(
                    _frame(result.get("subjects") or []), num_rows="dynamic",
                    use_container_width=True, key=f"{prefix}_ed_{index}_{item['sha'][:8]}",
                    column_config={
                        "subject_code": st.column_config.TextColumn("Code", required=True),
                        "subject_name": st.column_config.TextColumn("Subject name"),
                        "credits": st.column_config.NumberColumn("Credits", min_value=0, max_value=30),
                        "internal_marks": st.column_config.NumberColumn("Internal", min_value=0),
                        "external_marks": st.column_config.NumberColumn("External", min_value=0),
                        "total_marks": st.column_config.NumberColumn("Total", min_value=0),
                        "maximum_marks": st.column_config.NumberColumn("Max", min_value=1),
                        "result_status": st.column_config.SelectboxColumn(
                            "Result", options=calc.ATTEMPT_STATUSES, required=True,
                            default=calc.NOT_AVAILABLE),
                        "grade": st.column_config.TextColumn("Grade"),
                        "grade_points": st.column_config.NumberColumn("Grade pts", min_value=0, max_value=10),
                    })
                reviews.append({
                    "include": include, "item": item, "semester": semester,
                    "exam_session": session, "exam_type": exam_type,
                    "sgpa_text": sgpa_text, "credits_text": credits_text,
                    "subjects": _records(edited),
                })

    st.info("The original files are stored privately in your own Supabase folder. "
            "Earlier exam attempts are never overwritten.")

    if st.button("Save academic records", key=f"{prefix}_save", type="primary",
                 use_container_width=True):
        with handle_errors():
            chosen = [r for r in reviews if r["include"]]
            if not chosen:
                raise ValueError("Tick at least one marksheet to save.")

            # Check everything BEFORE saving anything.
            for review in chosen:
                name = review["item"]["name"]
                if not review["exam_session"].strip():
                    raise ValueError(f"{name}: enter the exam session.")
                if not review["subjects"]:
                    raise ValueError(f"{name}: add at least one subject row.")
                review["sgpa"] = to_float(review["sgpa_text"])
                review["total_credits"] = to_float(review["credits_text"])
                if review["sgpa_text"].strip() and review["sgpa"] is None:
                    raise ValueError(f"{name}: SGPA must be a number.")
                if review["sgpa"] is not None and not 0 <= review["sgpa"] <= 10:
                    raise ValueError(f"{name}: SGPA must be between 0 and 10.")

            totals = {"saved": 0, "duplicates": 0, "revised": 0}
            notes = []
            for review in chosen:
                item = review["item"]
                upload_row = storage.save_marksheet(
                    user_id, student_id, item["name"], item["bytes"],
                    semester_number=review["semester"],
                    exam_session=review["exam_session"].strip(),
                    extraction_method=item["result"].get("method"),
                    reviewed_data={
                        "student": item["result"].get("student"),
                        "printed_sgpa": review["sgpa"],
                        "printed_cgpa": item["result"].get("cgpa"),
                        "exam_type": review["exam_type"],
                        "reviewed_subjects": review["subjects"],
                        "extraction": result_to_json(item["result"]).get("warnings"),
                    })
                try:
                    report = academic_service.save_reviewed_marksheet(
                        student_id,
                        {"semester": review["semester"],
                         "exam_session": review["exam_session"],
                         "exam_type": review["exam_type"],
                         "sgpa": review["sgpa"],
                         "total_credits": review["total_credits"],
                         "subjects": review["subjects"]},
                        marksheet_upload_id=upload_row["id"])
                except Exception:
                    try:
                        storage.delete_marksheet(user_id, upload_row["id"])
                    except Exception:  # noqa: BLE001
                        pass
                    raise
                for key in totals:
                    totals[key] += report[key]
                notes.extend(report["skipped"])

            st.session_state.pop(parsed_key, None)
            st.session_state[f"{prefix}_done"] = (totals, notes)
            st.rerun()
    return False


def show_last_result(prefix):
    """Show the summary of the previous save (after the rerun). True if shown."""
    done = st.session_state.pop(f"{prefix}_done", None)
    if not done:
        return False
    totals, notes = done
    st.success(f"Saved {totals['saved']} exam attempt(s). "
               f"{totals['duplicates']} duplicate(s) skipped. "
               f"{totals['revised']} saved as revised attempt(s).")
    for note_text in notes:
        st.warning(note_text)
    return True
