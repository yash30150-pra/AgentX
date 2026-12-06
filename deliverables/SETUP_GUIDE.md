# AgentX controlled local demo setup

This is the supported Windows development/demo path. It runs the current Vite
frontend and FastAPI backend against the existing guarded local PostgreSQL test
container. It is not a public deployment and does not run migrations or start a
worker.

## Prerequisites and one-time configuration

- Windows PowerShell 5.1 or later.
- Docker Desktop with the existing `agentx-test-db` container and loopback
  mapping `127.0.0.1:5433`.
- Python 3.13 and the existing `backend\.venv` with `backend\requirements.txt`
  installed.
- Node.js 20.19+ or 22.12+ and installed frontend dependencies (`npm ci` from
  `frontend\`).
- Locally configured `backend\.env` and `frontend\.env`. The launcher never
  creates or overwrites either file.

For a new checkout, install the documented dependencies once from the repository
root. Skip commands for environments already set up:

```powershell
Set-Location D:\EDITH
py -3.13 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Push-Location frontend
npm ci
Pop-Location
```

The launcher uses process-local `AGENTX_LOCAL_TEST_DATABASE_URL` for exactly
`agentx_test@127.0.0.1:5433/agentx_test`. If it is not already provided through
your approved local secret channel, the script prompts once with masked input.
Do not pass it as a command argument or enter it in shell history. This separate
variable is required because the existing `backend\.env` may contain a remote
`DATABASE_URL`; the launcher intentionally ignores and preserves that setting,
and rejects any alternate target. The backend file must also contain the Supabase project
`SUPABASE_URL`/publishable `SUPABASE_ANON_KEY`. Frontend
`VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` must match those backend public
settings. The launcher checks the database identity with a read-only query and
compares public configuration without displaying values. Gemini is optional for
viewing saved records; live generation needs a configured Gemini key and model.

If either local `.env` file is absent, copy its corresponding `.env.example`
manually, then configure it through your existing secure local workflow. Do not
paste credentials into chat or command arguments. Never use a service-role key
in the frontend. The launcher's backend environment is process-scoped `APP_ENV=test`; it maps
the secret-channel or hidden-prompt URL to the child process's `DATABASE_URL`,
restores the invoking shell's prior environment after launch, and the backend
guard still permits only the exact local test database. Never put this URL in
command history, source files, a frontend setting or chat.

## Start

From any directory in PowerShell:

```powershell
& D:\EDITH\scripts\start-local-demo.ps1
```

The script locates Docker, checks that the existing `agentx-test-db` is the
PostgreSQL 16 pgvector container bound only to `127.0.0.1:5433`, starts that
existing container if stopped, and verifies its exact database/user identity.
It then starts only missing AgentX services and checks backend liveness,
database connectivity and frontend response. A matching service previously
started and recorded by this launcher is reused when its process settings match.
Any untracked or unrelated listener causes a safe failure rather than a duplicate
or an attachment to a process with unknown configuration; it is left untouched.

Application URLs:

- Frontend: <http://127.0.0.1:5173>
- Backend health: <http://127.0.0.1:8001/api/v1/health>
- Database health: <http://127.0.0.1:8001/api/v1/health/database>
- Interactive API documentation: <http://127.0.0.1:8001/docs>

The development server logs are stored under
`%LOCALAPPDATA%\AgentX\local-demo\logs`. They are local files; review them
before sharing. The launcher does not print environment values.

Use the optional controlled-demo switches only when necessary:

```powershell
& D:\EDITH\scripts\start-local-demo.ps1 -EnableSandboxDemo
& D:\EDITH\scripts\start-local-demo.ps1 -EnableKnowledgeDemo -UseVerifiedGeminiModel
```

These are process-only overrides; they do not edit `.env`. Sandbox workflows
still require human approval. Knowledge chat requires both knowledge and
semantic-review flags and performs a live Gemini request only after the user
submits an explicitly consented question. Document deletion and all provider
read gates remain disabled. The second command selects the previously verified
`gemini-flash-lite-latest` model for that process only. Do not enable provider
reads without the already authorized credentials and exact grants.

The launcher never starts the continuous sandbox worker. This is intentional:
the existing test database may contain historical queue records. Do not start a
continuous worker against it. For one explicitly approved synthetic workflow, verify its exact approval and
workflow UUID, then invoke the guarded one-shot helper:

```powershell
& D:\EDITH\scripts\run-approved-workflow-once.ps1 -WorkflowId <reviewed-workflow-uuid>
```

It uses masked input if the local database URL is not already provided,
re-verifies the exact database/user, requires typing `EXECUTE`, disables
unrelated experimental gates, and runs only the supplied workflow once. Never
pass a production target or replay an uncertain/historical operation.

## Shutdown

```powershell
& D:\EDITH\scripts\stop-local-demo.ps1
```

Shutdown stops only backend/frontend PIDs recorded by the launcher after
checking executable path, process start time and command identity. Services
that were already running are not stopped. The database container and all
database records remain running and untouched.

Use `-CheckOnly` with the startup script to check local dependencies/config and
the database identity without starting application processes. It will not start
a stopped database container:

```powershell
& D:\EDITH\scripts\start-local-demo.ps1 -CheckOnly
```

## Docker Compose deployment candidate

The local Vite/FastAPI launcher above is distinct from the container candidate.
For Compose configuration, build, network boundaries, migrations, TLS limits
and deployment acceptance, use [the deployment guide](../docs/DEPLOYMENT.md).
Normal Compose startup also does not migrate or initialize checkpoint tables
and does not start the worker unless its explicit profile is requested.
