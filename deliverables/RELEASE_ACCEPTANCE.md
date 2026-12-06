# AgentX v1.0 controlled release candidate acceptance

6 December 2026 · Team E.D.I.T.H. · continuation of `1f22891`.

## Latest correction: history overlap and persistent header — 6 December 2026

**New operator evidence:** the authenticated screenshot after defa2d0 still showed overlapping conversation titles/IDs and Workspace heading clipping. The previous source-only refinement was insufficient. Nothing in the saved conversation or historical insufficient-evidence result was changed.

**Underlying corrections:** the height-limited history flex list allowed rows to shrink while wrapped text had visible overflow. ConversationHistory now owns non-shrinking row wrappers, two-line ellipsized titles, a distinct monospace ID line, full accessible title/ID labels and an expandable keyboard/touch disclosure outside the selection button. Expansion grows the row, not its neighbor's content. Duplicate titles still select by canonical UUID; selected highlighting and independent scroll remain. Narrow screens retain an independently scrollable compact list.

The shell now uses a viewport grid with separate header/main/footer rows. The persistent header is no longer a sticky overlay in the same scrolling document as the heading. Main alone scrolls and resets for view changes/refresh; conversation transcript/history scroll positions are retained. No global window scrolling is requested. All nine destinations share the correction.

**Verification:** full `npm test` **38 passed, zero failed/skipped**; production build passed (entry 444.08 kB, Dashboard 95.73 kB, CSS 35.31 kB, no >500 kB warning). Two new unit methods plus existing updated contract assertions were run; no unrelated backend/provider/deployment check repeated. Logs: `test_logs/history-header-tests.txt`, `test_logs/history-header-build.txt`.

**Rendered browser verification WAS possible for isolated synthetic fixtures.** Managed interactive browser access still returns kernel-assets os error 3. A separate installed headless Chrome with a fresh disposable profile and loopback fixture rendered the real ApplicationShell, PageHeading, ConversationHistory and CSS without auth/backend/provider imports or records. `cd D:\EDITH\frontend; npm run test:layout` runs this optional test (requires installed Chrome/Edge; no new dependencies). Initial restricted launch did not start its endpoint; authorized host execution passed.

At 1440/768/390/320px (900px tall), each with 20 duplicate/long/unbroken titles, computed bounds verified nonoverlap, <=2 title lines, separate IDs, full disclosure expansion, selection, no main/document horizontal overflow, independent list/transcript scrolling, headings below header, all-nine direct navigation and view changes, Back/Forward and refresh-to-top. Minimum row gap was 7px; main starts exactly after the 76px desktop / 64px narrow header. Actual numeric evidence is [LAYOUT_RENDER_VERIFICATION.json](LAYOUT_RENDER_VERIFICATION.json); log: `test_logs/history-header-rendered.txt`. The four widths are browser scenarios, not four extra unit methods counted in 38.

Synthetic screenshots (clearly labeled in-frame) were captured and desktop/390px images inspected:

- [1440px desktop](screenshots/synthetic-layout-1440.png)
- [768px](screenshots/synthetic-layout-768.png)
- [390px](screenshots/synthetic-layout-390.png)
- [320px](screenshots/synthetic-layout-320.png)

These are genuine rendered fixtures, **not** screenshots of authenticated customer records, functional acceptance of all nine view contents, or full mobile/browser certification. Test browser/profile/server were closed/cleaned up. Authenticated operator confirmation remains: revisit the same long/duplicate-title list, check visible IDs and disclosure, scroll then switch/refresh views and confirm headings; confirm transcript/history scroll is retained when returning. Existing external/security release items below remain unchanged. No credential, environment, database, historical record, approval, gate, worker or unrelated component changed.

## Latest operator-reviewed frontend refinement — 6 December 2026

**Evidence:** the operator reviewed all nine views in an authenticated desktop session and approved the design foundation. Page rendering was observed; this does not establish completion of each functional workflow, session restoration, mobile testing or security acceptance. The saved insufficient-evidence response remains historical and unchanged; no RAG/provider request or data rewrite was performed.

