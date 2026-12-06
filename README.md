# AgentX — The Autonomous Revenue Teammate

**Team E.D.I.T.H. · Stop Answering. Start Executing.**

AgentX is a controlled-release revenue operations application. Its nine-view
React interface coordinates Supervisor, Sales and Support work, presents
source-bound evidence, and requires human approval for consequential sandbox
actions.

## Release status

AgentX is a **controlled local release candidate**, not a public production
release. Authentication, owner-scoped persistence, durable sandbox recovery and
the application-wide Light/Dark/System Default theme are implemented. Experimental
capabilities remain disabled by default; real email and live external business
mutations are disabled. The exact evidence and remaining gates are in
[release acceptance](deliverables/RELEASE_ACCEPTANCE.md).

## Security boundaries

- Supabase Auth identity is mapped to an application user; backend ownership
  checks remain in force independently of database RLS.
- Sandbox proposals bind the exact payload and source evidence to a required
  human approval. Approval/queueing is distinct from a verified committed
  outcome.
- A separate worker executes approved local sandbox work and creates simulated
  records/outbox entries. A simulated email is not delivered; external CRM
  writes and real email sending remain disabled.
- Knowledge chat, semantic review, private document deletion and provider reads
  are gated. Knowledge transmission requires explicit user consent. Provider
  evidence is read-only and cannot authorize mutations.
- Never put service-role keys, database URLs, Gemini keys or provider secrets in
  browser variables, images, Git, chat or command arguments. Browser Supabase
  publishable/anon keys are public but must match the backend project.
- The launcher uses only the existing guarded `agentx-test-db` target and never
  starts a continuous worker against historical queue records.

These controls do not establish public production readiness or general
prompt-injection resistance. Private Storage deletion, authorized live provider
specialist review and HubSpot signup acceptance remain pending. Signed-in
container acceptance is conditional on the deployment target; public production
certification is deferred.

## Windows local startup

Configure the existing ignored `backend\.env` and `frontend\.env` as described
in the [setup guide](deliverables/SETUP_GUIDE.md). The launcher prompts for the
isolated test database URL using masked input if it is not already provided
through an approved local secret channel. It ignores and preserves any
`DATABASE_URL` in `backend\.env`, which may be remote.

```powershell
& D:\EDITH\scripts\start-local-demo.ps1
```

Frontend: <http://127.0.0.1:5173>

Backend health: <http://127.0.0.1:8001/api/v1/health>

API docs: <http://127.0.0.1:8001/docs>

The script refuses non-test DB targets and untracked listeners, verifies the
isolated DB identity and matching Supabase public configuration, starts only
its managed API/frontend processes, and performs no migration/checkpoint
initialization. It does not start a worker. Shut down only launcher-owned
processes:

```powershell
& D:\EDITH\scripts\stop-local-demo.ps1
```

Sandbox and knowledge demo gates require explicit process-only switches. For an
approved synthetic workflow, use
`scripts/run-approved-workflow-once.ps1` with its exact workflow UUID; it
revalidates the database and requires interactive confirmation. Do not replay an
uncertain or historical operation. See the [demonstration runbook](deliverables/DEMO_GUIDE.md).

## Architecture and technology

- **Frontend:** React 19, Vite, Tailwind CSS 4 and Lucide React. The theme
  preference is local to the browser and supports Light, Dark and System
  Default.
- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, Psycopg 3,
  Alembic and LangGraph.
- **Data and identity:** PostgreSQL 16/pgvector, Supabase Auth and private
  Storage; conversation, task, approval and sandbox data is owner-scoped.
- **AI:** official Google GenAI SDK (Gemini), with configurable generation and
  embedding models.
- **Container candidate:** Docker Compose, nginx proxy, isolated PostgreSQL
  TLS smoke harness. This is not a public deployment.

LangGraph plans bounded specialist steps. Required record evidence is enforced
by the executor; missing evidence can skip a step. Exact sandbox actions require
approval and a separately supervised durable worker. Fencing and conservative
reconciliation prevent blind retries. The outbox and CRM/ticket records are
local sandbox data.

## API and operator documentation

FastAPI's interactive API reference is available at `/docs`; the checked
contract is [backend/openapi.json](backend/openapi.json). For container
configuration and target boundaries see [deployment guide](docs/DEPLOYMENT.md).
Detailed architecture and feature limits are in
[technical documentation](deliverables/TECHNICAL_DOCUMENTATION.md).

Other evidence:

- [Controlled-release acceptance and operator gates](deliverables/RELEASE_ACCEPTANCE.md)
- [Knowledge acceptance](deliverables/KNOWLEDGE_ACCEPTANCE.md)
- [Provider acceptance](deliverables/PROVIDER_ACCEPTANCE.md)
- [Backend operational acceptance](deliverables/BACKEND_OPERATIONAL_ACCEPTANCE.md)

The retained regression baselines are 300 backend tests and 41 frontend tests.
Latest native frontend production build and four-width synthetic theme/layout
verification passed. Existing disposable Docker deployment evidence is retained;
the latest theme-specific container runtime and signed-in container acceptance
remain pending.
