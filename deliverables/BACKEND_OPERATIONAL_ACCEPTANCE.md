# Core backend operational acceptance

Latest consolidated release decision and outstanding operator checklist: [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md). Evidence below retains its original date and scope.

6 December 2026 — continuation of `c8dd431`. Controlled sandbox release only.

## Completion assessment

The core backend is ready for final frontend integration **within the controlled scope**: authenticated owned records, bounded AI/read workflows, separately approved sandbox mutations, a durable queue, conservative recovery, diagnostics and stable APIs. This is not production-readiness certification. Live business mutations and real email sending remain disabled. No environment file, credential, remote database or default sensitive feature gate changed.

## Implementation closure and classification

| Requirement | Classification | Actual scope/evidence |
| --- | --- | --- |
| Authentication and subject mapping | Implemented and verified | Existing Supabase verification, safe application-user provisioning and races covered by regression; earlier operator sign-ins retained. New suite does not claim new live Auth acceptance. |
| Conversations/tasks/activity and ownership | Implemented and verified | Known foreign-owner records denied, current conversation messages compared by persisted IDs, no generation during restoration. Acceptance records were not edited. |
| Bounded Gemini planning and specialist execution | Implemented and verified | Existing validated LangGraph plans, dependencies, adaptive skips, provenance, persisted progress and provider-error behavior retained; prior live evidence reused. |
| Interrupted synchronous tasks | Implemented with acceptance pending | Existing PostgreSQL session-lock liveness and owner reconciliation retain partial results without replay. HTTP concurrency/recovery verified; authenticated interrupted-browser sign-off remains pending. |
| Durable scheduling and duplicate prevention | Implemented and verified | Approval and unique workflow job commit together; automatic queue execution, idempotency keys, concurrent decisions/claims and exact outcomes tested. This means automatic scheduling after approval, not recurring calendar automation. |
| Worker crash/restart and leases | Implemented and verified | Workflow-scoped subprocess restart, expired claim replacement, stale-token fencing, retry backoff/exhaustion and rollback tests. No continuous worker was started. |
| Manual resume bounds | Implemented and verified | Explicit resume now uses the same queue claim, attempt limit, backoff and fencing as workers. Active/retry-waiting/exhausted/missing/uncertain jobs cannot bypass these controls. |
| Approval lifecycle | Implemented and verified | Owner, immutable payload digest, stale target version, rejection, expiry, cancellation, duplicate/concurrent decision and worker-side revalidation tests. Historical approved decisions remain audit facts, not proof of execution. |
| Terminal execution states | Implemented and verified | Permanent/exhausted failure aligns workflow/task/job; expiry is explicit, rejection updates the workflow, completed outcomes are independently verified before closing a lagging job. |
| Explicit outcome reconciliation | Implemented and verified | Owner-scoped, nowait locks, no graph/tool invocation. Proven completion closes bookkeeping only; uncertain tool or existing business-row evidence becomes manual review, running orphan evidence is marked interrupted, and missing jobs are not silently recreated. |
| Checkpoint consistency/cleanup | Implemented and verified | Atomic initial checkpoint/workflow creation, rollback, ahead-of-business checkpoints, missing-state handling, migration compatibility and lock contention tested. Cleanup applies only to reviewed UUID selections on the guarded isolated DB. |
| Unknown legacy/orphan business outcomes | Implemented with acceptance pending | Fail closed/manual review rather than replay. Unowned or inconsistent historical records are not assigned, deleted or blindly repaired. An operator must adjudicate unverifiable history. |
| Knowledge Intelligence | Implemented with acceptance pending | Controlled implementation/HTTP acceptance and prior genuine five-fact Gemini citation evidence retained. Browser sign-off and live Storage deletion remain pending. No source was reuploaded/reprocessed/deleted here. |
| Provider reads/reviews | Implemented with acceptance pending | Owner-granted exact Resend/HubSpot and consented Tavily; bounded review/provenance and credential protection verified by contracts. Prior live Tavily/Resend evidence retained; new review/browser/security sign-off remains open. |
| Live HubSpot | Externally blocked | Existing signup website requirement; no fabricated company/account, purchase, bypass or replacement key request. |
| Live private Storage deletion | Externally blocked | This agent process has no temporary Storage role credential and is not configured for the dedicated acceptance bucket. No live object request was attempted. Existing operator server configuration may differ. |
| Worker availability and queue diagnostics | Implemented and verified | Owner queue counts, retry wait/expired lease counts and a database-session presence marker. Presence is explicitly **not** responsiveness, heartbeat recency or an execution guarantee; old uninstrumented workers are not detectable this way. |
| API/dependency health | Implemented and verified | Existing liveness preserved; new readiness probes actual SELECT 1, required checkpoint tables/SDK migration version and worker presence when sandbox execution is enabled. No provider is probed. Missing/failed dependencies return 503. |
| Input/gate/credential/security boundaries | Implemented and verified | Full controlled regression covers owner isolation, validation, gates, explicit consent, key fingerprint checks, no unauthorized provider/mutation calls, safe errors and malicious evidence rejection paths. No general injection/security guarantee. |
| Current images and Compose | Implemented and verified | Current backend/frontend images built under unique temporary tags, Compose validated; only those tags removed. No container, volume, database or worker started. Frontend image Auth runtime was not configured/verified by this build. |
| Latest-version deployment/TLS/proxy/supervision | Implemented with acceptance pending | Earlier Windows-host disposable smoke passed; current-version runtime was not repeated under the no-continuous-worker constraint. Current builds do not imply deployed acceptance. |
| Production backup/restore, secret rotation and incident operations | Partially implemented | Existing deployment runbook describes transaction-consistent application/checkpoint/Storage recovery and encrypted secrets. An actual isolated restore drill/production operational acceptance is unverified. |
| Production distributed abuse controls, SLO monitoring, recurring calendar scheduling and broad adversarial certification | Deferred beyond controlled release scope | These are not implemented/certified as production capabilities. Bounded steps/timeouts/retries and conservative gates exist; they do not replace fleet-wide rate limits or security review. |
| Real email/WhatsApp/external CRM mutations | Deferred beyond controlled release scope | Intentionally disabled/not accepted; no transport is enabled merely because a read adapter or sandbox approval exists. |

