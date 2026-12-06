# AgentX technical documentation

AgentX is a controlled-release B2B revenue teammate that combines an authenticated dashboard, specialized agents and approval-controlled sandbox operations. Its nine-view React application includes an application-wide Light, Dark and System Default appearance system; the browser-local preference does not affect backend state.

**Technology stack:** React 19, Vite, Tailwind CSS 4 and Lucide React; FastAPI, Pydantic v2, SQLAlchemy 2, Alembic and Psycopg 3; PostgreSQL 16/pgvector; Supabase Auth/private Storage; official Google GenAI SDK; LangGraph/PostgreSQL checkpoints; Docker Compose for isolated release verification.

```mermaid
flowchart LR
  UI[React dashboard and local theme preference] --> API[FastAPI and ownership checks]
  API --> DB[(PostgreSQL)]
  API --> Graph[LangGraph sandbox workflow]
  Graph --> Checkpoints[(PostgreSQL checkpoints)]
  API --> Approval[Human approval]
  Approval --> Queue[Durable jobs]
  Worker[Separate worker] --> Queue
  Worker --> DB
  API -. optional .-> Gemini[Gemini]
```

The supervisor coordinates requests and specialist sales and support agents. The sandbox sales graph uses fixture research and qualification, then proposes a CRM action. The separate worker claims approved durable jobs using leases and fencing. Lead creation, note updates, sandbox email outbox entries and ticket updates are persisted locally. Exact action parameters are bound to approval. The email outbox is not a mail provider.

Users, conversations, tasks, approvals, tool executions, sandbox business records and document chunks are stored in PostgreSQL. Experimental RAG uses extraction, chunking, Gemini embeddings and owner-scoped pgvector retrieval. Its answer-validation safeguards are not sufficient to establish grounding or injection resistance; knowledge chat remains disabled. The support demo uses human-written resolution or escalation, not RAG.

The API is documented by FastAPI at `/docs` and the checked OpenAPI specification in `backend/openapi.json`. Key routes include `/api/v1/sandbox/workflows`, `/api/v1/sandbox/tickets`, `/api/v1/sandbox/leads`, approvals, task restoration, documents, read-only provider evidence and activity. Authentication uses Supabase and independent backend ownership checks; this is not a production security certification. Live Tavily, HubSpot and Resend adapters can provide only explicitly authorized read evidence; they do not enable external writes or real email.

For Windows local startup, use [SETUP_GUIDE.md](SETUP_GUIDE.md) and its paired launcher-owned shutdown script. It verifies the exact isolated test database and matching public Auth settings, starts only FastAPI/Vite, and never starts a continuous worker. Optional isolated demo gates are process-local. For the separate container candidate, use [DEPLOYMENT.md](../docs/DEPLOYMENT.md); do not infer container Auth acceptance from a local Vite session.


## Knowledge Intelligence implementation update - 6 December 2026

The earlier hackathon statements describe their historical verification scope. The current knowledge engine supports five-format private ingestion, leased processing/retries, pgvector retrieval, exact extractive multi-part answers, independently reviewed semantics, owner-bound citations and final source revalidation. All generated document formats support compensated deletion; expired claims are fenced and concurrent duplicate uploads are serialized. Provider failures and provenance restore in conversation history. Supervisor, Sales and Support share the read-only owned evidence path, while business actions remain separate sandbox-record proposals requiring explicit intent and approval.

Controlled acceptance passed 110 relevant backend tests and nine frontend tests. External operations and upstream token verification were mocked in this pass; real HTTP routes, application-user mapping and isolated PostgreSQL were exercised. Existing live Gemini five-fact/citation evidence and operator-reported private-bucket upload were reused, not repeated. No fresh browser acceptance or live Storage deletion is claimed. Knowledge and deletion remain disabled by default. See [KNOWLEDGE_ACCEPTANCE.md](KNOWLEDGE_ACCEPTANCE.md) for the evidence matrix, outstanding manual checks, cleanup and limitations. This is controlled-sandbox functionality, not a production security or grounding certification.


## External provider implementation update - 6 December 2026

The earlier provider statements are historical. Existing authenticated Tavily research, exact grant-authorized HubSpot company lookup and Resend delivery-status reads are now connected to optional bounded Supervisor/Sales/Support evidence reviews in Workspace. Both provider and AI transmissions require explicit consent. Only validated quotes and fixed review-only suggestions can be generated; external content cannot grant permission for sandbox or live mutations. Existing task/tool/message records preserve evidence provenance, capture time and safe outcome for owner-scoped restoration. No credentials enter prompts or persistence. Live sending and CRM mutation remain disabled.

Consolidated controlled verification passed 34 backend and 12 frontend tests with mocked external providers/identity/Gemini and real isolated PostgreSQL HTTP/persistence. Prior operator live Tavily/Resend read evidence was reused, not repeated. Live HubSpot is externally blocked; new browser/specialist-review acceptance and production deployment remain unverified. See [PROVIDER_ACCEPTANCE.md](PROVIDER_ACCEPTANCE.md) for the exact scope, manual checklist, credential cleanup and checkpoint reconciliation. This does not certify production readiness or general prompt-injection resistance.
