import streamlit as st
from supabase import create_client
from groq import Groq
import requests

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
    # LOAD SAVED INTERNSHIP PROFILE
    student_id = st.session_state.get("internship_student_id")
    internship_profile = {}

    if student_id:
        try:
            response = (
                supabase.table("internship_profiles")
                .select("*")
                .eq("student_id", student_id)
                .execute()
            )

            if response.data:
                internship_profile = response.data[0]

        except Exception as e:
            st.warning(f"Unable to load internship profile: {e}")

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
        "My Profile",
        "Dashboard",
        "View Internships",
        "Live Internship Search",
        "Resume-Based Matching",
        "Skill-Based Recommendations",
        "Add Internship",
        "AI Assistant"
    ],
    index=0
)

st.sidebar.markdown("---")
st.sidebar.caption("Student Success Platform")


# MY PROFILE
if page == "My Profile":

    st.title("👤 My Internship Profile")
    st.write("Create and manage your personal internship profile.")
    st.markdown("---")

    # Student identification
    st.subheader("Student Identification")

    entered_id = st.text_input(
        "Enter your Student ID",
        key="internship_student_id_input",
        placeholder="Enter your unique Student ID"
    )

    if st.button("Continue to My Profile"):

        if not entered_id.strip():
            st.warning("Please enter your Student ID.")

        else:
            st.session_state["internship_student_id"] = entered_id.strip()
            st.rerun()

    # Load profile after student identification
    if "internship_student_id" in st.session_state:

        student_id = st.session_state["internship_student_id"]

        st.success(f"Student ID: {student_id}")

        try:
            response = (
                supabase.table("internship_profiles")
                .select("*")
                .eq("student_id", student_id)
                .execute()
            )

            profile = response.data[0] if response.data else {}

            if profile:
                st.info("Your existing profile has been loaded.")
            else:
                st.info("Welcome! Please create your internship profile.")

            st.markdown("---")
            st.subheader("Personal Information")

            with st.form("internship_profile_form"):

                full_name = st.text_input(
                    "Full Name",
                    value=profile.get("full_name") or ""
                )

                email = st.text_input(
                    "Email Address",
                    value=profile.get("email") or ""
                )

                phone = st.text_input(
                    "Phone Number",
                    value=profile.get("phone") or ""
                )

                college = st.text_input(
                    "College Name",
                    value=profile.get("college") or ""
                )

                department = st.text_input(
                    "Department",
                    value=profile.get("department") or ""
                )

                graduation_year = st.number_input(
                    "Graduation Year",
                    min_value=2025,
                    max_value=2040,
                    value=int(profile.get("graduation_year") or 2028)
                )

                st.markdown("---")
                st.subheader("Professional Information")

                skills = st.text_area(
                    "Technical Skills",
                    value=", ".join(profile.get("skills") or []),
                    placeholder="Python, Java, SQL, HTML"
                )

                preferred_roles = st.text_area(
                    "Preferred Internship Roles",
                    value=", ".join(profile.get("preferred_roles") or []),
                    placeholder="Python Developer, AI/ML Intern"
                )

                resume_url = st.text_input(
                    "Resume URL",
                    value=profile.get("resume_url") or "",
                    placeholder="Paste your resume link"
                )

                save_profile = st.form_submit_button(
                    "💾 Save Profile",
                    use_container_width=True
                )

                if save_profile:

                    if not full_name.strip():
                        st.error("Please enter your full name.")

                    else:

                        profile_data = {
                            "student_id": student_id,
                            "full_name": full_name.strip(),
                            "email": email.strip(),
                            "phone": phone.strip(),
                            "college": college.strip(),
                            "department": department.strip(),
                            "graduation_year": int(graduation_year),
                            "skills": [
                                s.strip()
                                for s in skills.split(",")
                                if s.strip()
                            ],
                            "preferred_roles": [
                                r.strip()
                                for r in preferred_roles.split(",")
                                if r.strip()
                            ],
                            "resume_url": resume_url.strip()
                        }

                        try:
                            supabase.table(
                                "internship_profiles"
                            ).upsert(
                                profile_data,
                                on_conflict="student_id"
                            ).execute()

                            st.success(
                                "Your internship profile was saved successfully! 🎉"
                            )

                            st.rerun()

                        except Exception as e:
                            st.error(f"Profile saving failed: {e}")

            # Display saved profile
            if profile:

                st.markdown("---")
                st.subheader("📋 Your Saved Profile")

                st.write("**Name:**", profile.get("full_name"))
                st.write("**Email:**", profile.get("email"))
                st.write("**Phone:**", profile.get("phone"))
                st.write("**College:**", profile.get("college"))
                st.write("**Department:**", profile.get("department"))
                st.write(
                    "**Graduation Year:**",
                    profile.get("graduation_year")
                )
                st.write(
                    "**Skills:**",
                    ", ".join(profile.get("skills") or [])
                )
                st.write(
                    "**Preferred Roles:**",
                    ", ".join(profile.get("preferred_roles") or [])
                )
                st.write("**Resume URL:**", profile.get("resume_url"))

        except Exception as e:
            st.error(f"Unable to load profile: {e}")