## Reliability changes

- Worker permanent failures and retry exhaustion settle the workflow and task instead of leaving misleading waiting states. Cancellation and independently verified completion are preserved. Partial/unverified evidence is never converted to success.
- `POST /api/v1/sandbox/workflows/{workflow_id}/reconcile` verifies ownership, obtains nonblocking job/workflow/task/approval locks and reconciles **only bookkeeping**. Active/unknown leases or busy rows return 409; database errors are sanitized. It never resumes a graph or runs an action.
- Missing jobs and exhausted/terminal operations cannot be manually replayed. A failed checkpoint-missing create/outbox workflow can still use the existing narrow explicit cancellation path after confirming no execution/business evidence. Updates remain manual-review cases.
- Manual resume shares `claim_job` and the fenced failure transition with the worker. A busy duplicate can return 409; a completed duplicate returns the verified outcome. Exactly one business mutation/ToolExecution remains the invariant.
- Checkpoint orphan deletion now requires explicit UUID selection at service level as well as CLI level. Historical jobs and acceptance records are not deleted or requeued.

## Health semantics and API additions

- `GET /api/v1/health`: API-process liveness, not a dependency/provider guarantee.
- `GET /api/v1/health/database`: existing actual database connectivity probe.
- `GET /api/v1/health/readiness`: 200 only when required observed dependencies are available; otherwise 503. Provider availability is `not_probed`.
- `GET /api/v1/sandbox/queue`: owned counts plus `expired_leases`, `retry_waiting` and `worker_status` (`connection_observed`, `not_observed`, `unknown`).
- `POST /api/v1/sandbox/workflows/{workflow_id}/reconcile`: explicit owned reconciliation, always reports `replayed: false` on success.

The continuous worker holds a shared PostgreSQL advisory marker while its database session is alive; multiple workers can advertise simultaneously. Monitoring reads `pg_locks` without claiming the marker, avoiding false presence from competing probes. Scoped `--once` workers do not advertise global availability. The worker uses bounded failure backoff and logs exception classes/categories, not raw SQL/provider content. This adds a database connection per continuous worker; include it in pool/session capacity planning. It does not establish that a hung or partitioned worker is responsive.

## Actual verification evidence

- Full backend discovery executed **300 distinct tests: 300 passed, zero skipped, zero remaining failures/errors**. Safe test-ID/count evidence is `BACKEND_OPERATIONAL_TESTS.json`; `backend/scripts/verify_backend_acceptance.py` refuses an unexpected target.
- Nineteen final operational/checkpoint cases also passed after the narrow checkpoint-cancellation/readiness/partial-business-evidence refinements. They are already members of the 300-test set, not additional distinct tests.
- Eight affected frontend tests passed: terminal execution controls, retry-key persistence, polling/stale responses, progress presentation and explicit proposal consent. Total distinct test cases across backend and affected frontend: **308**; reruns are not counted twice.
- The first broad run exposed five distinct failing methods: stale approval Mock chains, two tests expecting hardcoded worker `unknown`, and a brittle assumption that an operator conversation still had exactly two messages. Fixtures now follow the refreshed query and real observed states; the restoration test compares actual persisted message IDs. Earlier focused tests also established intentional manual-resume backoff and concurrent busy-response semantics. No assertion was disabled and no acceptance history was changed to make tests pass.
- Alembic current/head: **20261204_02**; `alembic check`: no new upgrade operations. No migration applied or checkpoint setup run.
- Current required checkpoint tables and installed PostgresSaver migration version passed readiness checks. Existing synthetic checkpoint rollback, missing state, lock-contention and cleanup tests passed.
- Python compilation, frontend production build, Compose validation and both Docker builds passed. Build evidence is `OPERATIONAL_BUILD_VERIFICATION.json`. Docker 29.10.1 was accessible. Unique verification tags were removed; existing images, containers, volumes and `agentx-test-db` were untouched.
- Docker warned about the key-named public `VITE_SUPABASE_ANON_KEY` ARG/ENV; no key was supplied in this verification, `.env` files were excluded, and privileged credentials must never be supplied through frontend variables. Native frontend build retains its nonfatal >500 kB chunk warning; SSR tests emit an occupied HMR-port warning. These are not hidden or treated as runtime certification.
- External providers/Gemini/Auth were mocked in automated tests. No successful live provider check was repeated. Only synthetic fixture records and exact fixture checkpoint IDs were mutated. The original accepted adaptive conversation was read, not regenerated or edited. No competing Python sandbox worker was observed before testing.

