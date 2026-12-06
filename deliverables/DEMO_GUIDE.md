# Demonstration guide

Start the backend, worker and frontend using SETUP_GUIDE.md. Sign in as a test user. The dashboard uses actual owner-scoped data. Sandbox workflows are explicitly enabled only in the isolated demo; live CRM updates and email delivery are not enabled.

1. In the sandbox panel submit the sales objective and company from `sample_tasks/sales_task.json` using fixture planning. Inspect the plan and approve the CRM action. Wait for the worker and inspect the persisted lead. Create an email draft and separately approve it; inspect the sandbox outbox. It does not send email.
2. Create a support ticket with `sample_tasks/support_task.json`. Propose the supplied human-written resolution, approve it, and inspect the updated ticket. Classification is deterministic; no knowledge-grounded response is claimed.
3. Select the created lead and propose the notes from `sample_tasks/operations_task.json`. Approve the separate update and inspect the changed lead.

Approvals are required for each sensitive sandbox action. Activity and workflow panels show actual records; a missing or unverified result must not be presented as success. Use a different synthetic company name if a prior demo already created it. See Swagger at `http://localhost:8001/docs` for authenticated API requests and the exact approval schema.

## Current nine-view demonstration (controlled candidate)

Use Overview for real loaded-record counts and observed dependency health, then AI Workspace. Reopen the accepted conversation/task listed in RELEASE_ACCEPTANCE.md to show restored coordination and progress without another provider request. Workspace research/provider drawers keep external consent separate; Knowledge uses Document retrieval mode and separate document consent. Navigate to Sales & CRM for the owned record table and exact sandbox proposals, Approvals for the immutable payload/decision, back to Sales & CRM for the verified outcome/simulated outbox, Support for human-written approved resolutions, Execution history for persisted tool/task records and System & account for actual readiness/account controls. Do not execute historical actions for a demo. New work requires clearly labeled synthetic inputs, a fresh explicit approval and a scoped authorized worker. No real email or external CRM mutation is part of this demonstration.

A current synthetic TLS/container/worker restart demonstration passed automatically; this is not a substitute for the outstanding authenticated visual acceptance. The only remaining operator checklist is in RELEASE_ACCEPTANCE.md.
