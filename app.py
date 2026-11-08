
import streamlit as st
from supabase import create_client
from groq import Groq
import requests
import json

# Page configuration
st.set_page_config(
    page_title="Internship Agent",
    page_icon="🎓",
    layout="wide"
)

# Connect to Supabase
@st.cache_resource
def connect_supabase():
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]
    return create_client(url, key)


try:
    supabase = connect_supabase()

    # Fetch database records
    internships = supabase.table("internships").select("*").execute().data
    applications = supabase.table("applications").select("*").execute().data

except Exception as e:
    st.error(f"Database connection error: {e}")
    st.stop()


# Sidebar
st.sidebar.title("🎓 Internship Agent")
st.sidebar.markdown("---")

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "View Internships",
        "Live Internship Search",
        "Skill-Based Recommendations",
        "Resume-Based Matching",
        "AI Career Guidance",
        "AI Mock Interview",
        "Student Progress Dashboard",
        "AI Study Planner",
        "Add Internship",
        "Application Tracker",
        "AI Assistant"
    ]
)

st.sidebar.markdown("---")
st.sidebar.caption("Student Success Platform")


# Dashboard
if page == "Dashboard":

    st.title("🎓 Internship Agent Dashboard")
    st.write("Welcome! Manage your internships and applications here.")

    st.markdown("---")

    # Statistics
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Total Internships",
            len(internships)
        )

    with col2:
        st.metric(
            "Total Applications",
            len(applications)
        )

    with col3:
        selected = sum(
            1 for app in applications
            if app.get("status") == "Selected"
        )

        st.metric(
            "Selected Applications",
            selected
        )

    st.markdown("---")

    st.subheader("Recent Internship Opportunities")

    if internships:
        for internship in internships[:5]:
            with st.container(border=True):
                st.subheader(internship["company_name"])
                st.write("Role:", internship["role"])
                st.write(
                    "Location:",
                    internship.get("location") or "Not specified"
                )
                st.write(
                    "Stipend:",
                    internship.get("stipend") or "Not specified"
                )
    else:
        st.info("No internships available yet.")

    st.markdown("---")
    st.success("Your Internship Agent dashboard is ready!")


# Other pages - we'll build these next

elif page == "View Internships":

    st.title("💼 Available Internships")
    st.write("Explore internship opportunities stored in our database.")

    st.markdown("---")

    # Refresh button
    if st.button("🔄 Refresh Internships"):
        st.rerun()

    # Fetch latest internship records
    try:
        response = supabase.table("internships").select("*").order(
            "created_at", desc=True
        ).execute()

        internship_list = response.data

        if internship_list:

            st.success(f"{len(internship_list)} internships found!")

            for item in internship_list:

                with st.container(border=True):

                    st.subheader(
                        f"🏢 {item.get('company_name', 'Company')}"
                    )

                    st.write(
                        "**Role:**",
                        item.get("role", "Not specified")
                    )

                    st.write(
                        "**Location:**",
                        item.get("location") or "Not specified"
                    )

                    st.write(
                        "**Internship Type:**",
                        item.get("internship_type") or "Not specified"
                    )

                    st.write(
                        "**Skills Required:**",
                        item.get("skills") or "Not specified"
                    )

                    st.write(
                        "**Stipend:**",
                        item.get("stipend") or "Not specified"
                    )

                    apply_url = item.get("apply_url")

                    if apply_url:
                        st.link_button(
                            "Apply Now ↗",
                            apply_url
                        )
                    else:
                        st.info("Application link not available.")

        else:
            st.warning(
                "No internships available. "
                "Please add an internship first."
            )

    except Exception as e:
        st.error(f"Unable to load internships: {e}")

