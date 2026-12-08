"""Internship Agent: separate workspace (profile, resume, opportunities, tracker)."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services import internship_service as svc
from ui import state
from ui.academic_dashboard import _layout
from ui.components import handle_errors, note, page_header
from utils.helpers import list_to_text


def _profile_tab(user_id, student_id):
    profile = svc.get_profile(student_id) or {}
    with st.form("intern_profile"):
        skills = st.text_area("Skills and technologies known (comma separated)",
                              value=list_to_text(profile.get("skills")),
                              placeholder="Python, SQL, Streamlit, React")
        interests = st.text_input("Interests", value=list_to_text(profile.get("interests")))
        c1, c2 = st.columns(2)
        roles = c1.text_input("Preferred roles", value=list_to_text(profile.get("preferred_roles")))
        locs = c2.text_input("Preferred locations",
                             value=list_to_text(profile.get("preferred_locations")))
        c3, c4 = st.columns(2)
        mode = c3.selectbox("Work mode", [""] + svc.WORK_MODES,
                            index=([""] + svc.WORK_MODES).index(profile["work_mode"])
                            if profile.get("work_mode") in svc.WORK_MODES else 0)
        grad = c4.number_input("Graduation year", 2000, 2100,
                               int(profile.get("graduation_year") or 2027))
        portfolio = st.text_input("Portfolio URL", value=profile.get("portfolio_url") or "")
        linkedin = st.text_input("LinkedIn URL", value=profile.get("linkedin_url") or "")
        github = st.text_input("GitHub URL", value=profile.get("github_url") or "")
        submitted = st.form_submit_button("Save internship profile", type="primary")
    if submitted:
        with handle_errors():
            svc.save_profile(student_id, skills, interests, roles, locs, mode,
                             grad, portfolio, linkedin, github)
            st.success("Internship profile saved.")
            st.rerun()

    st.subheader("Resume")
    path = profile.get("resume_url")
    if path:
        st.success("A resume is saved.")
        with handle_errors():
            c1, c2 = st.columns(2)
            c1.download_button("Download resume", svc.download_resume(path),
                               file_name="resume" + path[path.rfind("."):])
            if c2.button("Delete resume"):
                svc.delete_resume(student_id)
                st.rerun()
    upload = st.file_uploader("Upload resume (PDF or DOCX, max 10 MB)",
                              type=["pdf", "docx"], key="resume_up")
    if upload and st.button("Save resume", type="primary"):
        with handle_errors():
            svc.upload_resume(user_id, student_id, upload.name, upload.getvalue())
            st.success("Resume uploaded.")
            st.rerun()


def _opportunity_fields(prefix, e=None):
    e = e or {}
    c1, c2 = st.columns(2)
    title = c1.text_input("Role title", value=e.get("title", ""), key=f"{prefix}_t")
    company = c2.text_input("Company", value=e.get("company", ""), key=f"{prefix}_c")
    c3, c4, c5 = st.columns(3)
    location = c3.text_input("Location", value=e.get("location") or "", key=f"{prefix}_l")
    modes = [""] + svc.WORK_MODES
    mode = c4.selectbox("Work mode", modes,
                        index=modes.index(e["work_mode"]) if e.get("work_mode") in modes else 0,
                        key=f"{prefix}_m")
    itype = c5.text_input("Type", value=e.get("internship_type") or "Internship",
                          key=f"{prefix}_ty")
    skills = st.text_input("Skills required (comma separated)",
                           value=list_to_text(e.get("skills_required")), key=f"{prefix}_s")
    c6, c7 = st.columns(2)
    smin = c6.number_input("Stipend min (₹/month)", 0.0, value=float(e.get("stipend_min") or 0),
                           key=f"{prefix}_smin")
    smax = c7.number_input("Stipend max (₹/month)", 0.0, value=float(e.get("stipend_max") or 0),
                           key=f"{prefix}_smax")
    url = st.text_input("Application URL", value=e.get("application_url") or "", key=f"{prefix}_u")
    deadline = st.date_input("Application deadline", value=None, key=f"{prefix}_d") \
        if not e.get("deadline") else st.date_input(
            "Application deadline", value=pd.to_datetime(e["deadline"]).date(), key=f"{prefix}_d")
    desc = st.text_area("Description", value=e.get("description") or "", key=f"{prefix}_desc")
    return dict(title=title, company=company, description=desc, location=location,
                work_mode=mode, internship_type=itype, skills_required=skills,
                stipend_min=smin or None, stipend_max=smax or None,
                application_url=url, deadline=deadline)


def _opportunities_tab(user_id, student_id):
    note("Opportunities here are typed in by you. ELEVORA does not fetch or scrape "
         "live listings.")
    opportunities = svc.list_opportunities()
    saved_ids = {a.get("opportunity_id") for a in svc.list_applications(student_id)}

    with st.expander("➕ Add an opportunity"):
        with st.form("add_opp", clear_on_submit=True):
            values = _opportunity_fields("addopp")
            submitted = st.form_submit_button("Save opportunity", type="primary")
        if submitted:
            with handle_errors():
                svc.create_opportunity(user_id, **values)
                st.success("Opportunity added.")
                st.rerun()

    if not opportunities:
        st.info("No opportunities yet.")
        return
    for opp in opportunities:
        mine = str(opp.get("created_by")) == str(user_id)
        with st.expander(f"{opp['title']} — {opp['company']}"
                         f"{'' if mine else '  (shared, read-only)'}"):
            st.write(f"📍 {opp.get('location') or '—'} • {opp.get('work_mode') or '—'} • "
                     f"{opp.get('internship_type') or '—'}")
            if opp.get("skills_required"):
                st.write("Skills: " + list_to_text(opp["skills_required"]))
            if opp.get("stipend_min") or opp.get("stipend_max"):
                st.write(f"Stipend: ₹{opp.get('stipend_min') or '?'} – ₹{opp.get('stipend_max') or '?'}")
            if opp.get("deadline"):
                st.write(f"Deadline: {opp['deadline']}")
            if opp.get("application_url"):
                st.link_button("Open application link", opp["application_url"])
            if opp.get("description"):
                st.caption(opp["description"])
            c1, c2, c3 = st.columns(3)
            if opp["id"] in saved_ids:
                c1.caption("✅ Saved to tracker")
            elif c1.button("⭐ Save", key=f"save_{opp['id']}"):
                with handle_errors():
                    svc.save_opportunity_as_interest(student_id, opp)
                    st.rerun()
            if mine:
                if c2.toggle("Edit", key=f"edit_tog_{opp['id']}"):
                    with st.form(f"edit_opp_{opp['id']}"):
                        values = _opportunity_fields(f"eo_{opp['id']}", opp)
                        ok = st.form_submit_button("Save changes", type="primary")
                    if ok:
                        with handle_errors():
                            svc.update_opportunity(user_id, opp["id"], **values)
                            st.rerun()
                if c3.button("🗑️ Delete", key=f"delo_{opp['id']}"):
                    with handle_errors():
                        svc.delete_opportunity(user_id, opp["id"])
                        st.rerun()


def _applications_tab(student_id):
    apps = svc.list_applications(student_id)
    with st.expander("➕ Track an application manually"):
        with st.form("add_app", clear_on_submit=True):
            c1, c2 = st.columns(2)
            title = c1.text_input("Role title")
            company = c2.text_input("Company")
            c3, c4 = st.columns(2)
            status = c3.selectbox("Status", svc.APPLICATION_STATUSES)
            applied = c4.date_input("Applied on", value=None)
            url = st.text_input("Application URL")
            notes = st.text_area("Notes")
            ok = st.form_submit_button("Add", type="primary")
        if ok:
            with handle_errors():
                svc.add_application(student_id, title, company, status, url, applied, notes)
                st.rerun()
    if not apps:
        st.info("No applications tracked yet.")
        return
    counts = {s: sum(1 for a in apps if a["status"] == s) for s in svc.APPLICATION_STATUSES}
    cols = st.columns(len(counts))
    for col, (name, n) in zip(cols, counts.items()):
        col.metric(name, n)
    fig = go.Figure(go.Bar(x=list(counts), y=list(counts.values()),
                           text=list(counts.values()), textposition="outside",
                           marker_color="#2F6FED"))
    st.plotly_chart(_layout(fig, "Application pipeline", 280), use_container_width=True)

    for app in apps:
        with st.expander(f"{app['title']} — {app['company']}  [{app['status']}]"):
            with st.form(f"app_{app['id']}"):
                status = st.selectbox(
                    "Status", svc.APPLICATION_STATUSES,
                    index=svc.APPLICATION_STATUSES.index(app["status"])
                    if app["status"] in svc.APPLICATION_STATUSES else 0)
                applied = st.date_input(
                    "Applied on",
                    value=pd.to_datetime(app["applied_date"]).date()
                    if app.get("applied_date") else None)
                url = st.text_input("Application URL", value=app.get("application_url") or "")
                notes = st.text_area("Notes", value=app.get("notes") or "")
                save = st.form_submit_button("Update", type="primary")
            if save:
                with handle_errors():
                    svc.update_application(student_id, app["id"], status, notes, applied, url)
                    st.rerun()
            if st.button("Delete", key=f"da_{app['id']}"):
                with handle_errors():
                    svc.delete_application(student_id, app["id"])
                    st.rerun()


def internship_page():
    user_id, student_id, profile = state.ids()
    page_header("💼 Internship Agent",
                "Your own internship workspace, separate from your academic data.")
    with handle_errors():
        t1, t2, t3 = st.tabs(["Profile & resume", "Opportunities", "Applications"])
        with t1:
            _profile_tab(user_id, student_id)
        with t2:
            _opportunities_tab(user_id, student_id)
        with t3:
            _applications_tab(student_id)
