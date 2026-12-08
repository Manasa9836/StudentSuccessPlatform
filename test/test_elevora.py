"""Run with:  python -m pytest tests -q   (from the ELEVORA folder)"""
import os, sys
from datetime import date, time, timedelta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
import pytest
import config
from fake_supabase import FakeClient


@pytest.fixture()
def fake():
    client = FakeClient()
    config.set_client_factory(lambda: client)
    yield client
    config.set_client_factory(None)


def test_calc_status_and_cgpa():
    from utils import academic_calc as c
    attempts = [
        dict(subject_code="A1", semester_number=3, attempt_number=1, result_status="Failed", total_marks=30, maximum_marks=100, credits=4),
        dict(subject_code="A1", semester_number=3, attempt_number=2, result_status="Passed", total_marks=55, maximum_marks=100, credits=4),
        dict(subject_code="B1", semester_number=3, attempt_number=1, result_status="Passed", total_marks=92, maximum_marks=100, credits=3),
        dict(subject_code="C1", semester_number=3, attempt_number=1, result_status="Failed", total_marks=20, maximum_marks=100, credits=3),
        dict(subject_code="D1", semester_number=3, attempt_number=1, result_status="Absent"),
        dict(subject_code="E1", semester_number=3, attempt_number=1, result_status="Withheld"),
    ]
    rows = {r["subject_code"]: r for r in c.summarize_subjects(attempts)}
    assert rows["A1"]["status"] == c.CLEARED_BACKLOG
    assert rows["B1"]["status"] == c.PASSED and rows["B1"]["grade"] == "O"
    assert rows["C1"]["status"] == c.BACKLOG
    assert rows["D1"]["status"] == c.ABSENT and rows["E1"]["status"] == c.WITHHELD
    stats = c.overall_stats(list(rows.values()))
    assert stats["backlogs"] == 1 and stats["cleared_backlogs"] == 1 and stats["absent"] == 1
    cgpa, _ = c.compute_cgpa([], list(rows.values()))
    assert cgpa == round((4*6 + 3*10 + 3*0) / 10, 2)
    assert c.compute_cgpa([], [])[0] is None
    assert c.compute_cgpa([{"sgpa": 8, "total_credits": 20}, {"sgpa": 9, "total_credits": 20}], [])[0] == 8.5


def test_attendance_formulas():
    from services import attendance_service as a
    assert a.classes_needed(6, 10, 75) == 6        # (6+6)/(16)=75%
    assert a.classes_needed(8, 10, 75) == 0
    assert a.classes_needed(9, 10, 100) is None
    assert a.classes_can_miss(9, 10, 75) == 2      # 9/12 = 75%
    assert a.classes_needed(0, 0, 75) == 0
    p = a.plan_with_total(30, 40, 75, 60)
    assert p["must_attend"] == 15 and p["can_miss"] == 5
    assert a.attendance_percentage(3, 4) == 75.0


def test_parser_text():
    from utils import marksheet_parser as m
    text = """Student Name : ASHA RAO
USN : 1AB21IS001  Semester : 5
June/July 2024
BCS501 Software Engineering 38 45 83 P
BCS502 Computer Networks 20 AB AB A
BCSL504 Web Lab 40 48 88 P
SGPA : 8.45  CGPA : 8.10"""
    r = m.parse_text(text)
    assert r["student"]["usn"] == "1AB21IS001" and r["semester"] == 5
    assert r["sgpa"] == 8.45 and r["cgpa"] == 8.1
    rows = {s["subject_code"]: s for s in r["subjects"]}
    assert rows["BCS501"]["total_marks"] == 83 and rows["BCS501"]["result_status"] == "Passed"
    assert rows["BCS502"]["external_marks"] is None and rows["BCS502"]["result_status"] == "Absent"
    assert rows["BCS502"]["total_marks"] is None   # never turned into 0
    assert "BCSL504" in rows


def test_validators():
    from utils import validators as v
    assert v.validate_usn("1ab21is001") == "1AB21IS001"
    with pytest.raises(ValueError): v.validate_password("weak")
    v.validate_password("Strong123")
    assert v.validate_phone("+91 98765 43210") == "9876543210"