**Corrections:** shared outer scroll offsets, default focus scrolling and browser restoration could position page headings under the sticky topbar. View changes now reset the outer viewport before paint with preventScroll focus and manual browser restoration, including same-page navigation and skip-to-content. Internal mounted chat/history scroll positions are preserved. Header-aware scroll margins and mobile overflow rules provide additional protection. This is source/unit verification; actual clipping recheck remains pending.

Workspace now has one AI Workspace page heading, readable full-title history/UUID controls, a full selected-title display, themed scrollbars and a labeled multiline composer with visible keyboard/consent context and empty-submit prevention. Agents have distinct coordination/trend/headset icons, configured-vs-runtime labels, readable tools and expandable identifiers based on loaded task evidence. Overview/History add count-only task-distribution bars, explicit API-page scope and historical-failure/current-health separation; IDs are full/monospace and timestamps show local date/time with UTC detail. Shared focus, status, spacing, loading and narrow-screen presentation retain the approved theme.

System observations separate API response, verified database connectivity, compatible/missing/incompatible checkpoints, worker presence/absence/unknown and providers not probed. No observed worker is attention, not a database outage. A dependency not required by configuration is neutral. Feature gates are server-controlled/default-disabled; the health API does not reveal their current values, so the UI explicitly avoids inventing those values. No backend contract or gate changed.

**Actual verification:** full frontend **36 distinct tests passed, zero failed/skipped**, including six new navigation/layout/presentation cases. Production build passed: entry JS 444.08 kB / 127.04 kB gzip, Dashboard 95.23 kB / 25.21 kB gzip, CSS 34.23 kB / 8.50 kB gzip; no >500 kB warning. Logs: `test_logs/visual-refinement-tests.txt` and `test_logs/visual-refinement-build.txt`. Browser access was checked once and still fails kernel-assets initialization (os error 3); no agent-observed screenshots, mobile/visual acceptance or end-user performance claim. The prior 300-test backend and disposable runtime results below remain historical verified evidence and were not repeated; runtime of these latest UI assets has not been container-retested.

**Changed files:** ApplicationShell, Workspace, StatusCard, Dashboard, useSystemHealth, index.css, navigation.js; new AgentCard, DependencyStatus, TaskDistribution, presentation.js and visualRefinement.test.js; PROJECT_COMPLETION.md, PHASE_3_PROGRESS.md, this report and the two test/build logs. No dependencies, environment files, backend code, historical records, credentials, security gates or external systems changed.

**Short outstanding visual recheck:** in the existing signed-in local app, scroll down then navigate and use Back/Forward across Workspace, Agents, Sales & CRM, History and System. Headings should start below the header; return to the same conversation to verify its internal scroll/history is retained without a tool/Gemini rerun. Check long titles, composer/focus, task chart scope and separate readiness rows (a stopped worker must not label API/DB failed). Repeat menu, tables and composer at mobile widths. This is the only new visual checklist; the four existing release items below still govern knowledge, Storage/provider review, sessions and interrupted requests. Do not repeat successful live executions or change gates to obtain a screenshot.

## Release decision

| Stage | Assessment |
| --- | --- |
| Controlled-scope implementation | Complete for the reviewed core scope; no unrelated features added. |
| Integrated automated acceptance | Prior backend 300 passed; current frontend 38 passed. Earlier compilation/model/runtime evidence retained without redundant reruns. External identity/providers were mocked in automated tests. |
| Current local container deployment | Verified at 3ca8dec on a disposable internal TLS database. Latest presentation-only assets are build/test verified, not container-retested. No public or remote deployment. |
| Authenticated browser/visual acceptance | Operator desktop review recorded; synthetic headless layout/geometry passed four widths. Authenticated correction/function recheck pending; interactive automation still fails os error 3. |
| Live external acceptance | Partial; previous authorized live evidence retained, outstanding Storage/review/browser items below. HubSpot is externally blocked. |
| Public production readiness / final release | Not certified. No public release or final version tag created. |