elif page == "Live Internship Search":

    st.title("🌐 Live Internship Search")
    st.write("Find internship opportunities using JSearch.")

    role = st.text_input(
        "Enter internship role",
        placeholder="Example: Python Developer"
    )

    location = st.text_input(
        "Enter location",
        value="Bengaluru"
    )

    remote_only = st.checkbox("Remote internships only")

    if st.button("🔍 Search Internships"):

        if not role.strip() or not location.strip():
            st.warning("Please enter both role and location.")

        else:
            try:
                headers = {
                    "X-RapidAPI-Key": st.secrets["RAPIDAPI_KEY"],
                    "X-RapidAPI-Host": st.secrets["RAPIDAPI_HOST"]
                }

                params = {
                    "query": f"{role} internship in {location}",
                    "num_pages": "1",
                    "country": "in",
                    "date_posted": "all"
                }

                with st.spinner("Searching live internships..."):

                    response = requests.get(
                        "https://jsearch.p.rapidapi.com/search-v2",
                        headers=headers,
                        params=params,
                        timeout=30
                    )

                    response.raise_for_status()

                    result = response.json()

                    api_data = result.get("data", {})

                    if isinstance(api_data, dict):
                        st.session_state.live_jobs = api_data.get("jobs", [])
                    else:
                        st.session_state.live_jobs = api_data

                    st.success(
                        f"Found {len(st.session_state.live_jobs)} internship listings!"
                    )
                st.success(
                    f"Found {len(st.session_state.live_jobs)} listings!"
                )

            except Exception as e:
                st.error(f"Search error: {e}")

    # Display search results
    if "live_jobs" in st.session_state:

        jobs = st.session_state.live_jobs

        if not jobs:
            st.info("No matching internships found. Try another search.")

        for index, job in enumerate(jobs):

            company = job.get("employer_name") or "Company not specified"

            job_role = job.get("job_title") or "Internship"

            job_location = (
                    job.get("job_city") or "Unknown city"
            )

            if job.get("job_state"):
                job_location += ", " + job.get("job_state")

            job_type = job.get("job_employment_type") or "Internship"

            salary = job.get("job_min_salary") or "Not disclosed"

            apply_link = job.get("job_apply_link") or ""

            posted = job.get("job_posted_at") or "Not specified"

            description = job.get("job_description") or "No description available."

            with st.container(border=True):

                st.subheader(job_role)
                st.write("🏢 Company:", company)
                st.write("📍 Location:", job_location)
                st.write("💼 Type:", job_type)
                st.write("💰 Salary:", salary)
                st.write("📅 Posted:", posted)

                with st.expander("View job description"):
                    st.write(description[:2000])

                if apply_link:
                    st.link_button("Apply Now", apply_link)

                if st.button(
                        "💾 Save Internship",
                        key=f"save_live_{job.get('job_id', index)}"
                ):

                    try:
                        # Check whether this internship already exists
                        existing = (
                            supabase.table("internships")
                            .select("id")
                            .eq("apply_url", apply_link)
                            .limit(1)
                            .execute()
                        )

                        if apply_link and existing.data:
                            st.warning("⚠️ This internship is already saved!")

                        else:
                            supabase.table("internships").insert({
                                "company_name": company,
                                "role": job_role,
                                "location": job_location,
                                "internship_type": job_type,
                                "skills": "See job description",
                                "stipend": str(salary),
                                "apply_url": apply_link,
                                "source": "JSearch"
                            }).execute()

                            st.success("✅ Internship saved successfully!")

                    except Exception as e:
                        st.error(f"Could not save internship: {e}")
elif page == "Skill-Based Recommendations":

    st.title("🎯 Skill-Based Internship Recommendations")
    st.write("Find internships that match your skills.")

    student_skills = st.text_input(
        "Enter your skills (comma-separated)",
        placeholder="Example: Python, Java, SQL, Machine Learning"
    )

    if st.button("Find Matching Internships"):

        if not student_skills.strip():
            st.warning("Please enter at least one skill.")

        else:
            try:
                response = (
                    supabase.table("internships")
                    .select("*")
                    .execute()
                )

                internships = response.data

                if not internships:
                    st.info("No internships available in the database yet.")

                else:
                    skills_list = [
                        skill.strip().lower()
                        for skill in student_skills.split(",")
                        if skill.strip()
                    ]

                    matches = []

                    for internship in internships:

                        internship_text = (
                            str(internship.get("role", "")) + " " +
                            str(internship.get("skills", "")) + " " +
                            str(internship.get("company_name", ""))
                        ).lower()

                        matched_skills = [
                            skill for skill in skills_list
                            if skill in internship_text
                        ]

                        if matched_skills:
                            percentage = round(
                                len(matched_skills) / len(skills_list) * 100
                            )

                            matches.append(
                                (internship, matched_skills, percentage)
                            )

                    if matches:
                        matches.sort(
                            key=lambda item: item[2],
                            reverse=True
                        )

                        st.success(
                            f"Found {len(matches)} matching internships!"
                        )

                        for internship, matched_skills, percentage in matches:

                            st.subheader(
                                internship.get("company_name", "Company")
                            )

                            st.write(
                                "**Role:**",
                                internship.get("role", "Not specified")
                            )

                            st.write(
                                "**Location:**",
                                internship.get("location", "Not specified")
                            )

                            st.write(
                                "**Matched skills:**",
                                ", ".join(matched_skills)
                            )

                            st.progress(percentage / 100)

                            st.write(f"**Skill match: {percentage}%**")

                            apply_url = internship.get("apply_url", "")

                            if apply_url:
                                st.link_button("Apply Now", apply_url)

                            st.divider()

                    else:
                        st.info(
                            "No matching internships found. "
                            "Try entering different skills."
                        )

            except Exception as e:
                st.error(f"Could not load recommendations: {e}")


