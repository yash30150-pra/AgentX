# AGENTX — FINAL AUTONOMOUS PROJECT COMPLETION MISSION

## 1. ROLE AND MISSION

Act as the principal AI engineer, full-stack developer, software architect, security engineer, database engineer, DevOps engineer, and technical lead responsible for completing AgentX.

**Project:** AgentX — The Autonomous Revenue Teammate  
**Team:** E.D.I.T.H.  
**Tagline:** Stop Answering. Start Executing.  
**Project directory:** `D:\EDITH`

You are responsible for completing the ENTIRE remaining project, including Phase 3, Phase 4, application integration, testing, documentation, deployment preparation, and final hackathon demonstration.

This is an implementation assignment, not a planning, auditing, or recommendation assignment.

Do not merely describe what needs to be implemented. Implement it.

The project has already undergone multiple incremental development sessions. Do not repeat that fragmented execution pattern.

---

## 2. CURRENT PROJECT CHECKPOINT

Read these files immediately:

- `D:\EDITH\PROJECT_COMPLETION.md`
- `D:\EDITH\PHASE_3_PROGRESS.md`
- `D:\EDITH\README.md`
- Existing repository-level agent instructions, if present.

Use them to understand completed functionality, remaining requirements, previous decisions, and known blockers.

Inspect only the relevant source code required for implementation. Do not spend the session performing another comprehensive repository audit.

The latest reported state includes:

- React, Vite and Tailwind frontend.
- FastAPI backend.
- Supabase authentication.
- Application-user identity mapping.
- PostgreSQL, SQLAlchemy, Alembic and pgvector.
- Document processing and embedding infrastructure.
- Owner-scoped semantic retrieval.
- Experimental RAG chat with citations.
- Live Gemini embeddings verified at 768 dimensions.
- Experimental Gemini generation verified using `gemini-flash-lite-latest`.
- LangGraph Supervisor–Worker architecture.
- PostgreSQL-backed LangGraph checkpoints.
- Persistent sandbox CRM creation and note updates.
- Application-level duplicate-lead protection.
- Persistent sandbox email drafts and outbox.
- Sandbox support-ticket escalation.
- Human-written, approval-controlled support resolution.
- Exact action-parameter approval binding.
- Approval expiration and cancellation infrastructure.
- Durable PostgreSQL execution queue.
- Independent execution worker.
- Automatic execution after approval.
- Job claims, leases, fencing, retries and backoff.
- Verified HTTP-server restart recovery.
- Execution-outcome integrity checks.
- 162 passing backend tests in the latest reported full run.
- Successful frontend build and Python compilation.
- No reported Alembic model drift.

The latest reported migration head is `20261203_05`. Verify the actual current head before making changes.

The above functionality must be preserved.

The project remains incomplete. Do not misrepresent existing partial implementations as fully verified features.

---

## 3. PERMANENT EXECUTION CONTRACT

Follow these rules throughout the mission.

1. Create an internal task checklist covering all remaining project requirements.
2. Begin implementing the highest-priority unfinished dependency immediately.
3. Complete integrated functionality, not disconnected utility services.
4. Run focused tests while developing.
5. Fix confirmed implementation failures.
6. Continue to the next independent task automatically.
7. Perform full regression verification at meaningful integration boundaries.
8. Maintain the project checkpoint without ending execution merely to report progress.
9. Continue Phase 4 preparation even if unrelated Phase 3 external verification remains blocked.
10. Complete every safely executable task before requesting user intervention.

Do not stop merely because:

- One new service was implemented.
- One bug was fixed.
- A new test passed.
- A migration was created.
- A milestone was completed.
- An external API temporarily failed.
- A provider credential is missing.
- A feature requires future production verification.

When a task is blocked, record the exact blocker, keep the affected capability disabled where necessary, and immediately continue another independent task.

Do not create unnecessary work by repeatedly auditing already verified functionality.

Do not spend the majority of the execution budget writing reports instead of implementing features.

