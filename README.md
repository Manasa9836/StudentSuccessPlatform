# INTERNSHIP AGENT - AI-Powered Internship Recommendation System

## 1. One-time setup (PowerShell)

```powershell
cd C:\Users\hp\PycharmProjects\InternshipAgent_New
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks the activation script, run once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 2. Database Setup (Supabase)

1. Create a project in Supabase.
2. Open Supabase SQL Editor.
3. Execute the required SQL queries to create the database tables.
4. Main tables:
   - `internship_profiles`
   - `internships`
   - `applications`

## 3. API Configuration

Create `.streamlit/secrets.toml` and configure your Supabase, Groq, and RapidAPI credentials.

Use your own API keys. Never upload the actual `secrets.toml` file to GitHub.

## 4. Run

```powershell
python -m streamlit run app.py
```

Open the local URL displayed in the terminal.

## 5. Features

- Student Profile Management
- Internship Dashboard
- View Internships
- Live Internship Search
- Skill-Based Recommendations
- Resume-Based Matching
- Add Internship
- Application Tracker
- AI Assistant

## 6. Technologies Used

- Python
- Streamlit
- Supabase
- Groq API
- JSearch API
- Git and GitHub
