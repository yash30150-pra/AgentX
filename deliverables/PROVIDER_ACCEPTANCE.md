# External provider integration — controlled read-only scope

Latest consolidated release decision and outstanding operator checklist: [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md). Evidence below retains its original date and scope.

Current application-wide sign-off: see [BACKEND_OPERATIONAL_ACCEPTANCE.md](BACKEND_OPERATIONAL_ACCEPTANCE.md). Its consolidated checklist supersedes the component checklist below; the component verification evidence remains historical.

Continuation of `f3749ad`, 6 December 2026. This is a provider implementation and contract-acceptance report, not live deployment or production certification.

## Completed capabilities

| Provider | Implemented capability | Authorization and evidence |
| --- | --- | --- |
| Tavily | Explicit public-query research with safe titles, URLs and excerpts; optional Sales evidence review | Authenticated request, both research gates, request-only key, strict boolean consent. Results remain untrusted external sources, not verified CRM records. Official-source preference is not guaranteed. |
| Resend | Exact email-ID delivery-status lookup; optional Supervisor/Sales/Support evidence review | Server grant binds application owner, provider, exact ID and SHA-256 credential fingerprint. Only an ID and bounded event are exposed; no recipient, subject or body is fetched into analysis. Delivery does not prove a read, reply or customer intent. No email sending exists here. |
| HubSpot | Exact company-ID lookup with validated ID/name/domain; optional specialist evidence review | Same owner/record/fingerprint grant. Fixed HTTPS API host, bounded body, explicit timeout and no redirects or automatic retries. It cannot create/update CRM records. Live acceptance is externally blocked by the previously reported signup website requirement. No account creation, fabricated company details or workaround was attempted. |

Existing provider adapters and lookup routes remain in use. The existing ProviderLookup component now lives inside AI Workspace rather than appearing as a second, separate dashboard form. No duplicate provider panel remains.

## Specialist review boundary

`POST /api/v1/providers/{provider}/analyze`, for `tavily`, `resend` or `hubspot`, requires **both** explicit provider-transmission and Gemini-transmission consent. It fetches evidence through the existing authorized route; it does not accept client-supplied evidence. Supply `query` for Tavily or `record_id` for the record providers, with `specialist` restricted to Supervisor, Sales or Support.

Keys remain only in `X-AgentX-Tavily-Key` or `X-AgentX-Provider-Key`, never in the body, conversation, task, tool record or Gemini prompt. Provider responses that echo a credential are rejected before return, persistence or AI transmission, including nested/escaped string values. Numeric `1` is no longer accepted as Tavily transmission consent; it must be a JSON boolean `true`.

After authorized retrieval, the review uses the existing Gemini SDK/service and structured-output support. The model may select exact attributable quotes and a bounded set of review-only suggestions; invented quotes, invalid source indexes, mutation instructions and unknown action names are rejected. Known instruction patterns in evidence stop model transmission and produce manual-review status. This is constrained evidence triage, not unrestricted factual synthesis or a proof of prompt-injection resistance. It has no tools, secrets or permission to mutate business records.

Evidence snapshots, capture time, safe review outcomes/failure codes and specialist attribution persist in existing Task, ToolExecution and Message records under the authenticated user's conversation. `provider_evidence_snapshot` records capture of an actual authorized read response; it does not claim a second provider call. The existing PostgreSQL execution guard tracks liveness; restoration reads persisted results without another provider or Gemini call. `Open saved evidence review` reuses conversation restoration.

Provider evidence is labeled `EXTERNAL_PROVIDER_EVIDENCE` / `LIVE_READ_ONLY` and remains separate from `DOCUMENT_EVIDENCE`, sandbox records and mock tools. The analysis endpoint never automatically transmits documents, sandbox customer data or credentials. Knowledge retrieval and business planning remain separately selected, separately authorized workflows. External reviews cannot satisfy the sandbox proposal API's verified SANDBOX-record requirement; that rejection is tested. A recommendation never grants mutation permission. Existing mandatory approvals and disabled live mutations remain intact.