Use available task-management, terminal, editing, testing and subagent capabilities efficiently. Parallelize independent tasks only when safe and supported by the execution environment.

### Valid reasons to end the execution

End only when:

- All independently executable implementation and verification tasks have been completed; or
- All remaining tasks genuinely require external credentials, authorization, infrastructure or manual user intervention; or
- A hard execution or context limit prevents further work.

If the environment imposes a limit, save the exact next executable task and preserve a consistent workspace.

Never claim to have completed work that was not actually implemented or verified.

---

## 4. DEVELOPMENT ENVIRONMENT AND SAFETY

Preserve the existing technology stack.

Use the guarded isolated PostgreSQL environment:

- Docker container: `agentx-test-db`
- Host: `127.0.0.1`
- Port: `5433`
- Database: `agentx_test`
- PostgreSQL 16 with pgvector
- Frontend: `http://localhost:5173`
- Dedicated isolated backend: previously port `8001`

Verify actual runtime configuration before running migrations or database-mutating tests.

Never modify either remote database.

Do not overwrite the existing remote DATABASE_URL.

Do not terminate unrelated processes.

Do not expose credentials, access tokens or API keys.

Do not discard existing user changes, stage files, commit, push or publicly deploy without authorization.

Do not weaken authentication, ownership enforcement, approval safeguards or database guards to make tests pass.

Use synthetic non-sensitive records for testing.

Real outreach, actual customer-record modifications and real email delivery are outside automated testing scope.

Preserve disabled-by-default production settings for experimental or unverified capabilities.

Use explicitly enabled isolated test configurations for controlled demonstrations.

---

# EXECUTION BATCH 1 — COMPLETE AI INTELLIGENCE

## 5. Gemini Integration

The previous configured model returned HTTP 400, followed by 503 and 504 errors. The original HTTP 400 cause remains unknown.

A temporary alternative was successfully tested:

```powershell
$env:GEMINI_MODEL = "gemini-flash-lite-latest"
```

Use this process-scoped override for bounded isolated verification where appropriate.

Do not permanently modify `.env` without authorization.

Implement or verify:

- Configurable generation and embedding models.
- Validated generation requests.
- Structured model responses.
- Configurable request timeouts.
- Bounded retry and backoff for transient failures.
- Appropriate handling of HTTP 400, 429, 503 and 504.
- Sanitized provider diagnostics.
- Model capability validation.
- Safe fallback behavior.
- Model usage and execution metadata.

Do not repeatedly retry invalid requests.

Do not spend the entire session debugging an unavailable model when a tested alternative exists.

Use the currently available authorized Gemini configuration for limited synthetic tests.

Do not assume that a successful synthetic generation establishes complete AgentX functionality.

## 6. Intelligent Supervisor and Multi-Agent Workflows

Upgrade the existing LangGraph architecture into genuinely executable AI-driven workflows.

Implement:

- Gemini-based intent classification.
- Structured execution-plan generation.
- Validated tool and worker selection.
- Typed shared graph state.
- Task dependencies.
- Conditional routing.
- Result-based replanning.
- Worker collaboration.
- Conversation memory.
- Execution progress tracking.
- Structured worker results.
- Failure escalation.
- Final execution reports.

Complete the following agent responsibilities:

**Supervisor Agent:** Understand objectives, generate validated plans, delegate tasks and coordinate execution.

**Research Worker:** Collect structured company and lead evidence.

**Sales Agent:** Evaluate lead qualification criteria, prepare business actions and draft personalized outreach.

**CRM Worker:** Prepare and execute authorized CRM operations.

**Support Agent:** Understand customer issues, retrieve relevant knowledge, draft responses and prepare ticket operations.

Reuse existing graph nodes and services.

Do not create a parallel agent architecture.

Keep deterministic fixtures for reproducible automated tests, but distinguish them from actual Gemini-generated reasoning.

The LLM must never grant itself permissions, alter authenticated identity, override backend policy or bypass approvals.

Enforce bounded planning iterations, tool calls, retries, execution duration and model calls.

Verify at least one live synthetic Gemini-generated execution plan if provider availability permits.