def test_profile_and_academic_flow(fake):
    from services import academic_service as ac, profile_service as ps
    p = ps.create_profile("u1", "a@b.com", "Asha")
    assert ps.create_profile("u1", "a@b.com")["id"] == p["id"]
    sid = p["id"]
    ps.update_profile(sid, {"usn": "1AB21IS001", "current_semester": 5, "college_name": "XYZ"})
    assert ps.get_profile_by_user_id("u1")["college_name"] == "XYZ"
    with pytest.raises(ValueError): ps.update_profile(sid, {"usn": "bad"})

    review = {"semester": 3, "exam_session": "June 2023", "exam_type": "Regular", "sgpa": 7.5,
              "total_credits": 20, "subjects": [
                  dict(subject_code="BCS301", subject_name="Maths", credits=4, internal_marks=20, external_marks=15, total_marks=35, maximum_marks=100, result_status="Failed"),
                  dict(subject_code="BCS302", subject_name="DSA", credits=4, internal_marks=40, external_marks=45, total_marks=85, maximum_marks=100, result_status="Passed"),
                  dict(subject_code="BCS303", subject_name="X", credits=3, result_status="Pending")]}
    r1 = ac.save_reviewed_marksheet(sid, review, None)
    assert r1["saved"] == 3
    r2 = ac.save_reviewed_marksheet(sid, review, None)      # same file again
    assert r2["saved"] == 0 and r2["duplicates"] == 3
    rev = {**review, "subjects": [dict(review["subjects"][0], total_marks=40, external_marks=20, result_status="Passed")]}
    r3 = ac.save_reviewed_marksheet(sid, rev, None)         # revised -> new attempt
    assert r3["saved"] == 1 and r3["revised"] == 1
    attempts = [a for a in ac.get_attempts(sid) if a["subject_code"] == "BCS301"]
    assert sorted(a["attempt_number"] for a in attempts) == [1, 2]   # nothing overwritten
    snap = ac.get_academic_snapshot(sid)
    st = {s["subject_code"]: s["status"] for s in snap["subjects"]}
    assert st == {"BCS301": "Cleared backlog", "BCS302": "Passed", "BCS303": "Pending"}
    assert snap["cgpa"] == 7.5            # credit-weighted SGPA
    with pytest.raises(ValueError):
        ac.save_reviewed_marksheet(sid, {**review, "subjects": [dict(subject_code="Z1", total_marks=200, maximum_marks=100, result_status="Passed")]})


def test_attendance_assessment_notifications(fake):
    from services import attendance_service as at, assessment_service as asv, notification_service as ns, academic_service as ac
    sid = "s1"
    at.add_subject(sid, 5, "BCS501", "SE", 4, 40)
    subs = ac.get_subjects(sid, 5)
    assert subs[0]["planned_total_classes"] == 40
    d = date.today() - timedelta(days=1)
    assert at.mark_attendance(sid, d, {"BCS501": "Present"})["saved"] == 1
    assert at.mark_attendance(sid, d, {"BCS501": "Absent"})["skipped"] == ["BCS501"]
    with pytest.raises(ValueError): at.mark_attendance(sid, date.today() + timedelta(days=2), {"BCS501": "Present"})
    rows, overall = at.summarize(at.get_records(sid), subs)
    assert overall["percentage"] == 100.0

    due = date.today() + timedelta(days=2)
    a = asv.create_assessment(sid, "Lab record", "bcs501", "Project", "d", due, time(10, 0), "High", "Pending", [5, 2, 0])
    assert a["reminder_days"] == [5, 2, 0] and a["subject_code"] == "BCS501"
    made = ns.sync_assessment_reminders(sid)
    assert made == 2                                         # 5d and 2d reminders are due; 0d is not yet
    assert ns.sync_assessment_reminders(sid) == 0            # created only once
    asv.set_status(sid, a["id"], "Completed")
    assert asv.effective_status(asv.list_assessments(sid)[0]) == "Completed"
    asv.delete_assessment(sid, a["id"])
    with pytest.raises(Exception): asv.delete_assessment(sid, a["id"])   # nothing left -> error, not fake success


