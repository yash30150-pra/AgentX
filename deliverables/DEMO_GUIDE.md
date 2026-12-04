# Demonstration guide

Start the backend, worker and frontend using SETUP_GUIDE.md. Sign in as a test user. The dashboard uses actual owner-scoped data. Sandbox workflows are explicitly enabled only in the isolated demo; live CRM updates and email delivery are not enabled.

1. In the sandbox panel submit the sales objective and company from `sample_tasks/sales_task.json` using fixture planning. Inspect the plan and approve the CRM action. Wait for the worker and inspect the persisted lead. Create an email draft and separately approve it; inspect the sandbox outbox. It does not send email.
2. Create a support ticket with `sample_tasks/support_task.json`. Propose the supplied human-written resolution, approve it, and inspect the updated ticket. Classification is deterministic; no knowledge-grounded response is claimed.
3. Select the created lead and propose the notes from `sample_tasks/operations_task.json`. Approve the separate update and inspect the changed lead.

Approvals are required for each sensitive sandbox action. Activity and workflow panels show actual records; a missing or unverified result must not be presented as success. Use a different synthetic company name if a prior demo already created it. See Swagger at `http://localhost:8001/docs` for authenticated API requests and the exact approval schema.