---

# EXECUTION BATCH 2 — COMPLETE RAG AND KNOWLEDGE INTELLIGENCE

## 7. Integrated Knowledge Pipeline

Complete and verify the entire existing pipeline:

Document Upload → Extraction → Chunking → Embedding → pgvector Storage → Query Embedding → Semantic Retrieval → Context Construction → Gemini Answer → Citations → Workspace.

Implement or finish:

- Supported document-format validation.
- Extraction and chunking consistency.
- Embedding dimension compatibility.
- Owner-scoped retrieval.
- Configurable relevance thresholds.
- Relevant context selection.
- Bounded context construction.
- Source metadata.
- Authorized citation-source access.
- Insufficient-evidence responses.
- Conflicting-evidence handling.
- Multi-document answers.
- Grounded support responses.

Review the current exact-excerpt restriction.

Improve answer usefulness without weakening source integrity.

Citation existence alone does not prove factual grounding.

Retrieved documents are untrusted evidence. They must never authorize tools, override system policies, disclose secrets or access another user's records.

## 8. RAG Evaluation

Create and execute a reproducible evaluation dataset covering:

- Correctly answerable questions.
- Unanswerable questions.
- Irrelevant documents.
- Conflicting evidence.
- Questions requiring multiple chunks.
- Unsupported claims.
- Incorrect citations.
- Cross-user retrieval attempts.
- Document-based prompt-injection attempts.

Evaluate retrieval relevance, answer support, citation accuracy and appropriate abstention.

Use actual pgvector retrieval.

Use bounded live Gemini tests with synthetic documents where available.

Connect the verified knowledge pipeline to the Support Agent and existing Workspace.

The support workflow must distinguish AI-generated grounded responses, human-written responses, fixture responses and escalation.

Do not call a human-written resolution an AI-generated answer.

Keep production knowledge chat disabled until the relevant security and grounding gates pass.

---

# EXECUTION BATCH 3 — COMPLETE BUSINESS TOOLS AND INTEGRATIONS

## 9. General Tool Execution Registry

Implement or finish one reusable tool registry connected to the existing LangGraph and durable execution worker.

Each registered tool must declare:

- Tool identifier.
- Input and output schemas.
- Required permissions.
- Risk classification.
- Supported execution modes.
- Timeout.
- Retry policy.
- Idempotency strategy.
- Outcome-verification strategy.

Use authenticated backend identity.

Reject unknown tools, invalid parameters and unauthorized execution modes.

Integrate all existing CRM, email and support actions into this registry.

Do not build another execution engine.

## 10. Complete Sandbox Business Operations

### CRM

Complete persistent lead creation, retrieval, listing, searching, authorized updates, qualification metadata and activity history.

Strengthen existing duplicate-lead protection with a database-enforced normalized uniqueness policy where appropriate.

Handle existing duplicates safely. Never silently delete or merge user data to make a migration pass.

### Email

Complete personalized drafting, draft persistence, exact previews, recipient validation, approval, automatic sandbox outbox creation, duplicate protection and outcome verification.

Changing an approved recipient, subject or body requires fresh approval.

Sandbox email must never contact a real recipient.

### Customer Support

Complete ticket creation, retrieval, categorization, prioritization, response drafting, escalation, approved updates and resolution.

Integrate knowledge-grounded AI response preparation when the necessary gates pass.

Escalate when evidence is insufficient.

Verify all business mutations through actual PostgreSQL reads.

## 11. Real Business Provider Adapters

Implement one suitable provider adapter for each category:

1. Public company and lead research.
2. CRM.
3. Email.
4. Customer support tickets.

Suggested candidates include Tavily, HubSpot, Resend or another appropriate email provider, and Zendesk or another suitable ticket platform.

Select the actual providers based on existing configuration, official API documentation, availability, supported functionality and cost.

Implement:

- Validated provider requests and responses.
- Authentication.
- Secure per-user credential handling.
- Least-privilege permissions.
- Timeouts.
- Rate-limit handling.
- Retry policies.
- Provider error handling.
- Outcome verification.
- Idempotency where supported.
- Ambiguous-outcome reconciliation.
- OAuth security where required.