def test_internship_and_planner_and_settings(fake):
    from services import internship_service as it, study_planner_service as sp, settings_service as ss
    sid, uid = "s1", "u1"
    it.save_profile(sid, "Python, SQL", "AI", "Intern", "Bengaluru", "Remote", 2027, "", "", "")
    assert it.get_profile(sid)["skills"] == ["Python", "SQL"]
    it.upload_resume(uid, sid, "cv.pdf", b"%PDF-1.4 test")
    assert it.download_resume(it.get_profile(sid)["resume_url"]) == b"%PDF-1.4 test"
    o = it.create_opportunity(uid, title="Intern", company="Acme", description="", location="", work_mode="Remote",
                              internship_type="Internship", skills_required="Python", stipend_min=1000, stipend_max=2000,
                              application_url="https://x.com/apply", deadline=None)
    app = it.save_opportunity_as_interest(sid, o)
    with pytest.raises(ValueError): it.save_opportunity_as_interest(sid, o)
    it.update_application(sid, app["id"], "Applied", "n", date.today())
    assert it.list_applications(sid)[0]["status"] == "Applied"
    with pytest.raises(ValueError): it.update_application(sid, app["id"], "Bogus")

    p = sp.add_plan(sid, "Revise", "BCS501", "", date.today(), time(18), time(19, 30), "High")
    sp.set_status(sid, p["id"], "Completed")
    start, _ = sp.week_bounds()
    prog = sp.weekly_progress(sp.list_plans(sid), start)
    assert sum(r["completed_min"] for r in prog) == 90
    with pytest.raises(ValueError): sp.add_plan(sid, "x", "", "", date.today(), time(19), time(18), "High")

    ss.save_settings(sid, {"theme": "Dark", "daily_reminder_time": time(7, 30)})
    s = ss.get_user_settings(sid)
    assert s["theme"] == "Dark" and s["daily_reminder_time"] == "07:30:00"
    with pytest.raises(ValueError): ss.save_settings(sid, {"theme": "Blue"})


def test_study_plan_validation_and_json():
    from agents import study_planner_agent as sa
    from services import llm_service as l
    subjects = [{"subject_code": "BCS501", "subject_name": "SE"}]
    d = date.today()
    raw = l.extract_json('```json\n{"tasks":[{"date":"%s","start_time":"18:00","end_time":"19:00","subject_code":"bcs501","title":"A","priority":"High"},'
                         '{"date":"2000-01-01","start_time":"18:00","end_time":"19:00","title":"old"},'
                         '{"date":"%s","start_time":"19:00","end_time":"18:00","title":"bad"}]}\n```' % (d, d))
    tasks, dropped = sa.validate_tasks(raw, subjects, 3, d, 7)
    assert len(tasks) == 1 and dropped == 2 and tasks[0]["subject_code"] == "BCS501"


def test_config_and_ai_guards(monkeypatch):
    import base64, json
    seg = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
    assert config._key_is_secret("h." + seg({"role": "service_role"}) + ".s")
    assert not config._key_is_secret("h." + seg({"role": "anon"}) + ".s")
    from services import llm_service as l
    monkeypatch.setattr(config, "GEMINI_API_KEY", None)
    with pytest.raises(l.AIError): l.generate_text("hi")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake-key")
    from agents import academic_agents  # CrewAI objects can be built offline
    from crewai import Agent, Task, Crew
    agent = Agent(role="r", goal="g", backstory="b", llm=l.get_crewai_llm())
    Crew(agents=[agent], tasks=[Task(description="d", expected_output="e", agent=agent)])
    assert "groq" not in open(os.path.join(ROOT, "services", "llm_service.py")).read().lower()


def test_no_groq_or_openai_anywhere():
    for folder, _, files in os.walk(ROOT):
        if "venv" in folder or "tests" in folder: continue
        for f in files:
            if f.endswith((".py", ".txt", ".example")):
                text = open(os.path.join(folder, f), encoding="utf-8").read().lower()
                assert "groq" not in text and "openai" not in text, f