# Dashboard
if page == "Dashboard":
    if internship_profile:
        st.success(
            f"Welcome back, {internship_profile.get('full_name')}!"
        )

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
    st.write("Explore internships based on your saved profile.")

    # Load saved profile details
    saved_name = internship_profile.get("full_name", "Student")
    saved_roles = internship_profile.get("preferred_roles") or []

    st.success(f"Welcome, {saved_name}!")

    if saved_roles:
        st.subheader("🎯 Your Preferred Roles")
        st.write(", ".join(saved_roles))
    else:
        st.info("Add your preferred roles in My Profile.")

    st.markdown("---")

    if st.button("🔄 Refresh Internships"):
        st.rerun()

    try:
        response = (
            supabase.table("internships")
            .select("*")
            .order("created_at", desc=True)
            .execute()
        )

        internship_list = response.data or []

        if not internship_list:
            st.info("No internships available in the database yet.")

        else:
            st.success(
                f"{len(internship_list)} internships available!"
            )

            # Show matching internships first
            matching = []
            other_internships = []

            for item in internship_list:

                role_text = str(
                    item.get("role", "")
                ).lower()

                is_match = any(
                    preferred_role.lower().strip() in role_text
                    or role_text in preferred_role.lower().strip()
                    for preferred_role in saved_roles
                    if preferred_role.strip()
                )

                if is_match:
                    matching.append(item)
                else:
                    other_internships.append(item)

            if matching:
                st.subheader("⭐ Recommended For You")

                for item in matching:
                    with st.container(border=True):

                        st.subheader(
                            item.get("company_name") or "Company"
                        )

                        st.write("**Role:**", item.get("role", "Not specified"))
                        st.write("**Location:**", item.get("location") or "Not specified")
                        st.write("**Type:**", item.get("internship_type") or "Not specified")
                        st.write("**Stipend:**", item.get("stipend") or "Not specified")

                        apply_url = item.get("apply_url")

                        if apply_url:
                            st.link_button("Apply Now ↗", apply_url)

            if other_internships:
                st.markdown("---")
                st.subheader("📋 Other Available Internships")

                for item in other_internships:
                    with st.container(border=True):

                        st.subheader(
                            item.get("company_name") or "Company"
                        )

                        st.write("**Role:**", item.get("role", "Not specified"))
                        st.write("**Location:**", item.get("location") or "Not specified")
                        st.write("**Type:**", item.get("internship_type") or "Not specified")
                        st.write("**Stipend:**", item.get("stipend") or "Not specified")

                        apply_url = item.get("apply_url")

                        if apply_url:
                            st.link_button("Apply Now ↗", apply_url)

    except Exception as e:
        st.error(f"Unable to load internships: {e}")



