# ELEVORA - AI-Powered Student Success Platform

## 1. One-time setup (PowerShell)
```powershell
cd E:\ELEVORA
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```
If PowerShell blocks the activate script, run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## 2. Database (Supabase SQL Editor)
Run `sql/01_elevora_migration.sql` once (safe to repeat). Optional, read first:
`sql/02_optional_security_cleanup.sql`.

## 3. Google login (optional)
Supabase > Authentication > Providers > Google (enable) and
Authentication > URL Configuration > add `http://localhost:8501` to Redirect URLs.

## 4. Run
```powershell
streamlit run app.py
```
## 5. Tests
```powershell
pip install pytest reportlab
python -m pytest tests -q
```