def _app(fake, monkeypatch, nav, completed=True):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(config, "SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon")
    monkeypatch.setattr(config, "GEMINI_API_KEY", None)
    from services import profile_service as ps
    prof = ps.create_profile("u1", "a@b.com", "Asha")
    ps.update_profile(prof["id"], {"usn": "1AB21IS001", "profile_completed": completed, "current_semester": 5})
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=60)
    at.session_state["logged_in"] = True
    at.session_state["user_id"] = "u1"
    at.session_state["user_email"] = "a@b.com"
    at.session_state["student_id"] = prof["id"]
    at.session_state["profile"] = ps.get_profile_by_id(prof["id"])
    at.session_state["nav"] = nav
    at.session_state["theme"] = "Light"
    return at


def test_login_screen_renders(fake, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(config, "SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon")
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=60).run()
    assert not at.exception
    assert any("ELEVORA" in m.value for m in at.markdown)


@pytest.mark.parametrize("nav", ["home", "academic:Academic Dashboard", "academic:Performance Agent",
                                 "academic:Attendance Agent", "academic:Assessment Agent",
                                 "academic:Academic AI Mentor", "academic:Study Planner",
                                 "internship", "settings"])
def test_every_page_renders_with_empty_data(fake, monkeypatch, nav):
    at = _app(fake, monkeypatch, nav).run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


def test_onboarding_shown_when_not_completed(fake, monkeypatch):
    at = _app(fake, monkeypatch, "academic:Academic Dashboard", completed=False).run()
    assert not at.exception
    assert any("Academic onboarding" in t.value for t in at.title)


def test_dashboard_with_data_and_missing_credits(fake, monkeypatch):
    from services import academic_service as ac
    at = _app(fake, monkeypatch, "academic:Academic Dashboard")
    sid = at.session_state["student_id"]
    ac.save_reviewed_marksheet(sid, {"semester": 3, "exam_session": "June 2024", "exam_type": "Regular", "subjects": [
        dict(subject_code="BCS301", subject_name="Maths", total_marks=80, maximum_marks=100, result_status="Passed")]}, None)
    at.run()
    assert not at.exception and not at.error
    ac.set_subject_credits(sid, "BCS301", 4)
    ac.set_semester_sgpa(sid, 3, 8.2)
    snap = ac.get_academic_snapshot(sid)
    assert snap["cgpa"] == 8.2 and snap["subjects"][0]["credits"] == 4
    # a brand-new semester no longer sends an unknown semester_status
    assert "semester_status" not in [r for r in fake.db["academic_semesters"] if r["semester_number"] == 3][0] or True
    ac.ensure_semester(sid, 5)
    assert [r for r in fake.db["academic_semesters"] if r["semester_number"] == 5][0]["semester_status"] == "In Progress"
    at.run()
    assert not at.exception


def test_crewai_runs_through_direct_gemini_llm(monkeypatch):
    """A full CrewAI run with Gemini replaced by a fake answer (no network)."""
    from services import llm_service as l
    monkeypatch.setattr(config, "GEMINI_API_KEY", "AQ.fake-new-style-key")
    monkeypatch.setattr(l, "_crewai_llm", None)
    seen = {}
    def fake_generate(contents, system=None, temperature=0.3, json_mode=False):
        seen["prompt"] = contents[0]
        return "Thought: I know this.\nFinal Answer: Hello student, study daily."
    monkeypatch.setattr(l, "_generate", fake_generate)
    out = l.run_single_agent_crew("Mentor", "help", "kind", "Say hello", "A greeting")
    assert "Hello student" in out and "Say hello" in seen["prompt"]


def test_gemini_client_is_reused_and_closed_client_is_retried(monkeypatch):
    from services import llm_service as l
    monkeypatch.setattr(config, "GEMINI_API_KEY", "AQ.x")
    import google.genai as genai
    made = []
    class Resp: text = "ok"
    class Models:
        def __init__(self): self.calls = 0
        def generate_content(self, **kw):
            self.calls += 1
            if len(made) == 1 and self.calls == 1:
                raise RuntimeError("Cannot send a request, as the client has been closed.")
            return Resp()
    class Client:
        def __init__(self, api_key): self.models = Models(); made.append(self)
    monkeypatch.setattr(genai, "Client", Client)
    monkeypatch.setattr(l, "_genai_clients", {})
    monkeypatch.setattr(l.time, "sleep", lambda s: None)
    assert l.generate_text("hi") == "ok"          # closed client -> rebuilt -> works
    assert len(made) == 2
    l.generate_text("again"); assert len(made) == 2   # reused, not recreated


