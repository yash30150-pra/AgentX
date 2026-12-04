# AgentX technical documentation

AgentX is a B2B revenue teammate prototype that combines an authenticated dashboard, specialized agents and approval-controlled sandbox operations. It addresses the overhead of coordinating sales and support work while keeping consequential actions under human review.

Stack: React, Vite and Tailwind; FastAPI, SQLAlchemy, Alembic and Psycopg; PostgreSQL/pgvector; Supabase Auth; the official Google GenAI SDK; LangGraph and PostgreSQL checkpoints.

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI and ownership checks]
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

The API is documented by FastAPI at `/docs`. Key routes include `/api/v1/sandbox/workflows`, `/api/v1/sandbox/tickets`, `/api/v1/sandbox/leads`, approvals and activity. See the sample packages and DEMO_GUIDE.md. Authentication uses Supabase and ownership checks; this is not a production security certification. Live Tavily, HubSpot and Resend adapters are not connected to workflows. See VALIDATION_REPORT.md for evidence and SETUP_GUIDE.md for startup. Future work includes robust RAG evaluation, provider authorization, recovery, deployment verification and production security review.