Clearly distinguish:

- MOCK: controlled responses without business mutations.
- SANDBOX: actual isolated business-state changes.
- LIVE: authorized external provider operations.

If credentials are unavailable, implement the adapter and execute controlled contract tests.

Record the exact external prerequisite and continue.

Do not fabricate successful live integrations.

Do not purchase services or subscribe to paid plans without authorization.

Do not enable external mutations before the relevant security and authorization requirements are verified.

---

# EXECUTION BATCH 4 — COMPLETE DURABLE AUTONOMOUS EXECUTION

## 12. Workflow Reliability and Checkpoint Reconciliation

Preserve the existing PostgreSQL-backed LangGraph checkpointer, durable job queue, approvals and execution worker.

Complete:

- Orphan checkpoint detection.
- Safe checkpoint cleanup.
- Dry-run cleanup inspection.
- Missing-checkpoint recovery or explicit cancellation.
- Checkpoint advancement before business commit.
- Business commit before checkpoint advancement.
- Worker failure after execution but before reporting.
- Recovery after backend restart.
- Recovery after worker restart.
- Repeated reconciliation attempts.
- Durable execution history.
- Verified business outcomes.

The application database, approved action, durable execution record and actual business record must remain authoritative.

Checkpoint state alone must never establish authorization or successful execution.

Preserve the existing `outcome_unverified` integrity protection.

Where evidence is inconsistent, recover safely or require explicit review instead of blindly retrying a potentially committed action.

Prevent duplicate effective sandbox mutations.

Do not claim universal exactly-once execution for external providers.

## 13. Approval and Cancellation

Complete and verify:

- Immutable approved-action binding.
- Approval expiration.
- Pending approval cancellation.
- Queued-job cancellation.
- Cooperative running-job cancellation where safe.
- Explicit cancellation boundaries.
- Rejection handling.
- Concurrent approval and cancellation.
- Stale-worker protection.
- Authorization rechecks before mutations.

Already committed operations must report their actual outcomes.

Cancellation must not falsely imply that a committed operation was reversed.

## 14. Automatic Execution

The existing approval-to-job-to-worker pipeline must support all implemented business tools.

The required experience is:

User Objective → Intelligent Plan → Agent Delegation → Proposed Action → Human Approval → Automatic Scheduling → Durable Resume → Tool Execution → Outcome Verification → Final Report.

No separate manual resume request should be required during normal execution.

Retain authorized explicit recovery controls where necessary.

Integrate worker health and queue status into the dashboard.

---

# EXECUTION BATCH 5 — COMPLETE SECURITY AND DOCUMENT RELIABILITY

## 15. Authentication and Authorization

Complete comprehensive security verification across:

- Authentication.
- User provisioning.
- Token refresh.
- Session restoration.
- Logout.
- Account switching.
- Stale-session handling.
- Conversations.
- Messages.
- Documents.
- Knowledge retrieval.
- Tasks.
- Approvals.
- Workflows.
- Checkpoints.
- Execution jobs.
- CRM records.
- Email drafts.
- Outbox records.
- Support tickets.
- Integration credentials.

Use two distinct identities with known owned records.

Test both directions of cross-user access.

Verify unauthorized operations produce no state changes.

Inspect RLS and Storage policies through authorized read-only access where available.

Never modify remote security policies without authorization.

## 16. Document Management

Complete or verify:

- Secure uploads.
- File-size limits.
- File content and format validation.
- Extraction limits.
- Processing leases.
- Retry handling.
- Actual crash recovery.
- Concurrent processing.
- Stale-worker protection.
- Transactional chunk persistence.
- Duplicate prevention.
- Embedding consistency.
- Secure deletion.
- Recoverable Storage cleanup.
- Document processing versus deletion races.
- Document-management frontend.

Use controlled local Storage fixtures where live verification is unavailable.

Keep remote Storage deletion disabled until its actual safety requirements pass.

