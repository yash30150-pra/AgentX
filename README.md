# AgentX — The Autonomous Revenue Teammate

**Security status:** Phase 3A is incomplete. Authentication and ownership changes require migration, live Supabase verification, and cross-user PostgreSQL integration tests. Do not expose this application to untrusted users or the public internet.

The backend verifies bearer tokens with the configured Supabase Auth `/auth/v1/user` endpoint and checks issuer, audience, expiration, and subject. Set `SUPABASE_URL` and `SUPABASE_ANON_KEY` in `backend/.env`. The anon key is distinct from the private service-role key. Set the matching `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in `frontend/.env`; never put the service-role key there. Enable email sign-in and configure confirmation/redirect settings in Supabase Auth as appropriate.

Authenticated subjects map through the unique nullable `users.supabase_subject` field. A first-time identity creates a user; an email collision with an existing unmapped user fails with a conflict and requires manual review. Legacy records remain unlinked, never automatically assigned by matching email. Apply revision `20261202_01` only after verifying the target is a safe development database and reviewing migration SQL. The backend database role may bypass Supabase RLS, so application-level ownership filters remain necessary; review database RLS and private Storage policies before permitting any direct browser access.

Private Storage downloads are streamed with a configurable `DOCUMENT_MAX_DOWNLOAD_BYTES` limit (default 10 MiB); uploads retain their separate `DOCUMENT_MAX_UPLOAD_BYTES` limit. Document processing recovery, deletion, and database concurrency have not yet been verified for production use.

Document processing uses database-backed claim tokens and a lease (`DOCUMENT_PROCESSING_LEASE_SECONDS`, default 900), with a bounded number of claims (`DOCUMENT_PROCESSING_MAX_ATTEMPTS`, default 3). Reissuing the processing request can reclaim an expired lease; recognized transient failures have a configurable retry delay (`DOCUMENT_PROCESSING_RETRY_BACKOFF_SECONDS`, default 30). This is on-demand recovery, not a durable background queue; provider error classification still needs verification. Before applying the lease migration, stop all old application workers; older code cannot honor the fencing token. Deploy and restart only after migration. Do not apply migrations to an unidentified or production database.

Owner-scoped document deletion is disabled by default (`DOCUMENT_DELETION_ENABLED=false`). When explicitly enabled after security and Storage review, deletion marks the record `deleting`, removes the private Storage object, then deletes its database row and cascading chunks. A Storage failure leaves the record in `deleting` for explicit retry. Live Storage deletion and ambiguous-failure recovery are not yet verified.

The Workspace includes an experimental document-question mode, disabled by default with `KNOWLEDGE_CHAT_ENABLED=false`. It searches only the signed-in user's ready documents and returns validated source references or an insufficient-evidence response. Its integrated PostgreSQL tests mock Gemini; factual grounding, prompt-injection resistance, and live provider behavior are not yet verified. Keep this mode disabled for production until those checks and the remaining security review are complete.

Knowledge retrieval is bounded by `KNOWLEDGE_TOP_K` (default 5) and `KNOWLEDGE_MAX_DISTANCE` (default 0.4, cosine distance). These are configurable retrieval limits, not guarantees that retrieved evidence is relevant or non-conflicting. Unicode-normalized instruction checks, lexical overlap and simple numeric conflict detection cause conservative abstention in some cases, but controlled tests still reproduce an unrecognized injection and overlapping-but-irrelevant evidence. These checks can also reject legitimate content; they do not prove grounding or general prompt-injection resistance. Keep knowledge chat disabled until its gates are addressed.

An experimental sales workflow is available behind `SANDBOX_WORKFLOWS_ENABLED=false` by default. In an isolated local test environment only, setting it to `true` exposes a dashboard panel that proposes a sandbox CRM lead for review. Approval atomically queues a durable execution job. A separate worker claims the job and creates a database-backed sandbox lead; research is a labeled fixture and no real CRM or email service is contacted. Start the worker from `backend` with `.\.venv\Scripts\python.exe -B -m scripts.sandbox_worker` after setting the same **process-local** test database settings and `SANDBOX_WORKFLOWS_ENABLED=true` used by the isolated backend. The worker must remain running for automatic execution; it is not started by FastAPI. Use Ctrl+C to stop it. Manual resume remains an explicit recovery option.

Sandbox sales planning defaults to fixtures. Opting into Gemini sends the objective to Google. The planner can select research, qualification and CRM preparation, or direct CRM preparation. Both paths require separate human approval for the exact CRM action. In the AI Workspace, specialist planning can delegate a bounded sequence of local sales and support tools and display each step. Task and activity records retain the tool results. Ordinary chat can use the last eight eligible conversation messages, capped at 1,000 characters each.

The authenticated read-only provider endpoints default to disabled. Use HTTPS for credentials. For `POST /api/v1/research/search`, both `TAVILY_USER_SEARCH_ENABLED` and `TAVILY_RESEARCH_ENABLED` must be enabled. Supply the caller's key in `X-AgentX-Tavily-Key` and send a query with `confirm_external_transmission` set to true.

For `POST /api/v1/providers/{provider}/lookup`, supported providers are `hubspot` (company name and domain) and `resend` (email delivery event). An operator verifies the identity, external account, resource and credential scope before provisioning a grant. Set `PROVIDER_READ_GRANTS` to a server-side JSON list of objects containing `owner_id` (application user UUID), `provider`, `record_id` (string) and `credential_sha256` (lowercase SHA-256 hex digest of the provider key). Enable the matching `HUBSPOT_LOOKUP_ENABLED` or `RESEND_STATUS_ENABLED` gate only for an authorized integration exercise. The caller supplies the corresponding key in `X-AgentX-Provider-Key` and a JSON body containing `record_id` and `confirm_external_transmission: true`. Removing a grant and restarting all API processes revokes that local permission. Automated verification uses mocked providers.

When experimental document knowledge is enabled, the sandbox ticket panel can retrieve policy sources for human review. The lookup sends the owned ticket description to the embedding provider. Reading a passage, writing a resolution and approving it are separate operations.

Apply migrations through `20261203_06` only to the intended test database, then initialize its checkpoint schema using `.\.venv\Scripts\python.exe -B -m scripts.init_test_checkpoints` with `APP_ENV=test` and the guarded local database configuration. Initialization never runs automatically at startup and the script refuses other database targets. Revision `20261203_06` refuses to apply if sandbox company names already collide for an owner under `lower(btrim(company))`; it never merges or removes records. Review duplicates manually before attempting that migration on any other explicitly authorized target. New sandbox approvals expire after 24 hours; older workflows without an expiration fail closed. An owner can cancel a queued or claimed job before its execution transaction holds the job lock; after the transaction commits, cancellation reports a conflict and does not reverse the outcome. Workflows created before checkpoint integration have no checkpoint and cannot be resumed by this version.

After a sandbox CRM lead completes, its dashboard card can prepare a deterministic sandbox email draft. A separate approval binds the exact recipient, subject and body; the worker creates a persistent sandbox outbox entry after approval. The outbox does not send email. The sandbox remains disabled by default; checkpoint cleanup, sandbox support, live-provider security, and other controls remain incomplete.

The same card can propose an update to sandbox CRM notes. The update has its own approval and is rejected if the underlying lead changes before execution. Search and detail endpoints return only the signed-in owner's sandbox leads.

Sandbox support tickets can be created and viewed by their owner. An escalation proposal asks for a separate approval, then the worker changes the local ticket to `escalated` and records a generic human-review response. An owner may also write a resolution and submit it for separate approval; the worker checks the ticket version and records the supplied resolution in the local sandbox. No customer is contacted and no knowledge retrieval or independent correctness verification is claimed. Full support workflows and production authorization remain incomplete.

The guarded, read-only command `.\.venv\Scripts\python.exe -B -m scripts.inspect_test_checkpoints --min-age-hours 24` reports aged orphan candidates in the local test database without deleting any checkpoints. Candidate status is a point-in-time observation, not proof that deletion is safe.

Phase 1 establishes a secure foundation for AgentX's future autonomous sales and customer-support workflows. It includes a FastAPI API, Supabase-compatible PostgreSQL health check, Gemini test endpoint, and a React dashboard showing real service status.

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

## Phase 2 next steps

1. Define SQLAlchemy models and Alembic migrations for leads, tickets, approvals, and execution history.
2. Build LangGraph sales and support workflows with human-approval checkpoints.
3. Add Tavily research, CRM, Resend, and RAG integrations behind secure service interfaces.
4. Add workflow execution views and audit history to the dashboard.

## Phase 2 architecture

Phase 2 adds Supervisor, Sales, and Customer Support LangGraph nodes; PostgreSQL models and an Alembic migration for conversations, tasks, approvals, and tool logs; safe mock CRM/support tools; approval-gated external actions; and Agent/Conversation/Approval/Activity APIs. Authentication is not implemented yet, so do not expose this API publicly. Apply the non-destructive migration after validating your Supabase backup and network access:

```powershell
cd D:\EDITH\backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
```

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
