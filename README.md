# DocuSense

A multimodal RAG platform (mini NotebookLM). Upload documents, ask questions, get AI-generated answers.

## Prerequisites

Before running the project, install these manually:

- Python 3.11
- Redis — `brew install redis`
- Node.js v18+ — https://nodejs.org
- Ollama — https://ollama.com/download
  - After installing: `ollama pull llama3.2`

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

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/register` | Register a user |
| POST | `/auth/login` | Login, returns JWT |
| POST | `/documents/upload` | Upload a document |
| POST | `/documents/<id>/query` | Query a document |