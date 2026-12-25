# AI Recruiter

A recruitment tool in Django: upload resumes, score them against open positions, generate interview questions from each resume, and record how the interview went.

- **Upload** PDF, DOCX or TXT resumes. Name, contact details, experience, skills and likely role are read automatically.
- **Filter** by position, skills, experience, status and match score.
- **Generate questions** about the candidate's own skills and projects, and about skills the job needs that the resume lacks.
- **Interview**: rate answers from 1 to 5 and keep notes.
- **Reports** by status, position and rating.
- **Roles**: Admin (everything, including users), HR (recruiting) and Manager (view, interview, reports).

## Run

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS and Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser  # your Admin account
python manage.py seed_demo        # optional: fictional positions and candidates
python manage.py runserver
```

Open http://127.0.0.1:8000.

## Test

```bash
python manage.py test
```

## Configuration

Copy `.env.example` to `.env`. SQLite is the default; set `DB_ENGINE=mysql` and the `DB_*` values for MySQL. For a public deployment set `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`, use HTTPS, and serve `static/` with your web server. The pages load Tailwind from its CDN, which suits a demo; build the CSS for production.

## How matching works, and its limits

Parsing and scoring are keyword rules, not a trained model. The match score is the share of the position's required skills found on the resume. A person should make every hiring decision: an unusual layout or wording can hide a skill.

Resumes are personal data. They are stored under `media/`, only signed-in staff can download them, and deleting a candidate deletes the file.
