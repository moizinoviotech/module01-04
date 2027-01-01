# Setup Guide

## Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Copy .env.example to .env and add database / API credentials
uvicorn main:app --reload --port 8000
```

Check `http://localhost:8000/health`.

Without SerpAPI, DataForSEO, Ahrefs, GSC, GA, or Gemini keys, licensed metrics stay empty. That is expected.

## Database

Apply files in the order listed in `database/schema.sql`: `database/shared/crawler.sql`, then `database/features/`, then `database/migrations/`.

## Frontend

```powershell
cd frontend
npm install
npm run dev
```

## Tests

From the repo root (uses `pytest.ini`, `pythonpath = backend`):

```powershell
pytest
```
