# Mueen Platform

Mueen Platform is a web-based educational and career guidance application built with **Flask**, **SQLAlchemy**, **Flask-JWT-Extended**, **Flask-Login**, and the **Google Gemini API**. It helps students explore learning styles, personality traits, interests, skills, academic majors, and career recommendations through interactive assessments and a personalized dashboard, with bilingual support (`en` / `ar`).

## Key Features

- **Assessments & Guidance Modules:** Learning style quiz, personality assessment, interests assessment, skills selection, major selection, career recommendations, and personalized study tips.
- **Authentication & Role Management:** User registration, email verification, password reset, JWT and session-based authentication, and role-based access (`student` and `admin`).
- **Bilingual Support (EN / AR):** Dynamic language preference storage per user and session with `ltr` / `rtl` layout direction support backed by frontend translation assets (`i18n.js` and locale JSON files).
- **Admin & Feedback Tools:** Administrative routes, user feedback handling, and configurable monthly/yearly assessment attempt limits.

## Tech Stack

- **Backend:** Python, Flask, Flask-SQLAlchemy, Flask-Migrate, Flask-Login, Flask-JWT-Extended, Flask-Mail, Flask-CORS, Werkzeug
- **Database:** SQLite (file-based; configurable via `DATABASE_URL` or `SQLALCHEMY_DATABASE_URI`)
- **AI & Data:** `google-generativeai` (Gemini API), pandas, numpy, scikit-learn, transformers, torch
- **Testing:** pytest, pytest-flask

## Project Structure

- `app.py` — Application factory (`create_app`), blueprint registration, database initialization, language/direction handling, and page routes.
- `config.py` — Environment configuration classes (`DevelopmentConfig`, `ProductionConfig`, `TestingConfig`) and SQLite path normalization.
- `.env.example` — Template for required environment variables.
- `requirements.txt` — Python dependencies.
- `models.py` — Database models (`User`, `Admin`, etc.).
- `auth.py`, `admin.py`, `dashboard.py`, `email_service.py`, `feedback.py`, `data_loader.py` — Core service and route modules.
- `learning_styles.py`, `personality_analyzer.py`, `interests_assessment.py`, `skills_selection.py`, `major_selection.py`, `career_recommendations.py`, `assessment_limits.py` — Assessment and recommendation modules.
- `static/` & `templates/` — Frontend assets and HTML templates (such as `base.html`, `dashboard.html`, and assessment pages).
- `CONSOLE_ERRORS_FIX.md`, `DELETE_ACCOUNT_FIX.md` — Technical notes and bug-fix documentation.

## Local Setup & Installation

1. **Clone or extract the project:**

git clone https://github.com/Sarah-selmi/Mueen-Platform.git
cd Mueen-Platform

2. **Create and activate a virtual environment:**

Open Command Prompt or PowerShell in the project folder:

python -m venv venv
venv\Scripts\activate
venv\Scripts\Activate.ps1

3. **Install Python dependencies:**

From the activated virtual environment in the project root:

pip install -r requirements.txt

4. **Configure environment variables:**

Copy `.env.example` to `.env` and update the values for your environment:

copy .env.example .env
Copy-Item .env.example .env

Key settings in `.env`:
- `FLASK_APP=app.py` and `FLASK_ENV=development`
- `SECRET_KEY` and `JWT_SECRET_KEY`
- `DATABASE_URL` (defaults to `sqlite:///mueen.db`; `sqlite:///instance/mueen.db` is also used in local setups)
- `GEMINI_API_KEY` (must be valid and active, with internet access for AI features)
- Optional email/SMTP settings (`MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`, `MAIL_SUPPRESS_SEND`) for verification and password reset emails
- Optional language/auth settings (`PREFERRED_DEFAULT_LANGUAGE`, `DISABLE_JWT_AUTH`, `JWT_FALLBACK_USER_ID`, `JWT_FALLBACK_ROLE`)

5. **Run the application:**

From the activated virtual environment in the project root:

python app.py

6. **Open in browser:**

Navigate to `http://localhost:5000` (or the port specified by `PORT`).

## Troubleshooting & Notes

- **Site does not load:** Make sure the virtual environment is active and all packages from `requirements.txt` are installed; check the terminal running `python app.py` for errors.
- **Database issues:** SQLite is file-based and requires no separate database server; verify your database path/URI in `.env`.
- **AI features returning fallbacks:** Verify that `GEMINI_API_KEY` is set and active, `google-generativeai` is installed, and an active internet connection is available.
- **Language switching issues:** Verify that `i18n.js` and the locale JSON files are intact and unmodified.
- **Frontend structure:** Keep `static/` and `templates/` organized and avoid renaming core templates such as `base.html`, `dashboard.html`, and assessment pages.