## One consolidated outstanding manual acceptance checklist

Browser automation was unavailable in the preceding section with a kernel-assets initialization error. Use the signed-in local app and isolated backend on **8001**. Keep the existing continuous demo worker stopped, experimental defaults disabled outside controlled checks, live mutations off, and real email sending off.

1. **Knowledge and history:** use existing ready `AgentX-Knowledge-Test.txt`; do not upload/process it again. Select Document retrieval, supply the separate question/document consent, ask the existing five-policy-fact question and inspect its citation. Refresh/reopen the same returned conversation/task IDs. Confirm consent resets and no action/Gemini replay occurs during restoration. Expected facts remain 20%, 14 days, 2 hours, 6 hours and 15 days.
2. **Provider review:** use an already authorized test record/key/grant only if available. Confirm masked credential clearing, separate provider and AI consent, source/record provenance and restoration. Wrong owner/gate/fingerprint/stale responses are already contract-tested; avoid unnecessary repeat live requests. HubSpot remains blocked if its account prerequisite is unavailable. Do not re-enable the revoked Resend Full Access credential.
3. **Interrupted read request:** if browser sign-off is needed, use one new clearly labeled synthetic read-only task with authorized temporary generation configuration, record its ID, and verify active-task reconciliation is denied. Reopen/reconcile only after interruption evidence permits it; partial results must remain and nothing is replayed. Never interrupt an unknown approved business action for demonstration.
4. **Durable sandbox action:** use a newly created synthetic workflow and explicit human approval. Process only its UUID with a scoped one-shot worker; inspect approval, job attempts/error/retry information and verified result. A rejected/expired/uncertain action must not offer an execution shortcut. The automated suite already verifies crash/restart, backoff, stale approval and cancellation races; do not replay historical jobs.
5. **Live Storage cleanup:** only with an authorized temporary backend credential and the dedicated private test bucket, upload a new disposable synthetic document and explicitly delete it. Verify the new row/object disappears and cannot be searched/viewed. Do not delete the original acceptance source, other objects or the bucket. No re-embedding is needed merely to test deletion; chunk cascade is already verified against local PostgreSQL.
6. **Current deployment:** current images compile; current TLS/proxy/Auth runtime acceptance remains open. The existing `scripts/deployment-smoke-test.ps1` uses a new disposable TLS database and a supervised worker. Run that full harness only when its separate disposable worker is explicitly permitted; do not run it under a blanket no-continuous-worker restriction. It must never recreate or modify `agentx-test-db`, its volumes or a remote database. Production backup/restore and rollout remain separately authorized exercises.

For scoped worker execution in a terminal already configured for the guarded local test database:

```powershell
Set-Location D:\EDITH\backend
$env:SANDBOX_WORKFLOWS_ENABLED = 'true'
$workflowId = [guid](Read-Host 'UUID of the NEW synthetic workflow you explicitly approved')
.\.venv\Scripts\python.exe -B -m scripts.sandbox_worker --once --workflow-id "$workflowId"
$env:SANDBOX_WORKFLOWS_ENABLED = 'false'
```

No credential belongs in this command or in screenshots. For model-enabled manual acceptance, use only the previously authorized process-local working configuration; do not silently change `.env` or assume the default generation model is available. Remove temporary model overrides, disable temporary knowledge/deletion/provider gates, remove temporary provider grants through their secure source and restart only the process you launched. Remove/revoke temporary privileged credentials through the original secure administration mechanism. Grant revocation does not erase already delivered owner-held historical snapshots.

## Remaining implementation versus acceptance

No independently executable core controlled-sandbox backend gap identified in this batch remains open. Manual/externally blocked acceptance above is **not** passing mocked evidence. Production fleet controls, verified disaster recovery, real external mutations and recurring scheduling are explicitly outside this controlled release, not silently completed. Final frontend integration may proceed against the tested contracts while these gates remain disabled; public production rollout may not.