The candidate is ready for the outstanding integrated operator acceptance and controlled use under existing gates. It is not an unconditional 100% completion claim.

## Functional and evidence matrix

| Section | Current evidence | Classification / boundary |
| --- | --- | --- |
| Supabase Auth, sessions, subject mapping | Earlier operator two-account sign-ins; current automated identity mapping/isolation regression | Implemented/isolated verified. Updated UI live sign-in and restoration still pending. Never infer Auth success from a container health endpoint. |
| All nine views/navigation/account | Current 38-test frontend run, four-width synthetic shell/history geometry and operator-reported nine-view desktop rendering | Implemented/contract verified; operator desktop review recorded, refinement/mobile/keyboard acceptance pending. |
| Gemini planning, Supervisor/Sales/Support | Prior operator tasks with 5 processed, 3 completed, 1 skipped, 0 failed, 1 review-only; current mocked planning/dependency/tool/progress regression | Existing live evidence retained, no repeated generation. Configured default model availability is not guaranteed; the working `gemini-flash-lite-latest` was a process-local operator override, not an environment-file change. |
| Conversation/task restoration | Existing accepted conversation `9a18501d-c3dc-474a-b221-3ecbdaef17b9` / task `b2ab2783-c96e-432a-85d7-0d871a835fd1`; current restoration and persisted-ID tests | Same records restored previously without execution; current redesigned UI sign-off pending. |
| CRM, support, proposals, approval, outcomes | Prior operator sales/outbox/resolution; current HTTP/PostgreSQL regression; fresh disposable approved workflow A and post-restart workflow B independently verified | Controlled sandbox execution verified, not external CRM/email mutations. Synthetic fixture research and human-written support responses remain explicitly labeled. |
| Retry/fencing/reconciliation | Current isolated concurrency/lease/approval/crash-window tests and disposable worker restart | Verified for covered local transactions; uncertain outcomes require review, no automatic replay. Reconciliation never invokes a tool. |
| Knowledge, documents and citations | Prior genuine five-policy-fact answer/citation and real private upload/ready evidence; current pgvector/HTTP lifecycle/review fixtures | Implementation/isolated verified, no general injection guarantee. Updated browser flow and live deletion pending. Never reprocess/delete the original acceptance document to obtain a new success. |
| Tavily/Resend/HubSpot | Retained prior Tavily live read (three real sources), Resend authorized delivery read and denied wrong-key/ungranted reads; current adapter/consent/grant/fingerprint/specialist-review fixtures | No live calls repeated. New specialist review is not live accepted. HubSpot signup remains externally blocked. Real email sending remains disabled. |
| Health and operational state | Live disposable HTTP liveness, actual SELECT 1, compatible checkpoint migration version and observed worker session; current queue/owner tests | Worker presence is not responsiveness or a fleet health guarantee. Providers never automatically probed. |

## Security acceptance

| Boundary | Actual verification / remaining limit |
| --- | --- |
| Auth and cross-owner access | Regression exercises authenticated dependencies and distinct owner mappings for conversations/tasks/documents/chunks/approvals/sandbox/provider grants; upstream tokens are mocked. Disposable nginx rejects unauthenticated task access with HTTP 401. No auth bypass was introduced. |
| Exact approval and business authority | Payload digest/target versions, expiry/rejection, concurrent decisions, idempotency, worker-side approval revalidation and verified outcomes covered. Neither retrieved content nor recommendations grant mutation permission. |
| Credential/consent boundaries | Existing strict consent and request-only credentials, credential-echo rejection, key-fingerprint grants, stale-provider results and frontend clearing tests retained. No provider keys, role credentials or tokens supplied to smoke images. |
| Grounding and malicious evidence | Bounded retrieval, exact citations/source validation, strict structured answers and independent review are covered by controlled fixtures. Semantic review remains probabilistic; limited cases do not prove general prompt-injection resistance. |
| Worker safety | Fenced claims, three-attempt budget, backoff, uncertain outcome fail-closed and recovery regression; actual disposable process crash/restart and fresh post-restart work verified. Historical jobs untouched. |
| Deployment transport and headers | PostgreSQL TLS required in production mode, connection/cluster identity asserted; nginx DENY/nosniff/no-referrer checked. Smoke HTTP is private/internal, with no published ports; this is not public HTTPS/certificate acceptance. Database sslmode=require does not certify a public verify-full deployment. |
| Release guardrails | Knowledge/deletion/provider sensitive defaults unchanged, external mutations and real email disabled, no environment file edits or remote database access. All image-context secret exclusions reviewed. |