elif page == "Live Internship Search":

    st.title("🌐 Live Internship Search")
    st.write("Internships selected automatically using your saved preferred roles.")

    # Get roles from the saved Internship Profile
    saved_roles = internship_profile.get("preferred_roles") or []

    if not saved_roles:
        st.warning("No preferred roles found. Please add roles in My Profile.")

    else:
        st.subheader("🎯 Your Saved Preferred Roles")

        for role in saved_roles:
            st.write("•", role)

        st.markdown("---")

        location = st.text_input(
            "Location",
            value="Bengaluru",
            key="live_search_location"
        )

        remote_only = st.checkbox(
            "Remote internships only",
            key="live_remote_only"
        )

        # Identify the current search settings
        search_key = (
            tuple(saved_roles),
            location.strip(),
            remote_only
        )

        # Search automatically on first visit or when refreshed
        if (
                "live_search_key" not in st.session_state
                or st.session_state.live_search_key != search_key
                or st.session_state.get("refresh_live_search", False)
        ):

            st.session_state.refresh_live_search = False
            all_jobs = []
            seen_jobs = set()

            headers = {
                "X-RapidAPI-Key": st.secrets["RAPIDAPI_KEY"],
                "X-RapidAPI-Host": st.secrets["RAPIDAPI_HOST"]
            }

            try:
                with st.spinner("Finding internships for your saved roles..."):

                    for role in saved_roles:

                        params = {
                            "query": f"{role} internship in {location}",
                            "num_pages": "1",
                            "country": "in",
                            "date_posted": "all"
                        }

                        if remote_only:
                            params["remote_jobs_only"] = "true"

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
                            jobs = api_data.get("jobs", [])
                        else:
                            jobs = api_data or []

                        for job in jobs:
                            job_id = job.get("job_id")

                            if job_id and job_id not in seen_jobs:
                                seen_jobs.add(job_id)
                                all_jobs.append(job)

                    st.session_state.live_jobs = all_jobs
                    st.session_state.live_search_key = search_key

            except Exception as e:
                st.error(f"Internship search failed: {e}")

        if st.button("🔄 Refresh Internships"):
            st.session_state.refresh_live_search = True
            st.rerun()

        # Display internships
        jobs = st.session_state.get("live_jobs", [])

        st.markdown("---")
        st.subheader("💼 Matching Internship Opportunities")

        if not jobs:
            st.info("No matching internships found. Try refreshing later.")

        else:
            st.success(f"{len(jobs)} internship opportunities found!")

            for index, job in enumerate(jobs):

                company = job.get("employer_name") or "Company not specified"
                job_role = job.get("job_title") or "Internship"

                job_location = job.get("job_city") or "Unknown city"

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
                        st.link_button("Apply Now ↗", apply_link)

                    if st.button(
                            "💾 Save Internship",
                            key=f"save_live_{job.get('job_id', index)}"
                    ):

                        try:
                            existing = (
                                supabase.table("internships")
                                .select("id")
                                .eq("apply_url", apply_link)
                                .limit(1)
                                .execute()
                            )

                            if apply_link and existing.data:
                                st.warning("This internship is already saved!")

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

                                st.success("Internship saved successfully!")

                        except Exception as e:
                            st.error(f"Could not save internship: {e}")


