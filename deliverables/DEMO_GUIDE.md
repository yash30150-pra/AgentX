# AgentX controlled demonstration runbook

Use the reproducible local startup in [SETUP_GUIDE.md](SETUP_GUIDE.md). Begin
with the existing authorized isolated test account and records; do not generate
new keys or replay saved operations. A saved conversation/task or record can be
shown only if it is still present and owner-visible in the live test workspace.
If a record is absent, state that it is unavailable rather than fabricating a
replacement.

## Run sequence

1. **Sign in and establish scope.** Sign in through the normal Supabase form.
   In Overview, show loaded owner-scoped counts, the sandbox boundary and
   observed dependency status. In System & Account, distinguish database
   connectivity from worker presence; worker absence and a corresponding
   readiness `503` are expected while the worker is intentionally stopped.
2. **Appearance.** Select Light, Dark and System Default in the header, then
   show the synchronized previews under System & Account. The preference is
   browser-local and persists across refresh/sign-out; it is not a backend
   account setting.
3. **Planning and specialist coordination.** In Workspace, reopen the accepted
   planning conversation/task cited in
   [release acceptance](RELEASE_ACCEPTANCE.md), without submitting it again.
   Show its persisted Supervisor/Sales/Support steps and distinguish any
   Gemini-generated response from deterministic fixture or keyword analysis.
   If a fresh live generation is intentionally demonstrated, label it as a
   provider call, use a clearly synthetic prompt and configured authorized
   Gemini account, and show only the returned result. The launcher does not
   enable generation by default.
4. **Evidence-aware decisions.** Inspect the task's actual read evidence and
   skipped/conditional steps. Explain that missing required records cause
   skipped work; a model answer or provider read is not proof of a sandbox
   business record. Do not describe mock CRM search or heuristic ticket
   classification as live integrations or AI findings.
5. **Knowledge and citations.** If the authorized knowledge configuration is
   available, start with
   `start-local-demo.ps1 -EnableKnowledgeDemo -UseVerifiedGeminiModel`. Open
   the existing ready synthetic document and accepted conversation/source
   citation from the acceptance report. A newly submitted question requires
   explicit document-transmission consent and a live Gemini call. Do not
   reupload, reprocess, delete or rewrite the accepted source/answer. If
   knowledge configuration is unavailable, show the saved evidence and report
   the live path as unavailable; do not imply a new generation occurred. If the
   default launcher is already running, stop its owned processes before
   restarting with different switches.
6. **Sandbox proposals and approval.** Show an existing exact proposal payload,
   its human decision and the separate persisted outcome. If demonstrating a
   new action, use a fresh, clearly synthetic sandbox lead/ticket, enable the
   sandbox gate process-locally, inspect the source evidence and exact payload,
   then obtain a human approval. Proposal creation is not approval; approval is
   not proof of execution. Real email sending and external CRM mutations stay
   disabled. Start the server with `-EnableSandboxDemo` only for this controlled
   exercise; stop/restart if it is already running with default flags. A
   simulated outbox row is not a delivered email.
7. **Durable execution.** The launcher never starts a worker because historical
   queue items may exist. For a new, individually reviewed synthetic action,
   first record its exact workflow UUID and approval, confirm the guarded local
   database again, and use only the `run-approved-workflow-once.ps1` helper
   documented in SETUP_GUIDE.md. Never start the continuous worker for a demo
   against the shared acceptance database and never replay an uncertain
   historical job.
8. **Verify outcomes and persistence.** Return to Sales & CRM or Support and
   inspect the actual record/outbox outcome; distinguish a verified committed
   result from a queued/approved state. Reopen the conversation, refresh and
   show the same persisted response without resubmitting. Finish in Execution
   History to show actual task/tool rows and their statuses.
9. **Close safely.** Sign out normally, then run
   `& D:\EDITH\scripts\stop-local-demo.ps1`. It stops only services started by
   the launcher and preserves the database container and records.

## Evidence labels

- **Live AI generation:** a real Gemini request made for a newly submitted
  prompt. Cite it as live only if the request actually completed.
- **Saved AI evidence:** an existing accepted response restored from persisted
  application data; reopening it does not mean Gemini ran again.
- **Simulated business operation:** an AgentX sandbox database change/outbox
  performed through approval and the scoped worker. It is not a real CRM
  mutation, email delivery or customer communication.
- **External read-only integration:** an authorized Tavily, Resend or HubSpot
  read. Provider gates default off, HubSpot live acceptance remains blocked,
  and no live specialist review should be claimed without current authorized
  credentials/grants and a successfully completed request.

Known demo limitations: external private Storage deletion, live provider
specialist review and HubSpot signup acceptance are outstanding. Signed-in
container acceptance is conditional on the selected deployment target. Public
production certification is deferred. See
[the controlled-release acceptance report](RELEASE_ACCEPTANCE.md).