## Actual final verification

- **300 distinct backend tests passed, zero skipped/failures/errors**. Full guarded local test runner was used against 127.0.0.1:5433 / agentx_test after engine/user/database checks. Current method IDs/counts remain in BACKEND_OPERATIONAL_TESTS.json (identical result to prior baseline). Test-fixture warnings for deliberately induced failures are expected, not hidden failures.
- **30 frontend tests passed, zero skipped/failures** after the focused code split. Actual logs: `test_logs/release-frontend-tests.txt`, `test_logs/release-frontend-build.txt`. These are not browser logs.
- Python source compilation passed for **97 app/script files**; PowerShell smoke syntax passed. No dependency upgrades/install requests, environment-file or application backend behavior changes.
- Existing isolated Alembic current/head **20261204_02**; `alembic check`: no new upgrade operations. No migration was applied to that existing database. Fresh disposable initialization did apply the migration chain, as explicitly authorized.
- Production builds passed natively and in Docker (backend/frontend/worker). Compose validation passed for regular config and the fresh smoke config. The frontend Docker npm-ci output reported zero vulnerabilities at that time; this is not a full dependency/container security certification. No privileged frontend build arguments supplied.
- Regenerated the stale checked-in OpenAPI from actual FastAPI source: **50 paths**, previously 7. No new endpoint or API behavior added by this documentation correction.
- Git whitespace/credential checks are performed before commit; no secret-pattern matches found in intended changes. No final release tag or public deployment.

### Measured frontend bundle change

The authenticated Dashboard is now loaded through React lazy/Suspense after sign-in. Before: one main JS **529.57 kB / 148.49 kB gzip**. After: entry JS **444.08 kB / 127.04 kB gzip**, Dashboard **87.19 kB / 23.07 kB gzip**; CSS remains **29.19 kB / 7.47 kB gzip**. Initial entry shrank by 85.49 kB (16.1% uncompressed); total JS is slightly larger (~531.27 kB) because of the split. No latency, Lighthouse, mobile-network or end-user performance claim is made. No bundle warning suppression; no >500 kB chunk warning remains. SSR retains direct component imports for existing tests; private records are never loaded before the session mounts Dashboard.

### Fresh disposable runtime evidence

Run: `agentxsmokeaf934e88c04745cf9e8bc09e6e1710ed`, executed by this session with authorized Docker access. Exact output: `test_logs/release-deployment-smoke.txt`.

- New project-owned network/volume and generated in-memory credential; no host port published, no remote connection, no reuse of agentx-test-db.
- Production APP_ENV; guarded host/database/user/cluster and active TLS identity; migrations through **20261204_02**; checkpoint setup; `extensions.vector` resolution. The PG16 image supplied **pgvector 0.8.7**, which differs from the separately reported remote 0.8.2; no remote compatibility claim is inferred.
- Backend/frontend startup, compiled entry assets served as assets rather than HTML fallback, actual database health through nginx, security headers and unauthorized task HTTP 401.
- Synthetic application user, fixture sales workflow, exact human approval through the existing service, separate worker, independently verified persisted sandbox lead.
- Backend restart, completed outcome retained; killed disposable worker child, supervisor restart count increased; second synthetic workflow completed after restart.
- Readiness returned ready / compatible checkpoints / connection_observed. This does not establish hung-worker responsiveness.
- Cleanup completed for only this run's containers/network/volume/images. Subsequent label-filtered resource checks returned none; original agentx-test-db remained running. No historical job was claimed or requeued by the disposable worker.