elif page == "Resume-Based Matching":

    import json
    import re
    from pypdf import PdfReader
    from groq import Groq

    st.title("🤖 AI-Powered Resume Analysis")
    st.write("Upload your resume to receive AI-powered internship recommendations.")

    uploaded_file = st.file_uploader(
        "Upload your resume (PDF)",
        type=["pdf"]
    )

    if uploaded_file is not None:

        if st.button("Analyze My Resume"):

            with st.spinner("AI is analyzing your resume..."):

                try:
                    # Extract resume text
                    reader = PdfReader(uploaded_file)
                    resume_text = ""

                    for pdf_page in reader.pages:
                        resume_text += pdf_page.extract_text() or ""

                    if not resume_text.strip():
                        st.warning("No readable text found in this PDF.")

                    else:
                        # Remove common contact details before sending to AI
                        safe_text = re.sub(
                            r'\S+@\S+\.\S+',
                            '[EMAIL REDACTED]',
                            resume_text
                        )

                        safe_text = re.sub(
                            r'\+?\d[\d\s()-]{8,}\d',
                            '[PHONE REDACTED]',
                            safe_text
                        )

                        safe_text = re.sub(
                            r'https?://\S+|www\.\S+',
                            '[LINK REDACTED]',
                            safe_text
                        )

                        # Load internships from Supabase
                        result = (
                            supabase.table("internships")
                            .select("*")
                            .limit(30)
                            .execute()
                        )

                        internships = result.data or []

                        if not internships:
                            st.warning(
                                "No internships found in Supabase. "
                                "Add some internships first."
                            )

                        else:
                            # Prepare internship information
                            internship_data = []

                            for i, job in enumerate(internships):
                                internship_data.append({
                                    "id": i,
                                    "company": job.get("company_name", ""),
                                    "role": job.get("role", ""),
                                    "location": job.get("location", ""),
                                    "skills": job.get("skills", ""),
                                    "apply_url": job.get("apply_url", "")
                                })

                            # Connect to Groq
                            client = Groq(
                                api_key=st.secrets["GROQ_API_KEY"]
                            )

                            prompt = f"""
You are an AI internship career advisor.

Analyze the resume and internship database.

RESUME:
{safe_text[:12000]}

AVAILABLE INTERNSHIPS:
{json.dumps(internship_data)}

Tasks:
1. Identify the student's technical skills.
2. Identify education information.
3. Identify projects.
4. Identify experience, if available.
5. Recommend the best matching internships.
6. Give a match percentage from 0 to 100 based on
   actual alignment between the resume and internship.
7. Explain why each recommended internship matches.
8. Suggest missing skills the student could learn.

Return ONLY valid JSON in this format:

{{
  "skills": ["Python", "SQL"],
  "education": ["Degree information"],
  "projects": ["Project information"],
  "experience": ["Experience information"],
  "missing_skills": ["Skill 1"],
  "recommendations": [
    {{
      "internship_id": 0,
      "match_percentage": 85,
      "reason": "Explanation of the match"
    }}
  ]
}}

Only recommend internships from the supplied database.
Do not invent qualifications or experience.
"""

                            response = client.chat.completions.create(
                                model="openai/gpt-oss-20b",
                                messages=[
                                    {
                                        "role": "user",
                                        "content": prompt + "\nReturn only a valid JSON object. Do not include Markdown."
                                    }
                                ],
                                temperature=0.2,
                                response_format={"type": "json_object"}
                            )

                            ai_result = response.choices[0].message.content

                            if not ai_result:
                                raise ValueError("AI returned an empty response.")

                            analysis = json.loads(ai_result)

                            # Display analysis
                            st.success("Resume analysis completed!")

                            st.subheader("🎯 Your Technical Skills")
                            st.write(
                                ", ".join(analysis.get("skills", []))
                                or "Not identified"
                            )

                            st.subheader("🎓 Education")
                            for item in analysis.get("education", []):
                                st.write("• " + item)

                            st.subheader("💻 Projects")
                            for item in analysis.get("projects", []):
                                st.write("• " + item)

                            st.subheader("🏢 Experience")
                            for item in analysis.get("experience", []):
                                st.write("• " + item)

                            st.subheader("📚 Skills to Improve")
                            for item in analysis.get("missing_skills", []):
                                st.write("• " + item)

                            # Display recommendations
                            st.subheader("🚀 AI Internship Recommendations")

                            for recommendation in analysis.get(
                                "recommendations", []
                            ):

                                job_id = recommendation.get("internship_id")

                                if not isinstance(job_id, int):
                                    continue

                                if job_id < 0 or job_id >= len(internships):
                                    continue

                                job = internships[job_id]

                                percentage = recommendation.get(
                                    "match_percentage", 0
                                )

                                percentage = max(
                                    0, min(100, int(percentage))
                                )

                                st.markdown("---")

                                st.write(
                                    "**Company:**",
                                    job.get("company_name", "Unknown")
                                )

                                st.write(
                                    "**Role:**",
                                    job.get("role", "Not specified")
                                )

                                st.write(
                                    "**Why this matches:**",
                                    recommendation.get(
                                        "reason",
                                        "Relevant to your profile."
                                    )
                                )

                                st.progress(percentage / 100)

                                st.write(
                                    f"**AI Match: {percentage}%**"
                                )

                                link = job.get("apply_url", "")

                                if link:
                                    st.link_button("Apply Now", link)

                            if not analysis.get("recommendations"):
                                st.info(
                                    "AI did not find suitable matches "
                                    "among the available internships."
                                )

                except Exception as e:
                    st.error(f"Resume analysis failed: {e}")


