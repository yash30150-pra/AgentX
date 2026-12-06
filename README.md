# AgentX — The Autonomous Revenue Teammate

**Team E.D.I.T.H. · Stop Answering. Start Executing.**

AgentX coordinates a Supervisor, Sales and Support specialists, source-bound analysis, explicit human approval and durable sandbox business execution. The nine-view interface includes Workspace, CRM/support management, private documents, approvals, execution history and observed dependency health.

**Release status:** controlled v1.0 candidate, not a public production release. Authentication, owner-scoped persistence, conservative reconciliation and contract-level knowledge/provider integrations are implemented. Experimental gates remain disabled by default; real email and live external mutations are not enabled. Current evidence and the remaining operator checks are in [release acceptance](deliverables/RELEASE_ACCEPTANCE.md). Older progress entries are historical, not current instructions.

Supabase Auth subjects map through the unique `users.supabase_subject`; an email collision never silently adopts legacy records. The backend verifies bearer identity and applies ownership filters even where its database role bypasses RLS. Use matching backend `SUPABASE_URL`/`SUPABASE_ANON_KEY` and frontend `VITE_SUPABASE_URL`/`VITE_SUPABASE_ANON_KEY`. Publishable/anon browser keys are public, not service-role credentials. Never put privileged keys in frontend variables, images or Git. No secrets are needed to run the disposable smoke harness.

Documents use private Storage, streamed size limits, five-format extraction, bounded chunks/vectors, owner-scoped retrieval and source validation. Processing uses leases/fencing and bounded on-demand retries, not a background document queue. Deletion is separately gated and compensating; live Storage deletion remains pending. Knowledge requires explicit transmission consent and independent semantic review; it can abstain and does not provide a general prompt-injection guarantee. Live positive policy evidence and synthetic/adversarial test evidence are distinguished in the acceptance reports.

Sandbox workflows use fixture research or constrained Gemini planning, exact-action approvals and a durable PostgreSQL queue. The worker performs only authorized local sandbox changes and simulated outbox creation. Three attempts, bounded backoff, stale-record checks, fencing and outcome verification prevent blind replay. Uncertain outcomes require review. Provider read adapters require explicit consent and, for private records, owner/record/credential grants; HubSpot live acceptance remains externally blocked. Availability is observed, never inferred from API-key presence.

For an isolated release verification on Windows:

```powershell
Set-Location D:\EDITH
.\scripts\deployment-smoke-test.ps1
```

The harness creates a unique internal TLS PostgreSQL/pgvector environment, builds current images, migrates only that guarded disposable database, initializes checkpoints, verifies synthetic approved outcomes and worker restart, then removes only its resources. It does not touch `agentx-test-db` or remote databases and does not verify live Supabase browser sign-in. See [deployment instructions](docs/DEPLOYMENT.md) before running any other Compose or migration command.

## Stack

- Backend: Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, Psycopg 3, Alembic, LangGraph
- AI: official `google-genai` SDK (Gemini)
- Frontend: React, Vite, Tailwind CSS, Lucide React
- Infrastructure: PostgreSQL/Supabase, Redis-ready configuration, HTTPX

## Structure

```
backend/                 FastAPI service
  app/api/routes/        Health and Gemini API routes
  app/core/              Environment settings and database utilities
  app/services/          Gemini service
frontend/                Vite React dashboard
```

## Prerequisites

Install Python 3.13, Node.js/npm, and Git. All commands below are Windows PowerShell commands from `D:\EDITH`.

## Setup

### Backend

```powershell
Copy-Item backend\.env.example backend\.env
py -3.13 -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
cd backend
uvicorn app.main:app --reload --port 8000
```