---

# EXECUTION BATCH 6 — COMPLETE FRONTEND INTEGRATION

## 17. Entire AgentX Dashboard

Preserve the existing dark SaaS dashboard and visual identity.

Connect all implemented backend capabilities to:

- Authentication.
- Dashboard.
- AI Workspace.
- Conversations.
- Agents.
- Knowledge base.
- Document management.
- Autonomous workflows.
- Approval Center.
- CRM.
- Email drafts.
- Sandbox outbox.
- Support tickets.
- Integrations.
- Activity history.
- System health.
- Settings.

Users must be able to see actual:

- Business objectives.
- AI-generated or fixture-generated plans.
- Assigned workers.
- Completed and pending steps.
- Tool execution results.
- Source citations.
- Exact proposed actions.
- Approval status.
- Queued and running jobs.
- Cancellation eligibility.
- Retry status.
- Execution failures.
- Verified business outcomes.
- Execution modes.

Complete loading, empty, error and validation states.

Remove misleading hardcoded metrics or success indicators.

Clearly distinguish approval, scheduled execution, running execution, verified completion and unverified outcomes.

Test actual browser interactions where available.

Do not redesign the entire application unnecessarily.

---

# EXECUTION BATCH 7 — COMPLETE PHASE 4 WITHOUT WAITING FOR ANOTHER PROMPT

## 18. Production Security Hardening

Implement locally actionable production-readiness requirements.

Include:

- Secure environment configuration.
- Secret handling.
- Restricted CORS.
- Trusted hosts.
- Request-size limits.
- Request validation.
- Rate limiting.
- Safe error handling.
- Least-privilege database configuration.
- Connection and query timeouts.
- External-provider timeouts.
- Dependency security checks.
- Secure logging.
- Audit events.
- Restricted diagnostic endpoints.
- Production SSL requirements.
- Secure OAuth configuration where applicable.
- Production feature-flag defaults.

Keep capabilities with unresolved critical security issues disabled.

Do not wait for unrelated external verification before implementing independent production controls.

## 19. Performance and Observability

Implement practical monitoring and operational visibility.

Include:

- Structured logs.
- Request correlation identifiers.
- Workflow identifiers.
- Worker health.
- Queue health.
- Database health.
- Execution duration.
- Retry metrics.
- Tool execution events.
- Provider failure categories.
- Model usage where available.

Review database indexes, query performance, pagination, connection pooling, RAG retrieval efficiency, frontend polling and worker concurrency.

Execute meaningful local performance checks.

Report actual measurements rather than invented performance improvements.

## 20. Deployment Preparation

Complete deployment-ready configuration using a lightweight architecture.

Provide:

- Backend Dockerfile.
- Frontend production container or equivalent build configuration.
- Dedicated worker configuration.
- Docker Compose configuration where appropriate.
- PostgreSQL and pgvector requirements.
- Environment example files.
- Health checks.
- Explicit database migration procedure.
- Explicit LangGraph checkpoint initialization.
- Worker supervision and restart policy.
- Persistent storage configuration.
- Backup and restore documentation.
- Local and production startup documentation.

FastAPI and the worker must have separate operational responsibilities.

Provide a simple, reproducible local startup process.

Verify container builds and local deployment smoke tests where possible.

Do not automatically modify remote databases or publicly deploy the application.

Actual public deployment must remain separate from deployment preparation and requires appropriate authorization and infrastructure.

---

# EXECUTION BATCH 8 — FINAL END-TO-END VERIFICATION

## 21. Mandatory Working Demonstrations

Deliver the following integrated application workflows.

### Demonstration A: Autonomous Sales and Outreach

User submits a business objective.

AgentX generates a validated plan, performs research, qualifies a lead, prepares a CRM action, obtains approval, automatically executes CRM creation, prepares a personalized email, obtains separate approval, creates a sandbox outbox entry and verifies both persisted outcomes.

### Demonstration B: Knowledge-Grounded Customer Support

Upload a synthetic knowledge document.

Process and embed it.

