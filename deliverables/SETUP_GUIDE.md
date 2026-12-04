# Local demonstration setup

Use the existing isolated PostgreSQL test database and previously configured Supabase Auth project. Do not point this demo at a remote database. The guarded database target is `127.0.0.1:5433`, database and user `agentx_test`; obtain its password from your local test configuration without sharing it. The database must already have migrations through `20261203_06` and the checkpoint schema. Do not initialize or migrate an unidentified target.

In each of two PowerShell windows, set `APP_ENV=test`, `AGENTX_ISOLATED_POSTGRES_TESTS=1`, `SANDBOX_WORKFLOWS_ENABLED=true`, and `DATABASE_URL` to the guarded local connection URL, without printing it. In the first, from `D:\EDITH\backend`, run `.\.venv\Scripts\python.exe -B -m uvicorn app.main:app --port 8001`. In the second, from the same directory, run `.\.venv\Scripts\python.exe -B -m scripts.sandbox_worker`. The worker must stay running.

From `D:\EDITH\frontend`, set `VITE_API_BASE_URL=http://localhost:8001/api/v1` and run `npm run dev`. Open the displayed Vite URL and sign in with the configured Supabase test account. Backend `.env` must have matching Supabase URL and publishable key; frontend `.env` needs the corresponding public Vite settings. Never place service-role or database secrets in frontend variables.

Optional Gemini generation override in the backend process: `$env:GEMINI_MODEL='gemini-flash-lite-latest'`. This is not required for fixture planning. Services and credentials must already be configured; do not run migrations on a remote database.