elif page == "Resume-Based Matching":
    # Load skills from saved internship profile
    if internship_profile:
        saved_skills = internship_profile.get("skills") or []

        st.subheader("Your Saved Skills")
        st.write(", ".join(saved_skills) if saved_skills else "No skills added yet.")
    else:
        saved_skills = []
        st.info("Please complete your Internship Profile first.")

    st.title("📄 Resume-Based Internship Matching")

    st.write("Upload your resume to find suitable internships.")

    uploaded_file = st.file_uploader(
        "Upload your resume (PDF)",
        type=["pdf"]
    )

    if uploaded_file is not None:

        from pypdf import PdfReader

        reader = PdfReader(uploaded_file)

        resume_text = ""

        for page_content in reader.pages:
            resume_text += page_content.extract_text() or ""

        if resume_text.strip():

            st.success("Resume uploaded and text extracted!")

            with st.expander("View extracted resume text"):
                st.write(resume_text)

            skills_database = [
                "python", "java", "c", "c++",
                "sql", "html", "css", "javascript",
                "machine learning", "data science",
                "artificial intelligence", "react",
                "django", "flask", "communication",
                "problem solving", "git", "cloud computing"
            ]

            resume_lower = resume_text.lower()

            extracted_skills = [
                skill for skill in skills_database
                if skill in resume_lower
            ]

            st.subheader("🎯 Skills Found in Your Resume")

            if extracted_skills:

                st.write(", ".join(extracted_skills))

                response = (
                    supabase.table("internships")
                    .select("*")
                    .execute()
                )

                internships = response.data
                matches = []

                for internship in internships:

                    internship_text = (
                        str(internship.get("role", "")) + " " +
                        str(internship.get("skills", ""))
                    ).lower()

                    matched = [
                        skill for skill in extracted_skills
                        if skill in internship_text
                    ]

                    if matched:
                        percentage = round(
                            len(matched) / len(extracted_skills) * 100
                        )

                        matches.append(
                            (internship, matched, percentage)
                        )

                matches.sort(
                    key=lambda item: item[2],
                    reverse=True
                )

                st.subheader("💼 Recommended Internships")

                if matches:

                    for internship, matched, percentage in matches:

                        st.markdown("---")

                        st.write(
                            "**Company:**",
                            internship.get("company_name", "Unknown")
                        )

                        st.write(
                            "**Role:**",
                            internship.get("role", "Not specified")
                        )

                        st.write(
                            "**Matching Skills:**",
                            ", ".join(matched)
                        )

                        st.progress(percentage / 100)

                        st.write(
                            f"**Skill Match: {percentage}%**"
                        )

                        link = internship.get("apply_url", "")

                        if link:
                            st.link_button("Apply Now", link)

                else:
                    st.info(
                        "No matching internships found in your database."
                    )

            else:
                st.warning(
                    "No recognized skills found. "
                    "Please check whether your PDF contains readable text."
                )

        else:
            st.warning(
                "Could not extract text. Please upload a text-based PDF."
            )


elif page == "Skill-Based Recommendations":

    st.title("🎯 Skill-Based Internship Recommendations")
    st.write("Internships recommended automatically using your saved profile skills.")

    # Get skills from saved Internship Profile
    saved_skills = internship_profile.get("skills") or []

    if not saved_skills:
        st.warning("No skills found. Please add your skills in My Profile first.")

    else:
        st.subheader("💡 Your Saved Skills")
        st.write(", ".join(saved_skills))

        st.markdown("---")
        st.subheader("🔍 Internships Matching Your Skills")

        try:
            response = (
                supabase.table("internships")
                .select("*")
                .execute()
            )

            internships = response.data or []
            matches = []

            for internship in internships:

                internship_text = (
                    str(internship.get("role", "")) + " " +
                    str(internship.get("skills", "")) + " " +
                    str(internship.get("company_name", ""))
                ).lower()

                matched_skills = [
                    skill for skill in saved_skills
                    if skill.lower().strip() in internship_text
                ]

                if matched_skills:
                    percentage = round(
                        len(matched_skills) / len(saved_skills) * 100
                    )

                    matches.append(
                        (internship, matched_skills, percentage)
                    )

            # Sort highest matching percentage first
            matches.sort(
                key=lambda item: item[2],
                reverse=True
            )

            if not internships:
                st.info("No internships are available in the database yet.")

            elif not matches:
                st.info(
                    "No internships currently match your saved skills. "
                    "Try adding more internships or updating your profile skills."
                )

            else:
                st.success(
                    f"Found {len(matches)} matching internships!"
                )

                for internship, matched_skills, percentage in matches:

                    with st.container(border=True):

                        st.subheader(
                            internship.get("role", "Internship")
                        )

                        st.write(
                            "🏢 Company:",
                            internship.get("company_name", "Not specified")
                        )

                        st.write(
                            "📍 Location:",
                            internship.get("location", "Not specified")
                        )

                        st.write(
                            "💡 Matching Skills:",
                            ", ".join(matched_skills)
                        )

                        st.progress(percentage / 100)

                        st.write(f"**Skill Match: {percentage}%**")

                        apply_url = internship.get("apply_url")

                        if apply_url:
                            st.link_button("Apply Now ↗", apply_url)

        except Exception as e:
            st.error(f"Unable to generate recommendations: {e}")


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