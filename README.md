# DocuSense

A multimodal RAG platform (mini NotebookLM). Upload documents, ask questions, get AI-generated answers.

## Prerequisites

Before running the project, install these manually:

- Python 3.11
- Redis — `brew install redis`
- Node.js v18+ — https://nodejs.org
- A free Groq API key — https://console.groq.com/keys (answers are generated with Groq's `llama-3.1-8b-instant`)

## Setup

1. Clone the repo and navigate to the project folder
2. Install Python dependencies:
```bash
   pip install -r requirements.txt
```
3. Copy the env file and fill in your secrets:
```bash
   cp .env.example .env
```

## Running the project

Open three terminals:

**Terminal 1 — Flask:**
```bash
python3 run.py
```

**Terminal 2 — Celery:**
```bash
celery -A app.tasks worker --loglevel=info --pool=solo
```

**Terminal 3 — Redis:**
```bash
redis-server
```
**Terminal 4 — Vue frontend:**
```bash
cd frontend
npm install
npm run dev
```

## Deploy

The backend (API + Celery worker) is described in `render.yaml`; the frontend is a static Vite build.

1. **Backend on Render:** *New → Blueprint*, point it at this repo. Fill in the `sync: false` variables: `FLASK_SECRET_KEY`, `JWT_SECRET_KEY`, `SQLALCHEMY_DATABASE_URI` (a Render Postgres URL), `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` (a Redis URL, e.g. Render Key Value), `GROQ_API_KEY`, and `CORS_ORIGINS` (your frontend URL).
2. **Frontend on Vercel:** import the repo with root directory `frontend`, and set `VITE_API_URL` to the Render API URL (see `frontend/.env.production.example`).
3. Open the frontend, register a user, upload a document and ask a question.

Free-tier Render services sleep when idle, so the first request after a pause can take about 30 seconds.

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/register` | Register a user |
| POST | `/auth/login` | Login, returns JWT |
| POST | `/documents/upload` | Upload a document |
| POST | `/documents/<id>/query` | Query a document |