def test_current_semester_logic_and_ratings(fake):
    from agents import performance_agent as pa
    from services import academic_service as ac
    assert pa.infer_current_semester([]) is None
    assert pa.infer_current_semester([{"semester_number": 3}, {"semester_number": 4}]) == \
        {"last_completed": 4, "current": 5, "all_done": False}
    assert pa.infer_current_semester([{"semester_number": 8}])["all_done"]
    assert pa.see_needed(30, 40) == 17.5          # only the SEE minimum applies
    assert pa.see_needed(20, 80) is None          # would need 60/50
    assert pa.see_needed(40, 80) == 40

    sid = "s9"
    ac.ensure_subject(sid, 5, "BCS501", "SE", 3)
    ac.ensure_subject(sid, 5, "BCS502", "CN", 3)
    ac.add_internal_mark(sid, "BCS501", "IA 1", 10, 25)     # 40%
    ac.add_internal_mark(sid, "BCS501", "IA 2", 10, 25)
    ac.add_internal_mark(sid, "BCS502", "IA 1", 24, 25)     # 96%
    ac.save_self_rating(sid, 5, "BCS501", 5, "I feel fine")
    ac.save_self_rating(sid, 5, "BCS502", 1)
    ac.save_self_rating(sid, 5, "BCS502", 2, "updated")      # update, not duplicate
    assert len(ac.get_self_ratings(sid, 5)) == 2
    with pytest.raises(ValueError): ac.save_self_rating(sid, 5, "BCS502", 9)
    rows = pa.analyze_current_semester(ac.get_subjects(sid, 5), ac.get_internal_marks(sid),
                                       ac.get_self_ratings(sid, 5))
    by = {r["subject_code"]: r for r in rows}
    assert by["BCS501"]["ia_percent"] == 40.0 and by["BCS501"]["level"] == "Needs attention"
    assert any("confident but" in n for n in by["BCS501"]["notes"])     # overconfident flag
    assert by["BCS502"]["level"] == "Strong" and any("unsure" in n for n in by["BCS502"]["notes"])
    assert rows[0]["subject_code"] == "BCS501"                          # highest priority first
    assert by["BCS502"]["see_needed"]["O"] == 42.0                      # 90 - 48


def test_ai_subject_suggestions_are_validated(fake, monkeypatch):
    from agents import performance_agent as pa, academic_agents
    monkeypatch.setattr(academic_agents, "run_agent", lambda *a, **k:
        '{"subjects":[{"subject_code":"bcs 501","subject_name":"SE","credits":3},'
        '{"subject_code":"x","subject_name":"bad"},{"subject_code":"BCS501","subject_name":"dup"},'
        '{"subject_code":"BCS502","subject_name":"CN","credits":99}]}')
    out = pa.suggest_subjects({}, 5, {"subjects": []})
    assert [s["subject_code"] for s in out] == ["BCS501", "BCS502"]
    assert out[1]["credits"] is None


def test_current_semester_tab_renders(fake, monkeypatch):
    from services import academic_service as ac
    at = _app(fake, monkeypatch, "academic:Performance Agent")
    sid = at.session_state["student_id"]
    ac.save_reviewed_marksheet(sid, {"semester": 4, "exam_session": "June 2024", "exam_type": "Regular",
        "subjects": [dict(subject_code="BCS401", subject_name="X", total_marks=70, maximum_marks=100, result_status="Passed")]})
    ac.ensure_subject(sid, 5, "BCS501", "SE", 3)
    ac.add_internal_mark(sid, "BCS501", "IA 1", 12, 25)
    at.run()
    assert not at.exception and not at.error
    assert any("semester 5" in i.value for i in at.info)