This is service-level synthetic acceptance, not a real Supabase-authenticated browser workflow: the smoke frontend intentionally has no public Auth build configuration, no external keys and no Gemini. Published-host Auth runtime and visual acceptance remain pending.

## Startup, shutdown and troubleshooting

- Follow README.md for local virtualenv/frontend installation. Select the previously verified isolated configuration, not a remote DATABASE_URL. Existing local acceptance uses backend 8001 and frontend 5173; keep continuous workers stopped against historical queues.
- For entirely disposable reproducibility: `Set-Location D:\EDITH; .\scripts\deployment-smoke-test.ps1`. It builds/initializes/tests and cleans up its own resources. No key or manual DB URL is needed. Do not copy its cleanup command to any other Compose project.
- For regular Compose, review docs/DEPLOYMENT.md first: DATABASE_URL is deliberately empty unless an explicit reviewed target is supplied. Public Supabase frontend URL/publishable key must be supplied at image build time for real sign-in; never a service-role key. Readiness can legitimately be 503 while required dependencies/worker are absent. Liveness 200 is not full readiness.
- Stop only processes you started. `docker compose stop backend frontend` stops the regular application without deleting data. The smoke script always cleans its own project in finally. Do not run `down -v`, prune Docker, reset agentx-test-db or migrate any remote target.
- Docker pipe permission denial requires the authorized Windows host path, not a Docker reinstall. Browser automation currently fails its tool kernel initialization (os error 3); no invasive machine changes or repeated retries were attempted. A guarded regression target mismatch is a stop condition, not a reason to weaken the guard.

## Minimal remaining operator checklist

Use only the existing authorized local test account/configuration. No new account/key requests are necessary for implementation. Record actual observations; unavailable external checks remain blocked.

1. **Browser/UI and restoration:** sign in, visit nine views at desktop/mobile widths, check keyboard/menu/focus/overflow, session refresh and sign out. Reopen the existing accepted conversation/task above: same answer and IDs, 5 processed / 3 completed / 1 skipped / 0 failed / 1 review-only, one final answer and no tools/Gemini replay. Check copy, mode selection and safe loading/error views. Do not repeat the successful autonomous task.
2. **Knowledge + Storage:** with already authorized temporary process configuration only, inspect the existing ready AgentX-Knowledge-Test.txt; submit the five-policy question with separate consent, verify the five facts/citation and saved response restoration. Live deletion needs a newly created disposable private test object and explicit authorization; never delete the original source/bucket/other objects. If the temporary Storage credential is absent, mark blocked rather than request another for cosmetic sign-off.
3. **Provider review:** verify masked-key disposal, independent external/AI consents, provenance and restoration using already authorized grants only when available. New specialist review browser acceptance remains pending; prior Tavily/Resend reads need not be repeated. HubSpot is externally blocked. Do not reactivate revoked keys or enable external mutations.
4. **Interrupted browser request:** if needed, use one new clearly labeled synthetic read-only request, preserve its ID and verify that active execution cannot be reconciled and abandoned execution is restored without replay. Do not interrupt historical approved business actions. After manual checks, remove temporary process overrides/credentials and restore gated defaults through their original secure source.

Current synthetic Docker runtime acceptance has passed; do not repeat it merely to replace operator screenshots. Public/fleet abuse controls, independent security audit, actual backup/restore drill, pinned reproducible image/digest review, wide accessibility/adversarial evaluation and public TLS operations are deferred beyond controlled release acceptance. Synchronous document/Gemini operations and bounded page lists remain documented limitations. Historical approval popup/repeated submissions/failed CRM jobs remain historical observations; passing current regression does not retroactively establish every historical root cause.

## Next action

Complete the four consolidated operator checks, then fix only demonstrated defects. Do not publish a final release/tag or claim public production readiness while mandatory acceptance is open. All independently executable release work in this batch is complete.
