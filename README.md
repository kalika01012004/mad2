# Examination Management Portal — V2

Minimalist full-stack web application (off-white, green, and teal theme) for managing courses, examinations, examiner slot schedules, student slot bookings, rubric evaluations, fault-tolerant background jobs, and PDF result scorecards.

## Tech Stack
- **Backend (`server/`):** Flask 3.1, Flask-SQLAlchemy, Flask-JWT-Extended, Flask-CORS, SQLite, Redis (with automatic in-memory TTL fallback), Celery (with local synchronous fallback), ReportLab
- **Frontend (`client/`):** Vue 3 (Vue CLI), Bootstrap 5, Chart.js, custom minimalist off-white/green/teal design system (`app/theme/minimal-sage.css`)

## Project Structure
- `server/` — Modular Flask API (`wsgi.py`), core settings & resilience middleware (`core/`), SQLAlchemy ORM entities (`database/`), fault-tolerant cache (`caching/`), Celery broker & jobs (`workers/`), versioned REST controllers (`api/v1/`), and local storage (`storage/`)
- `client/` — Vue 3 Single-File Components (`app/PortalShell.vue`, `app/views/*.vue`, `app/shared/*.vue`, `app/overlays/*.vue`), HTTP client (`app/network/httpClient.js`), and minimalist theme (`app/theme/minimal-sage.css`)

## Setup & Run

### Backend (Port 5000)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r server/requirements-server.txt
python server/wsgi.py
```

### Frontend (Port 8000)
```bash
cd client
npm install
npm run serve
```

### Production Build
```bash
cd client
npm run build
```
The built bundle in `client/build` is served automatically by `server/wsgi.py`.