Open [Swagger documentation](http://localhost:8000/docs). Leave `DATABASE_URL`, `GEMINI_API_KEY`, and `GEMINI_MODEL` blank until you have valid credentials.
The checked-in OpenAPI JSON specification is `backend/openapi.json`. Regenerate it from the backend directory with:

```powershell
.\.venv\Scripts\python.exe -c "import json; from pathlib import Path; from app.main import app; Path('openapi.json').write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')"
```

### Frontend

In a second PowerShell window:

```powershell
Copy-Item frontend\.env.example frontend\.env
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Configuration

Edit `backend/.env` (this file is ignored by Git):

- `DATABASE_URL`: Your Supabase PostgreSQL connection string. Standard `postgresql://...` values are converted automatically to the SQLAlchemy Psycopg 3 driver and use SSL.
- `GEMINI_API_KEY`: Your Gemini API key.
- `GEMINI_MODEL`: A model available to that API key. Check availability in Google AI Studio or using the official Gemini API model-listing documentation, then set the exact model name here.
- `GEMINI_TIMEOUT_MS`: Per-request Gemini SDK timeout in milliseconds, default `30000`; embedding retries can make total operation time longer than a single request.
- `GEMINI_GENERATION_MAX_RETRIES`: Bounded generation retries for temporary provider or network failures, default `2` (maximum `2`); invalid requests and authentication errors are not retried. Retry backoff is bounded, but total time includes each request timeout.

No database schema is created at startup. `GET /api/v1/health/database` runs an actual `SELECT 1`, reporting connected only after it succeeds.

## Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/` | API welcome/status |
| GET | `/api/v1/health` | API health |
| GET | `/api/v1/health/database` | Real PostgreSQL `SELECT 1` check |
| POST | `/api/v1/ai/test` | Gemini test, body: `{ "prompt": "Introduce yourself as AgentX" }` |

## Troubleshooting

- **Database disconnected:** Add a valid Supabase `DATABASE_URL`, ensure the project allows your network, and check its password. The API never returns the connection string.
- **Gemini test returns 503:** Set both `GEMINI_API_KEY` and `GEMINI_MODEL` in `backend/.env`, then restart FastAPI.
- **Gemini test returns 502:** Verify model access and API-key permissions; use a model listed for your account.
- **Dashboard API unavailable:** Start FastAPI on port 8000, or set `VITE_API_BASE_URL` in `frontend/.env` and restart Vite.

## Integrated execution architecture

Supabase-authenticated requests map to owned users/conversations/tasks. LangGraph coordinates validated bounded plans and specialist tools. Proposed sandbox mutations bind exact payloads, source evidence and target versions to separate human approvals. A fenced durable worker verifies the business outcome before reporting completion. Reconciliation repairs only proven bookkeeping; ambiguous execution never authorizes replay. [Technical documentation](deliverables/TECHNICAL_DOCUMENTATION.md) and [the release acceptance report](deliverables/RELEASE_ACCEPTANCE.md) distinguish sandbox, live-read, mocked and operator-reported evidence.

Phase 3 verification controls

Knowledge chat requires both KNOWLEDGE_CHAT_ENABLED and KNOWLEDGE_SEMANTIC_REVIEW_ENABLED. Both default to false. Semantic review makes a separate Gemini call over the question, candidate answer and bounded retrieved evidence. It checks entailment, relevance, completeness, conflicting evidence and document instructions. Malformed verdicts and provider failures abstain. This is an experimental model review boundary. Held-out adversarial evaluation with live generation remains required before enabling knowledge chat.

Checkpoint cleanup runs only against the guarded isolated test database. From backend, with the existing process-local test configuration, run `.\.venv\Scripts\python.exe -B -m scripts.cleanup_test_checkpoints` for a dry run. Applying requires explicit reviewed UUID selections using `--apply --thread-id UUID`. Locks have short timeouts so busy creation or execution transactions cause the operation to fail safely. Existing workflow threads and recent checkpoints are retained.

The consolidated manual prerequisite for live provider acceptance is an authorized test account with a Tavily research key, a HubSpot company ID and read-scoped credential, and an existing Resend email ID and read-scoped credential. The HubSpot and Resend records require server-side grants binding the application user, provider, record and credential fingerprint. Use the authenticated form for credentials. Provide only the non-secret account identity, record IDs and authorization scope through project coordination. Enable provider gates only for the controlled read exercise. Existing adapter tests use synthetic credentials and mocked provider responses.


Workspace task progress

The Workspace creates its conversation before sending chat, then reads persisted task progress while execution runs. It checks every two seconds for up to 150 reads, with a ten-second timeout per read. Refresh progress restarts checks after a pause or network error. Reopening a conversation loads its newest 20 tasks.

Authenticated task routes include GET /api/v1/agent/tasks?conversation_id=UUID, GET /api/v1/agent/tasks/{task_id}, and POST /api/v1/agent/tasks/{task_id}/reconcile. Every route verifies application-user ownership. Reconciliation uses the executing request's PostgreSQL advisory lock to reject active work. Tracked abandoned tasks become interrupted and retain their partial results. Legacy tasks require manual review. Reconciliation never replays a tool. Planned chat reserves an additional PostgreSQL connection throughout its synchronous request, including final summarization.


Evidence-aware Workspace execution

Record-based specialist steps require matching owned sandbox-read dependencies. Empty or unavailable required records create a persisted skipped step with a reason. The planner can declare requires_records_from for direct read dependencies. The executor also enforces record-source requirements for ticket classification, lead qualification and drafting, independently of model output. Supervisor review may consider partial or empty evidence, while skipped tools produce no execution record. Progress shows processed, completed, skipped, failed and review-only counts separately.

Sandbox-derived analysis carries source record IDs. Mock CRM search remains labeled MOCK and cannot act as a sandbox record source. Classification is a keyword heuristic and qualification may report insufficient evidence. The Workspace supports safe Markdown headings, lists, emphasis, HTTP(S) links, tables, quotes and fenced code. HTML and remote images remain escaped text. Final answers appear in the conversation, with a saved-task fallback when the corresponding message is absent from loaded history.


Workspace sandbox action proposals

Completed analyses with recorded sandbox reads can open a proposal panel in task progress. Choose a retrieved lead or ticket, provide the exact intended change and rationale, and explicitly request a proposal. Preparing a proposal does not approve it. Review the exact action payload before approving or rejecting. Approval uses the existing durable worker queue. Email creates a simulated sandbox outbox entry.

The authenticated sandbox-gated endpoints are POST and GET /api/v1/agent/tasks/{task_id}/proposals. POST requires a UUID Idempotency-Key and confirm_proposal=true, action, target_id and rationale. Supported actions are update_lead (notes), prepare_email (recipient), escalate_ticket and resolve_ticket (resolution). The backend verifies source read-execution evidence and current target ownership/freshness. Stale or truncated evidence requires refreshed analysis. The panel restores the 20 newest linked proposals and polls at most 100 times before requiring a manual refresh. Existing live external mutations remain disabled.


Worker diagnostics and targeted checks

Worker failure logs include safe job/workflow/operation IDs, attempt counts, HTTP status, category and retryability. Permanent approval, ownership, validation and record-version conflicts stop without automatic replay. Transient failures retain bounded backoff and three attempts. Keep background demo workers stopped while running queue integration tests on the same isolated database. For targeted execution with the existing isolated environment configured, use scripts.sandbox_worker --once --workflow-id UUID. Terminal jobs are not claimed again. scripts.inspect_worker_operation --operation-id UUID verifies a CRM operation read-only and refuses other database targets. Older identifier-free logs cannot reliably identify the affected job or original reason.


Knowledge pipeline acceptance

Uploads accept PDF, DOCX, UTF-8 TXT/CSV and XLSX through the existing private-storage ingestion flow. The server checks size, declared type, text encoding or Office archive structure, generates storage paths and preserves checksums. Processing remains synchronous, leased and retry-bounded. Scanned PDFs require external OCR support that this application does not provide.

Knowledge mode routes Supervisor, Sales and Support questions to the same owner-scoped, read-only document tool. It returns verified excerpts and citations, or abstains. It does not execute business actions. Final source revalidation rejects sources deleted, changed or no longer ready/owned during generation. Citation viewers retrieve authorized current chunks. Existing sandbox proposals still require separate record evidence and approval.

Knowledge and deletion gates remain disabled by default. The existing private test-bucket TXT upload/ready processing was operator-verified; genuine Gemini verification returned five policy facts with a matching citation under a process-local gemini-flash-lite-latest override and gemini-embedding-2/768. The consolidated lifecycle/HTTP pass verified all five formats, duplicate races, bounded retries, deletion compensation, source revocation, specialist routing and persisted answers/errors with fixture Storage/providers and synthetic verified identities. Live browser sign-off remains pending because automation could not initialize; live Storage deletion was not executed. See [the knowledge acceptance report](deliverables/KNOWLEDGE_ACCEPTANCE.md) for exact evidence, remaining browser steps and temporary credential cleanup. Limited synthetic evaluations do not establish general grounding accuracy, injection resistance or production readiness. Keep the feature disabled beyond controlled acceptance.


External provider evidence in Workspace

The existing Web Research and Provider record lookup now live inside AI Workspace. HubSpot and Resend require exact owner/record/credential-fingerprint grants; Tavily requires its research gates and query consent. Credentials stay in masked request-only inputs and headers, clear before transmission, and are not persisted. Optional specialist review requires separate consent to send the selected query/evidence to Gemini and save the review. POST /api/v1/providers/{provider}/analyze uses existing authorized reads and Gemini structured output; it returns attributable quotations and fixed review-only suggestions, never mutation permission. Saved snapshots retain provider/source labels and capture time when reopened. External evidence cannot replace verified sandbox-record evidence for proposals or bypass approval.

Controlled contracts/security passed 34 backend tests and 12 frontend tests. Previous operator live Tavily/Resend acceptance is retained; new specialist review is mocked-contract verified only, and HubSpot live acceptance remains blocked by its signup website requirement. No replacement accounts or credentials are required to finish implementation. Existing provider defaults remain disabled. See [provider acceptance and manual configuration/cleanup](deliverables/PROVIDER_ACCEPTANCE.md) for precise limits and outstanding browser checks. No real email sending or external CRM mutation is enabled.


Core backend operational acceptance

The controlled backend now has conservative owned workflow reconciliation at POST /api/v1/sandbox/workflows/{id}/reconcile, aligned terminal states and shared worker/manual-resume retry fencing. Unknown outcomes require review; reconciliation never replays a tool. Queue status reports owned retries/expired leases and observed worker connection presence, which is not a responsiveness guarantee. GET /api/v1/health is liveness; GET /api/v1/health/readiness checks actual dependencies and returns 503 when required readiness is absent. Provider availability is not inferred from keys or feature flags.

Full isolated regression passed 300 distinct backend tests and eight affected frontend tests, plus builds, compilation, Alembic compatibility/model checks and current Docker image compilation. No migration or continuous worker was started. [The consolidated operational report](deliverables/BACKEND_OPERATIONAL_ACCEPTANCE.md) contains requirement classifications, limitations and the single remaining application-wide manual acceptance checklist. Core controlled-sandbox contracts are ready for final frontend integration; production rollout, live Storage deletion, new authenticated browser/review acceptance and HubSpot remain separate gates. Knowledge, deletion, provider and live-mutation restrictions remain unchanged.
