# Examination Management Portal (V2)

Full-stack web application built with Flask, Vue 3, SQLite, Redis, and Celery.

## How to Run

Open a separate terminal in the project root for each service and run:

### Terminal 1: Backend

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r server/requirements-server.txt && python server/wsgi.py
```

### Terminal 2: Frontend

```bash
cd client && npm install && npm run serve
```

### Terminal 3: Redis

```bash
redis-server
```

### Terminal 4: Celery Worker

```bash
source .venv/bin/activate && cd server && celery -A workers.broker.celery_instance worker --loglevel=info
```

### Terminal 5: Celery Beat

```bash
source .venv/bin/activate && cd server && celery -A workers.broker.celery_instance beat --loglevel=info
```

## URLs

- **Frontend:** http://localhost:8000
- **Backend API:** http://127.0.0.1:5000

## Default Credentials

- **Admin:** `admin` / `admin@emp.edu` | Password: `admin123`
- **Examiner:** Created by Admin | Default password: `examiner123`
- **Student:** Self-registered on the login page