elif page == "AI Career Guidance":

    st.title("🚀 AI Career Guidance")
    st.write(
        "Get personalized career guidance, learning roadmaps "
        "and interview preparation using AI."
    )

    student_skills = st.text_area(
        "Enter your current skills",
        placeholder="Example: Python, Java, SQL, HTML"
    )

    interests = st.text_area(
        "What are your interests?",
        placeholder="Example: Artificial Intelligence, Web Development, Data Science"
    )

    career_goal = st.selectbox(
        "Choose your career goal",
        [
            "Software Developer",
            "AI / ML Engineer",
            "Data Scientist",
            "Data Analyst",
            "Web Developer",
            "Cloud Engineer",
            "Cybersecurity Analyst",
            "Not sure yet"
        ]
    )

    experience_level = st.selectbox(
        "Select your current level",
        [
            "Beginner",
            "Intermediate",
            "Advanced"
        ]
    )

    if st.button("Generate My Career Roadmap"):

        if not student_skills.strip() or not interests.strip():
            st.warning(
                "Please enter your skills and interests first."
            )

        else:

            with st.spinner("AI is preparing your career roadmap..."):

                try:
                    client = Groq(
                        api_key=st.secrets["GROQ_API_KEY"]
                    )

                    prompt = f"""
You are an experienced AI career guidance advisor
helping engineering students.

Student Skills:
{student_skills}

Student Interests:
{interests}

Career Goal:
{career_goal}

Current Level:
{experience_level}

Prepare a personalized career guidance report with
the following sections:

1. CAREER ROLE RECOMMENDATIONS
Suggest 3 suitable career roles and explain each.

2. SKILL GAP ANALYSIS
Explain which important skills the student should
learn or improve.

3. PERSONALIZED LEARNING ROADMAP
Give a practical 6-month roadmap, month by month.

4. PROJECT RECOMMENDATIONS
Suggest 3 projects from beginner to advanced level.

5. INTERVIEW PREPARATION
List important technical and HR topics to prepare.

6. INTERNSHIP PREPARATION
Explain how the student can prepare for internships.

7. ACTION PLAN
Give 5 practical next steps.

Use simple English.
Be encouraging and realistic.
Do not guarantee jobs or placements.
Do not assume the student already knows skills
that were not mentioned.
"""

                    response = client.chat.completions.create(
                        model="openai/gpt-oss-20b",
                        messages=[
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        temperature=0.5
                    )

                    career_report = (
                        response.choices[0].message.content
                    )

                    st.success("Your career roadmap is ready!")

                    st.markdown(career_report)

                except Exception as e:
                    st.error(
                        f"Could not generate career guidance: {e}"
                    )


elif page == "AI Mock Interview":

    st.title("🎤 AI Mock Interview")
    st.write("Practise interview questions and receive AI feedback.")

    role = st.selectbox(
        "Select your interview role",
        [
            "Python Developer",
            "Java Developer",
            "Software Engineer",
            "Data Analyst",
            "Machine Learning Engineer",
            "Web Developer",
            "HR Interview"
        ]
    )

    difficulty = st.selectbox(
        "Select difficulty",
        ["Beginner", "Intermediate", "Advanced"]
    )

    if "mock_questions" not in st.session_state:
        st.session_state.mock_questions = ""

    if "mock_feedback" not in st.session_state:
        st.session_state.mock_feedback = ""

    if st.button("Generate Interview Questions"):

        with st.spinner("AI is preparing your questions..."):

            try:
                client = Groq(
                    api_key=st.secrets["GROQ_API_KEY"]
                )

                response = client.chat.completions.create(
                    model="openai/gpt-oss-20b",
                    messages=[
                        {
                            "role": "user",
                            "content": f"""
You are a professional technical interviewer.

Generate 5 interview questions for:
Role: {role}
Difficulty: {difficulty}

Include a mix of conceptual and practical questions
where appropriate.

Number the questions from 1 to 5.
Do not provide the answers.
Use simple, clear English.
"""
                        }
                    ],
                    temperature=0.5
                )

                st.session_state.mock_questions = (
                    response.choices[0].message.content
                )

                st.session_state.mock_feedback = ""

            except Exception as e:
                st.error(f"Could not generate questions: {e}")

    if st.session_state.mock_questions:

        st.subheader("📝 Your Interview Questions")
        st.markdown(st.session_state.mock_questions)

        student_answers = st.text_area(
            "Write your answers to the 5 questions",
            height=250,
            placeholder="Write your answers here. Number them 1 to 5."
        )

        if st.button("Evaluate My Answers"):

            if not student_answers.strip():
                st.warning("Please enter your answers first.")

            else:
                with st.spinner("AI is evaluating your answers..."):

                    try:
                        client = Groq(
                            api_key=st.secrets["GROQ_API_KEY"]
                        )

                        feedback_response = client.chat.completions.create(
                            model="openai/gpt-oss-20b",
                            messages=[
                                {
                                    "role": "user",
                                    "content": f"""
You are a supportive interview evaluator.

Interview Role: {role}
Difficulty: {difficulty}

Questions:
{st.session_state.mock_questions}

Student Answers:
{student_answers}

Evaluate the answers and provide:

1. Overall performance out of 10.
2. Feedback for each answer.
3. What the student did well.
4. Areas that need improvement.
5. Suggested better answers or key points.
6. Three tips for the next interview.

Be constructive and encouraging.
Do not give a perfect score without evidence.
Use simple English.
"""
                                }
                            ],
                            temperature=0.3
                        )

                        st.session_state.mock_feedback = (
                            feedback_response.choices[0].message.content
                        )

                    except Exception as e:
                        st.error(f"Could not evaluate answers: {e}")

        if st.session_state.mock_feedback:
            st.subheader("📊 Your Interview Feedback")
            st.markdown(st.session_state.mock_feedback)


elif page == "Student Progress Dashboard":

    st.title("📊 Student Progress Dashboard")
    st.write("Track your internship and career preparation progress.")

    try:
        # Fetch internship data
        internship_response = (
            supabase.table("internships")
            .select("id")
            .execute()
        )

        # Fetch application data
        application_response = (
            supabase.table("applications")
            .select("*")
            .execute()
        )

        internships = internship_response.data or []
        applications = application_response.data or []

        total_internships = len(internships)
        total_applications = len(applications)

        applied = sum(
            1 for app in applications
            if str(app.get("status", "")).lower() == "applied"
        )

        shortlisted = sum(
            1 for app in applications
            if str(app.get("status", "")).lower() == "shortlisted"
        )

        selected = sum(
            1 for app in applications
            if str(app.get("status", "")).lower() == "selected"
        )

        rejected = sum(
            1 for app in applications
            if str(app.get("status", "")).lower() == "rejected"
        )

        # Main metrics
        st.subheader("💼 Internship Statistics")

        col1, col2, col3 = st.columns(3)

        col1.metric("Available Internships", total_internships)
        col2.metric("Total Applications", total_applications)
        col3.metric("Selected", selected)

        st.divider()

        st.subheader("📈 Application Status")

        col1, col2, col3 = st.columns(3)

        col1.metric("Applied", applied)
        col2.metric("Shortlisted", shortlisted)
        col3.metric("Rejected", rejected)

        # Application chart
        status_data = {
            "Status": [
                "Applied",
                "Shortlisted",
                "Selected",
                "Rejected"
            ],
            "Count": [
                applied,
                shortlisted,
                selected,
                rejected
            ]
        }

        import pandas as pd

        chart_df = pd.DataFrame(status_data)

        if total_applications > 0:
            st.bar_chart(
                chart_df,
                x="Status",
                y="Count"
            )
        else:
            st.info("Add your first application to see your progress chart.")

        st.divider()

        # Recent applications
        st.subheader("📋 Recent Applications")

        if applications:

            recent_applications = applications[-5:][::-1]

            for app in recent_applications:

                st.write(
                    "**Company:**",
                    app.get("company_name", "Unknown")
                )

                st.write(
                    "**Role:**",
                    app.get("internship_role", "Not specified")
                )

                st.write(
                    "**Status:**",
                    app.get("status", "Not specified")
                )

                st.divider()

        else:
            st.info("No applications found yet.")

        # Preparation checklist
        st.subheader("🎯 Career Preparation Checklist")

        if "career_tasks" not in st.session_state:
            st.session_state.career_tasks = {
                "Learn Python": False,
                "Practise SQL": False,
                "Complete a project": False,
                "Prepare my resume": False,
                "Practise mock interviews": False
            }

        for task in st.session_state.career_tasks:

            st.session_state.career_tasks[task] = st.checkbox(
                task,
                value=st.session_state.career_tasks[task],
                key="progress_" + task
            )

        completed = sum(st.session_state.career_tasks.values())
        total_tasks = len(st.session_state.career_tasks)

        progress = completed / total_tasks

        st.progress(progress)

        st.write(
            f"Career preparation progress: {completed}/{total_tasks} tasks completed"
        )

        st.success("Your progress dashboard is ready!")

    except Exception as e:
        st.error(f"Could not load dashboard: {e}")


elif page == "AI Study Planner":

    import json

    st.title("📚 AI Study Planner")
    st.write(
        "Create a personalized study schedule "
        "for your career and placement preparation."
    )

    # Student details
    career_goal = st.selectbox(
        "Select your career goal",
        [
            "Software Developer",
            "AI / ML Engineer",
            "Data Scientist",
            "Data Analyst",
            "Web Developer",
            "Not sure yet"
        ]
    )

    current_level = st.selectbox(
        "Your current level",
        ["Beginner", "Intermediate", "Advanced"]
    )

    subjects = st.text_input(
        "What do you want to learn?",
        placeholder="Python, Java, DSA, SQL, Machine Learning"
    )

    study_hours = st.selectbox(
        "Daily study time",
        ["1 hour", "2 hours", "3 hours", "4 hours", "5 hours"]
    )

    duration = st.selectbox(
        "Study plan duration",
        ["7 days", "14 days", "30 days"]
    )

    if "study_plan" not in st.session_state:
        st.session_state.study_plan = []

    if "study_plan_version" not in st.session_state:
        st.session_state.study_plan_version = 0

    if st.button("Generate My Study Plan"):

        if not subjects.strip():
            st.warning("Please enter the subjects you want to learn.")

        else:
            with st.spinner("AI is creating your study plan..."):

                try:
                    client = Groq(
                        api_key=st.secrets["GROQ_API_KEY"]
                    )

                    prompt = f"""
You are an expert student study planner.

Create a practical study plan for this student.

Career Goal: {career_goal}
Current Level: {current_level}
Subjects: {subjects}
Daily Study Time: {study_hours}
Duration: {duration}

Create a daily schedule with realistic learning tasks.

Return ONLY valid JSON in this format:

{{
    "plan_title": "Personalized Study Plan",
    "tasks": [
        {{
            "day": "Day 1",
            "topic": "Python Basics",
            "activity": "Learn variables and data types",
            "duration": "1 hour"
        }}
    ]
}}

Generate tasks covering the entire requested duration.
Use simple English.
Include coding practice and revision.
Do not create unrealistic workloads.
"""

                    response = client.chat.completions.create(
                        model="openai/gpt-oss-20b",
                        messages=[
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        temperature=0.4
                    )

                    ai_response = (
                        response.choices[0].message.content
                    )

                    start = ai_response.find("{")
                    end = ai_response.rfind("}") + 1

                    if start == -1 or end == 0:
                        raise ValueError("Invalid AI response.")

                    plan_data = json.loads(
                        ai_response[start:end]
                    )

                    tasks = plan_data.get("tasks", [])

                    if not isinstance(tasks, list) or not tasks:
                        raise ValueError("No study tasks were generated.")

                    st.session_state.study_plan = tasks
                    st.session_state.study_plan_title = (
                        plan_data.get("plan_title", "My Study Plan")
                    )

                    st.session_state.study_plan_version += 1

                    st.success("Your study plan is ready!")

                except Exception as e:
                    st.error(f"Could not generate study plan: {e}")

    # Display generated plan
    if st.session_state.study_plan:

        st.divider()

        st.subheader(
            "🎯 " + st.session_state.get(
                "study_plan_title", "My Study Plan"
            )
        )

        completed = 0
        total = len(st.session_state.study_plan)

        for index, task in enumerate(st.session_state.study_plan):

            st.markdown(
                f"### {task.get('day', 'Day ' + str(index + 1))}"
            )

            st.write("**Topic:**", task.get("topic", "Not specified"))

            st.write(
                "**Activity:**",
                task.get("activity", "Not specified")
            )

            st.write(
                "**Duration:**",
                task.get("duration", "Not specified")
            )

            is_done = st.checkbox(
                "Mark as completed",
                key=(
                    f"study_{st.session_state.study_plan_version}_{index}"
                )
            )

            if is_done:
                completed += 1

            st.divider()

        st.subheader("📊 Your Study Progress")

        progress = completed / total if total else 0

        st.progress(progress)

        st.write(
            f"Completed: {completed} / {total} tasks"
        )

        if completed == total:
            st.success("🎉 Congratulations! You completed your study plan!")



elif page == "Add Internship":

    st.title("➕ Add New Internship")
    st.write("Enter the internship details below.")

    st.markdown("---")

    with st.form("internship_form"):

        company_name = st.text_input("Company Name")

        role = st.text_input("Internship Role")

        location = st.text_input("Location")

        internship_type = st.selectbox(
            "Internship Type",
            ["Remote", "On-site", "Hybrid"]
        )

        skills = st.text_input(
            "Required Skills",
            placeholder="Python, Java, SQL"
        )

        stipend = st.text_input(
            "Stipend",
            placeholder="Example: ₹10,000/month or Unpaid"
        )

        apply_url = st.text_input(
            "Application Link",
            placeholder="https://example.com"
        )

        submit = st.form_submit_button(
            "💾 Save Internship",
            use_container_width=True
        )

        if submit:

            if not company_name.strip() or not role.strip():
                st.error("Please enter Company Name and Role.")

            elif apply_url.strip() and not apply_url.strip().startswith(("https://", "http://")):
                st.error("Please enter a valid link starting with http:// or https://.")

            else:

                internship_data = {
                    "company_name": company_name.strip(),
                    "role": role.strip(),
                    "location": location.strip(),
                    "internship_type": internship_type,
                    "skills": skills.strip(),
                    "stipend": stipend.strip(),
                    "apply_url": apply_url.strip(),
                    "source": "Manual"
                }

                try:
                    response = supabase.table(
                        "internships"
                    ).insert(internship_data).execute()

                    if response.data:
                        st.success("Internship saved successfully!")
                        st.balloons()

                except Exception as e:
                    st.error(f"Unable to save internship: {e}")



elif page == "Application Tracker":

    st.title("📋 Application Tracker")
    st.write("Manage and track your internship applications.")

    st.markdown("---")

    # Add new application
    st.subheader("➕ Add New Application")

    with st.form("application_form"):

        student_name = st.text_input("Student Name")

        company_name = st.text_input("Company Name")

        internship_role = st.text_input("Internship Role")

        status = st.selectbox(
            "Application Status",
            ["Applied", "Interview", "Selected", "Rejected"]
        )

        notes = st.text_area("Notes")

        submit = st.form_submit_button(
            "Save Application",
            use_container_width=True
        )

        if submit:

            if not student_name.strip() or not company_name.strip() or not internship_role.strip():
                st.error("Please fill all required fields.")

            else:

                application_data = {
                    "student_name": student_name.strip(),
                    "company_name": company_name.strip(),
                    "internship_role": internship_role.strip(),
                    "status": status,
                    "notes": notes.strip()
                }

                try:
                    supabase.table("applications").insert(
                        application_data
                    ).execute()

                    st.success("Application saved successfully!")
                    st.rerun()

                except Exception as e:
                    st.error(f"Unable to save application: {e}")

    st.markdown("---")

    # Display applications
    st.subheader("📑 My Applications")

    try:
        response = supabase.table("applications").select("*").order(
            "created_at", desc=True
        ).execute()

        application_list = response.data

        if application_list:

            st.write(f"Total Applications: {len(application_list)}")

            for app in application_list:

                app_id = app["id"]

                with st.container(border=True):

                    st.subheader(
                        f"🏢 {app['company_name']}"
                    )

                    st.write("Student:", app["student_name"])
                    st.write("Role:", app["internship_role"])

                    st.write(
                        "Applied Date:",
                        app.get("application_date") or "Not available"
                    )

                    st.write(
                        "Current Status:",
                        app.get("status") or "Applied"
                    )

                    st.write(
                        "Notes:",
                        app.get("notes") or "No notes"
                    )

                    new_status = st.selectbox(
                        "Update Application Status",
                        ["Applied", "Interview", "Selected", "Rejected"],
                        index=[
                            "Applied", "Interview",
                            "Selected", "Rejected"
                        ].index(
                            app.get("status")
                            if app.get("status") in [
                                "Applied", "Interview",
                                "Selected", "Rejected"
                            ] else "Applied"
                        ),
                        key=f"status_{app_id}"
                    )

                    col1, col2 = st.columns(2)

                    with col1:
                        if st.button(
                            "Update Status",
                            key=f"update_{app_id}"
                        ):
                            try:
                                supabase.table("applications").update(
                                    {"status": new_status}
                                ).eq("id", app_id).execute()

                                st.success("Status updated!")
                                st.rerun()

                            except Exception as e:
                                st.error(f"Update failed: {e}")

                    with col2:
                        if st.button(
                            "Delete",
                            key=f"delete_{app_id}"
                        ):
                            try:
                                supabase.table("applications").delete().eq(
                                    "id", app_id
                                ).execute()

                                st.success("Application deleted!")
                                st.rerun()

                            except Exception as e:
                                st.error(f"Delete failed: {e}")

        else:
            st.info("No applications found. Add your first application!")

    except Exception as e:
        st.error(f"Unable to load applications: {e}")


elif page == "AI Assistant":

    st.title("🤖 AI Career Assistant")
    st.write("Ask me about internships, Python, skills, resumes, and placements!")

    # Create chat history
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    # Display previous messages
    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # Chat input
    user_question = st.chat_input("Ask your career question...")

    if user_question:

        # Save and display user message
        st.session_state.chat_history.append({
            "role": "user",
            "content": user_question
        })

        with st.chat_message("user"):
            st.markdown(user_question)

        # Generate AI response
        with st.chat_message("assistant"):
            with st.spinner("AI is thinking..."):

                try:
                    groq_client = Groq(
                        api_key=st.secrets["GROQ_API_KEY"]
                    )
                    internship_response = (
                        supabase.table("internships")
                        .select("*")
                        .order("created_at", desc=True)
                        .limit(30)
                        .execute()
                    )

                    internship_records = internship_response.data

                    internship_context = "\n".join([
                        f"Company: {item.get('company_name', 'N/A')}, "
                        f"Role: {item.get('role', 'N/A')}, "
                        f"Location: {item.get('location', 'N/A')}, "
                        f"Type: {item.get('internship_type', 'N/A')}, "
                        f"Skills: {item.get('skills', 'N/A')}, "
                        f"Stipend: {item.get('stipend', 'N/A')}, "
                        f"Apply link: {item.get('apply_url', 'N/A')}"
                        for item in internship_records
                    ])

                    if not internship_context:
                        internship_context = "No internships are currently listed in the database."

                    messages = [
                                   {
                                       "role": "system",
                                       "content": (
                                               "You are a helpful AI career assistant for engineering students.\n"
                                               "Give beginner-friendly guidance about internships, programming, "
                                               "skills, resumes, interviews and placements.\n\n"
                                               "Here are the internship records from the Supabase database:\n"
                                               + internship_context +
                                               "\n\nRecommend only internships listed in the database. "
                                               "Never invent company names or vacancies. "
                                               "If no matching internship exists, say so clearly."
                                       )
                                   }
                               ] + [
                                   {
                                       "role": message["role"],
                                       "content": message["content"]
                                   }
                                   for message in st.session_state.chat_history
                               ]

                    response = groq_client.chat.completions.create(
                        model="openai/gpt-oss-20b",
                        messages=messages,
                        temperature=0.7,
                        max_tokens=800
                    )

                    ai_answer = response.choices[0].message.content

                    st.markdown(ai_answer)

                    # Save AI response
                    st.session_state.chat_history.append({
                        "role": "assistant",
                        "content": ai_answer
                    })

                except Exception as e:
                    st.error(f"AI Assistant error: {e}")

    # Clear chat button
    if st.button("🗑️ Clear Chat"):
        st.session_state.chat_history = []
        st.rerun()