## API behavior

Existing endpoints are preserved:

- `POST /api/v1/research/search`
- `POST /api/v1/providers/resend/lookup`
- `POST /api/v1/providers/hubspot/lookup`

Example analysis body, using synthetic placeholder identifiers only:

```json
{
  "record_id": "123",
  "specialist": "sales",
  "confirm_external_transmission": true,
  "confirm_ai_transmission": true
}
```

The provider key is a header supplied by the masked authenticated form. A server-provisioned grant is still required; this example does not create one. Tavily uses `query` instead of `record_id`. Unauthenticated, unconsented, disabled, malformed and unauthorized requests cannot call a provider. Safe HTTP errors distinguish missing credentials (400), signed-out users (401), unavailable grants (404), invalid consent/IDs (422), rate limits (429), disabled/unavailable service (503) and provider failures (502).

Analysis HTTP 200 means the authorized evidence was retrieved; inspect `analysis_status` and `failure_code`. If Gemini is unavailable, evidence can still be shown with `review_required`, a persisted failed task and a safe failure code. No generated conclusion is substituted. DB persistence errors return sanitized 503. No raw provider error, response body or SQL parameter is logged/returned as an error.

## Actual verification

- **34 backend tests passed**, including seven new isolated PostgreSQL provider integration tests, existing mocked transport contracts, authorization and HTTP authentication regressions. They cover all three evidence paths, both consents, strict consent typing, owner/fingerprint/record rejection, missing/invalid credentials, disabled gates, malicious evidence, invalid/invented AI output, rate limits, provider/AI/DB failures, credential echoes, persisted restoration and inability to create sandbox proposals from external evidence.
- **12 frontend tests passed**: consent/credential clearing, authenticated headers, no credential in bodies, provider selection, safe rendered evidence, stale-generation/unmount exclusion, one provider panel in Workspace and conversation restoration. Production build and nine-file Python compilation passed. SSR reports a nonfatal occupied HMR port; build reports a minified chunk over 500 kB. No warning was hidden or check disabled.
- Providers, Gemini and upstream token verification were mocked in this pass; actual local PostgreSQL, HTTP routes, task/tool/message persistence and ownership checks were exercised. Only generated synthetic test users/records were cleaned up. No live provider call was repeated, no remote database was accessed and no continuous worker was started. A focused seven-case integration rerun after source-restoration changes passed; its reported 9912-second duration spanned a tool-runtime interruption/replacement, so no latency conclusion is drawn from it. The final provider-specific schema/validation alignment rerun also passed seven cases.
- Reused prior operator evidence: Tavily authenticated research HTTP 200, LIVE_READ_ONLY and three real sources; its browser interface displayed titles/links/excerpts and cleared the key. Resend authorized delivered-status lookup and rejection of wrong credentials/unauthorized IDs were reported successful; the operator later removed temporary grants, restored gates and revoked the temporary Full Access key. Those past results do not establish live acceptance of the new specialist review.
- Browser automation was rechecked and failed to initialize with `failed to write kernel assets ... (os error 3)`. No new authenticated browser or live Gemini specialist-review acceptance is claimed.

## Single remaining manual acceptance checklist

Do not request replacement credentials just to rerun successful reads. Use an existing authorized test grant only if available; otherwise retain the explicit external blocker. Never create a new HubSpot account merely for this checklist. New Gemini review also requires the already authorized working generation configuration; if needed use only the previously approved process-local `GEMINI_MODEL=gemini-flash-lite-latest` override, never an environment-file edit. The new prompt has not been live-verified.