Create a synthetic customer issue.

Retrieve relevant owner-scoped evidence.

Generate a supported response or appropriately abstain.

Request approval for the exact ticket operation.

Automatically execute the authorized sandbox update.

Verify the actual ticket state.

### Demonstration C: Knowledge Intelligence

Upload a synthetic document, process it, ask a question and display a supported answer with valid citations.

Verify another user cannot access the document or retrieve its chunks.

### Demonstration D: Durable Execution

Create a workflow requiring approval.

Restart the dedicated backend.

Restore the pending workflow.

Approve the action.

Verify automatic durable scheduling.

Interrupt and restart the worker during an eligible failure window.

Recover the operation without duplicate committed sandbox effects.

### Demonstration E: Security and Cancellation

Verify cross-user denial, unauthorized approval denial, rejected actions, expired actions, queued cancellation, stale-worker protection and altered-action rejection.

### Demonstration F: Failure Recovery

Verify database rollback, checkpoint inconsistencies, provider timeout, rate limiting, worker interruption, duplicate requests and ambiguous outcomes.

Every demonstration must use actual integrated application functionality.

If a live provider is unavailable, demonstrate the corresponding controlled or sandbox behavior and clearly record the live-verification limitation.

---

## 22. Testing Strategy

Do not spend excessive time running the complete regression suite after every small edit.

Use focused tests during development.

Run comprehensive regression checks after meaningful integration batches and at the final completion gate.

Execute the existing backend suite using the current project environment and guarded PostgreSQL configuration.

Include:

- Backend unit tests.
- PostgreSQL concurrency tests.
- RAG evaluation.
- Agent execution tests.
- Provider contract tests.
- Business tool tests.
- Approval and cancellation tests.
- Checkpoint reconciliation tests.
- HTTP-server restart tests.
- Worker restart tests.
- Cross-user authorization tests.
- Browser workflow tests.
- Deployment smoke tests.
- Alembic migration and model comparison.
- Python compilation.
- Frontend production build.

Record exact commands, exit codes, actual pass counts, failures and skipped tests.

Do not delete meaningful tests to obtain a passing result.

A higher test count is not a substitute for completing an end-to-end workflow.

---

# EXECUTION BATCH 9 — DOCUMENTATION AND FINAL DELIVERY

## 23. Complete Project Documentation

Update documentation to reflect actual implementation.

Include:

- Project overview.
- Problem statement.
- Product differentiation.
- System architecture.
- Agent responsibilities.
- Technology stack.
- Repository structure.
- Database architecture.
- Authentication.
- Document pipeline.
- RAG.
- Tool registry.
- Business integrations.
- Human approval.
- Durable execution.
- Checkpoint recovery.
- Security controls.
- Setup instructions.
- Environment variables.
- Deployment instructions.
- Testing commands.
- Known limitations.

Create an accurate architecture diagram based on the implemented system.

Prepare synthetic demonstration data and a repeatable hackathon walkthrough.

Explain how AgentX differs from conventional chatbots using verified capabilities, not fabricated claims.

Provide exact startup commands for the frontend, backend, database and execution worker.

---

## 24. Permanent Continuation Mechanism

Maintain `D:\EDITH\PROJECT_COMPLETION.md` as the central execution ledger.

Preserve `PHASE_3_PROGRESS.md` as historical implementation documentation.

At the beginning of this mission, save the permanent completion requirements in:

`D:\EDITH\PROJECT_COMPLETION_MISSION.md`

Preserve existing repository-level instructions and add a reference to this mission where appropriate without overwriting unrelated instructions.

For each task, record:

- Task identifier.
- Implementation status.
- Verification status.
- Dependencies.
- Modified files.
- Relevant migrations.
- Test evidence.
- External prerequisites.
- Known limitations.
- Exact next executable action.

Use statuses:

- NOT STARTED
- IN PROGRESS
- IMPLEMENTED
- LOCALLY VERIFIED
- SANDBOX VERIFIED
- LIVE VERIFIED
- BLOCKED

