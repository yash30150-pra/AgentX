# Knowledge Intelligence: controlled-sandbox acceptance

Latest consolidated release decision and outstanding operator checklist: [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md). Evidence below retains its original date and scope.

Current application-wide sign-off: see [BACKEND_OPERATIONAL_ACCEPTANCE.md](BACKEND_OPERATIONAL_ACCEPTANCE.md). Its consolidated checklist supersedes the component checklist below; the component verification evidence remains historical.

Checkpoint: continuation of `59c7155`, 6 December 2026. This report covers knowledge functionality, not whole-project or production readiness.

## Implemented and verified scope

| Requirement | Evidence and result |
| --- | --- |
| Five-format private ingestion | PDF, DOCX, UTF-8 TXT/CSV and XLSX passed HTTP upload through real validation, extraction, chunking and PostgreSQL vector persistence. Storage and embedding calls were fixtures. Prior operator acceptance established real private test-bucket upload and ready processing for the existing TXT source. |
| Duplicate handling | Concurrent sessions uploading the same owner/checksum produced one row, one Storage object and a conflict for the second request. A PostgreSQL transaction advisory lock supplements the existing check; no schema change. |
| Retry and recovery | Concurrent claim exclusion, lease fencing, expired-claim recovery, retry backoff/limits, permanent failures, checksum validation and atomic chunk replacement passed isolated PostgreSQL/service tests. No background worker was started. |
| Deletion and compensation | All five generated source keys are accepted. Active or unknown processing leases block deletion. Expired leases can transition under a fresh row lock to deleting; late persistence is fenced. Storage and DB cleanup failures retain a non-retrievable deleting row; explicit idempotent deletion retry finishes cleanup. Only generated synthetic fixtures were deleted. |
| Owner isolation | Unauthenticated requests rejected; a second synthetic verified identity cannot read/process another owner's document, view its chunks or retrieve it semantically. Cross-owner deletion is deliberately idempotent 204 with no side effects. Production identity mapping and ownership dependencies were exercised; the upstream token verifier was mocked. |
| Grounding and citations | Existing exact excerpts, qualifiers, strict citation parsing, semantic review, context limits and final source revalidation retained. Changed/deleting/transferred sources fail closed. Existing live positive evidence in `RAG_MULTIPART_VERIFICATION.json` includes all five supported policy facts and one matching citation. That successful Gemini generation was not repeated. |
| Safe abstention | Missing/unsupported evidence, conflicting policies and malicious instruction patterns abstained in HTTP/pgvector tests. Independent reviewer schema and negative verdict gates were tested. Provider output was mocked in this pass; this does not establish general semantic accuracy or injection resistance. |
| Specialist integration | Supervisor, Sales and Support use the same authenticated document tool, preserve DOCUMENT_EVIDENCE provenance/citations and cannot turn document instructions into business authorization. Sandbox support additionally exposes owned policy sources for human review; resolution remains a separate human-written, explicitly approved operation. No customer was contacted. |
| Persistence and frontend | Answer/error status, citations, conversation/task response and diagnostics restore without generation. Workspace modes remain mutually exclusive; document transmission needs consent, reset on submission, edits, mode changes, new conversations and conversation reopening. UI distinguishes document evidence from sandbox/mock/external evidence. |
| Provider failures | Safe operational failures remain HTTP 502, with task/tool stage diagnostics and a persisted, labeled error message. No raw provider response or document text is added to diagnostics. Provider failure is not presented as unsupported evidence. |

## Consolidated verification

- **110 backend tests passed, 0 failures**, including nine new HTTP/lifecycle acceptance tests and seven existing isolated PostgreSQL lease/retry/deletion tests. Storage, Gemini and upstream token verification were mocked. Real PostgreSQL, pgvector, application-user mapping, HTTP routes and ownership checks were exercised.
- **9 frontend tests passed**, covering request modes/consent, authenticated flags, document retry/deletion controls, source locations, safe rendering and conversation evidence/error restoration.
- Frontend production build, Python compilation and diff whitespace checks passed.
- A final read-only query confirmed existing source `267cdb2c-a369-41f0-9d65-c4e8bb5c7db6` remains ready, 572 bytes, one valid finite 768-dimensional vector and the original task's owner. Original task `515ca219-ce87-4dc0-895a-cf808c4b44d7` remains unchanged. No reupload or reprocessing occurred.
- Browser initialization failed in both available automation entry points with `failed to write kernel assets ... (os error 3)`. No browser acceptance is claimed. No live Storage deletion or new live Gemini request was performed in this batch.
- The initial focused 18-test run passed but emitted pooled-connection cleanup warnings; the new acceptance class now disposes its engine. The consolidated run completed without those warnings. Frontend SSR tests still emit a nonfatal HMR-port-in-use warning; assertions and build passed.