1. Load the updated isolated backend on port 8001 and signed-in Workspace. Confirm the existing lookup appears once under **Provider records · read only**, with a masked empty key field. Use either the previously authorized Resend test record or an already authorized HubSpot company; missing grant must remain a safe denial. Provider ID/key transmission requires the first consent. Optional **Prepare specialist evidence review** additionally requires separate AI/persistence consent. Verify clearing, loading, labels and failure states. Never send a real email or change CRM data.
2. When authorized to exercise the new review, select the specialist and supply both consents. Verify exact observations, read-only suggestions, capture time and `Open saved evidence review`. Refresh/reopen that conversation to confirm restoration without resubmission. Confirm a provider rate limit/denial does not leave the previous successful result visible. Cross-user/gate/fingerprint denial and stale-response behavior already passed automated tests; do not issue unnecessary live calls for them.
3. Tavily's existing research UI remains available. Its optional **Prepare Sales evidence review** requires separate consent to send the query and returned sources to Gemini. Its returned evidence must not appear as a sandbox lead or authorize a mutation. Previous successful standalone research need not be repeated unless exercising this new review.

The only provider-specific external account blocker is live HubSpot acceptance. Revoked Resend keys/grants must not be restored without authorization. New browser/review acceptance remains outstanding, not a reason to enable unverified live mutations.

## Gates, credentials and checkpoint reconciliation

No environment file, default model, credential, schema or migration changed. Provider gates remain disabled by default. Request keys clear before transmission on success and failure; React state is cleared, not a claim of cryptographic memory erasure. Grant changes require API restart because settings are cached. Grant removal prevents new reads; previously authorized owner-held snapshots are historical and are not retroactively erased.

After any controlled operator acceptance, stop only the isolated API process you launched, disable temporary provider gates (`TAVILY_RESEARCH_ENABLED`, `TAVILY_USER_SEARCH_ENABLED`, `RESEND_STATUS_ENABLED`, `HUBSPOT_LOOKUP_ENABLED`), remove the temporary grants through their original secure provisioning mechanism and restart with the normal approved configuration. Clear any remaining browser key input and revoke temporary test credentials through the provider's authorized administration process. Do not paste keys into chat or modify environment files for this report. Do not restore the already revoked Resend Full Access key. Remove any temporary `GEMINI_MODEL` shell override after stopping the test API so future launches return to their saved configuration.

Knowledge Intelligence independent implementation/HTTP acceptance is complete at `f3749ad`; its browser sign-off and live Storage deletion remain outstanding as detailed in KNOWLEDGE_ACCEPTANCE.md. The original acceptance source is preserved. Earlier Windows-host deployment smoke passed TLS, migrations through `20261204_02`, checkpoints, proxy, approval, worker restart/outcome and disposable cleanup according to the operator; it was not repeated against this changed application revision. Production deployment, broader adversarial evaluation, operational supervision/load/retention review and remaining durable checkpoint reconciliation still require their own acceptance. No production readiness is claimed.

Controlled read-only provider implementation and contract acceptance can close. Live HubSpot and new browser/specialist-review sign-off remain explicitly open. The next major section is durable checkpoint reconciliation and integrated operational acceptance, preserving all current gates and human approvals.


## Changed files

- Backend routes/application: `backend/app/api/routes/provider_analysis.py` (new), `provider_records.py`, `research.py`, and `backend/app/main.py`.
- Backend services: `backend/app/services/provider_analysis_service.py` and `provider_security.py` (new); existing `hubspot_lookup_service.py` and `resend_status_service.py` adapter descriptions corrected to match actual wiring. Provider-specific output-schema choices now match the same permitted review steps enforced by validation.
- Backend acceptance: `backend/tests/test_provider_integration.py` (new).
- Frontend: existing `frontend/src/components/ProviderLookup.jsx`, `WebResearch.jsx`, `Workspace.jsx`, `frontend/src/pages/Dashboard.jsx`, and `frontend/src/services/api.js`; new `ProviderEvidenceReview.jsx`, `ProviderEvidenceSnapshot.jsx`, `frontend/src/services/providerSubmission.js`, and `frontend/tests/providerIntegration.test.js`.
- Documentation: `PROJECT_COMPLETION.md`, `PHASE_3_PROGRESS.md`, `README.md`, `deliverables/TECHNICAL_DOCUMENTATION.md`, and this report.