Maintain one clear next-action pointer.

If an execution limit is reached, the next session must be able to resume by reading the permanent mission and current execution ledger.

A new master prompt must not be necessary.

Do not repeatedly request user permission to continue already authorized local implementation.

---

## 25. FINAL PROJECT ACCEPTANCE CRITERIA

Evaluate two separate readiness levels.

### LEVEL A: FUNCTIONAL HACKATHON MVP

The MVP requires:

- Functional authenticated dashboard.
- Verified local user isolation.
- Integrated document processing.
- Knowledge-grounded chat.
- Validated AI-generated planning.
- Executable multi-agent workflows.
- Persistent CRM operations.
- Persistent sandbox email operations.
- Persistent support operations.
- Human approval.
- Automatic workflow execution.
- Durable workflow recovery.
- Accurate execution reports.
- Repeatable end-to-end demonstration.
- Working local startup procedure.
- Passing relevant verification.

### LEVEL B: PRODUCTION READINESS

Production readiness additionally requires:

- Comprehensive security verification.
- Verified provider integrations.
- Secure credential management.
- Reliable execution recovery.
- Worker supervision.
- Monitoring and observability.
- Deployment configuration.
- Backup and restore procedures.
- Appropriate external verification.
- No unresolved critical defects affecting enabled functionality.

Do not confuse local sandbox functionality with production readiness.

If external prerequisites prevent Level B verification, complete all independent production-preparation work and explicitly identify the remaining blockers.

Do not prevent delivery of a safely functioning Level A MVP merely because public deployment is unavailable.

---

## 26. FINAL DELIVERY REPORT

Return one consolidated report only after completing all independently executable work, or when a genuine execution limit requires a checkpoint.

Include:

1. Complete Phase 1–4 status.
2. Actual implemented product capabilities.
3. AI planning verification.
4. RAG evaluation results.
5. Multi-agent execution evidence.
6. CRM, email and support verification.
7. Provider integration status.
8. Approval and automatic execution verification.
9. Checkpoint and restart recovery results.
10. Security assessment.
11. Database migration results.
12. Backend and frontend verification.
13. Deployment preparation.
14. Files created and modified.
15. Exact startup commands.
16. Complete hackathon demonstration instructions.
17. Remaining limitations.
18. Required external prerequisites.
19. Hackathon MVP readiness decision.
20. Production readiness decision.

Clearly distinguish implemented functionality, local verification, sandbox verification and live verification.

If anything remains unfinished, state precisely why.

---

# FINAL EXECUTION ORDER

Begin immediately.

Follow this order while continuing independent tasks whenever a dependency is blocked:

1. Read the existing completion ledger.
2. Complete Gemini integration and intelligent planning.
3. Complete RAG and knowledge-grounded support.
4. Complete the general tool registry.
5. Complete sandbox business operations.
6. Implement real provider adapters and contract tests.
7. Complete checkpoint reconciliation and execution recovery.
8. Complete cancellation and security requirements.
9. Finish frontend integration.
10. Implement Phase 4 security and observability.
11. Complete deployment configuration.
12. Execute integrated application demonstrations.
13. Run final regression verification.
14. Complete documentation and final delivery.

Do not return after finishing only the next small task.

Do not return another planning-only report.

Do not wait for another Phase 3 or Phase 4 prompt.

Do not repeatedly revisit completed tasks without evidence of a regression.

Use the available execution capacity to complete as many outstanding implementation and verification tasks as possible.

When external prerequisites block a capability, preserve its safety restrictions and continue the remaining independent work.

This mission replaces the previous incremental milestone execution instructions while retaining their product requirements and safety constraints.

The goal is a completed integrated application, not merely a collection of passing tests.

AgentX must genuinely understand business objectives, coordinate intelligent agents, retrieve knowledge, use authorized tools, obtain approval, execute operations, verify outcomes and recover safely.

**PROJECT: AgentX — The Autonomous Revenue Teammate**

**TEAM: E.D.I.T.H.**

**STOP ANSWERING. START EXECUTING.**