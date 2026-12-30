# Setup Guide

## Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Edit .env with your database / Supabase credentials
uvicorn main:app --reload --port 8000
```

Check `http://localhost:8000/health`.

## Database

Run the SQL files in `database/shared/` first, then `database/features/`, or use `database/schema.sql`
as the reference for the load order. Additional migrations go in `database/migrations/`.

## Frontend

Run the Module 01 Keyword Research workspace from the existing Vite app:

```powershell
cd frontend
npm install
npm run dev
```

## Tests

```powershell
pytest tests
```