## Remaining manual browser checks — one consolidated checklist

Use the existing signed-in frontend and **isolated backend on port 8001**. Retain the private test bucket; do not upload, process or delete the existing acceptance source again.

1. Refresh the frontend after loading the updated code. In Documents, confirm `AgentX-Knowledge-Test.txt` is ready. In AI Workspace choose **Document retrieval · my processed documents**, enter the five-part question below, and confirm Send remains disabled until the separate transmission-consent box is checked. Business planning must not be selected. Submit once.
2. Confirm **Document evidence · answered**, the five facts (20%, 14 days, 2 hours, 6 hours, 15 days) and its document citation. Click the citation and confirm the owned source preview is readable. No mutation approval or business execution should be created. Confirm the consent box is cleared after submission and again if editing the next question or reopening a conversation.
3. Save the returned conversation/task IDs, refresh, and reopen that same conversation or task using the existing ID field. Confirm the same answer, citations and task status restore without submitting another question. Reopen the source preview to verify current access. Saved answers are historical snapshots; document deletion revokes future retrieval and source previews, not text already delivered to a user.

Question:

> According to the uploaded business policy, what is the enterprise subscription discount, free trial duration, critical support response time, escalation deadline, and refund request period? Cite the source document for your answers.

The HTTP isolation, unsupported/malicious evidence, deletion and provider-failure cases are already covered in the consolidated automated pass; do not repeat destructive actions against the acceptance document for screenshots. If live private Storage deletion is later required, use a newly authorized disposable synthetic document only.

## Temporary configuration and cleanup

The last positive live verification used process-local `GEMINI_MODEL=gemini-flash-lite-latest`, `KNOWLEDGE_CHAT_ENABLED=true`, and `KNOWLEDGE_SEMANTIC_REVIEW_ENABLED=true`, with existing `gemini-embedding-2`/768 embeddings. No environment file or model default was changed. Never launch this acceptance configuration against a remote PostgreSQL target. Keep the continuous sandbox worker stopped and live mutations disabled.

After controlled browser acceptance, stop only the isolated backend process you launched (Ctrl+C in its terminal), then clear temporary settings in that same PowerShell session:

```powershell
$env:KNOWLEDGE_CHAT_ENABLED = 'false'
$env:KNOWLEDGE_SEMANTIC_REVIEW_ENABLED = 'false'
$env:DOCUMENT_DELETION_ENABLED = 'false'
Remove-Item Env:SUPABASE_SERVICE_ROLE_KEY -ErrorAction SilentlyContinue
Remove-Item Env:GEMINI_MODEL -ErrorAction SilentlyContinue
```

Restart with the normal approved configuration if needed; changing a shell variable does not change an already running process. The final command restores the saved model configuration for future launches. If the temporary service-role credential was provisioned outside this shell, remove it through that secure provisioning mechanism; rotate/revoke temporary privileged credentials through Supabase's authorized administration process when finished. Never paste them into chat, screenshots or source control. Do not remove the bucket or acceptance document as cleanup.

## Closeout and limitations

Independent knowledge implementation and the controlled HTTP acceptance pass are complete. Live browser sign-off remains pending the checklist above because automation could not initialize. Live Storage cleanup is contract-tested with fixtures, not claimed as remotely executed. Keep knowledge/deletion defaults disabled outside this controlled scope. Model-based review, bounded top-k retrieval and conservative checks can still miss context or over-abstain; no production readiness or general prompt-injection resistance is claimed. OCR is unavailable, processing is synchronous and leases are bounded. Further business execution integration must retain separate explicit intent, sandbox-record evidence and human approval.
