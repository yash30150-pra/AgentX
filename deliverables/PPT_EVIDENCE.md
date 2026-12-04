# Presentation evidence

1. **Runnable source:** `backend/app/main.py`, `backend/app/services/sandbox_workflow_service.py`, `backend/app/services/sandbox_job_service.py`, and `frontend/src/components/SandboxWorkflows.jsx`.
2. **Sample tasks:** `sample_tasks/sales_task.json`, `support_task.json`, and `operations_task.json`; requests and subsequent approval steps are documented in DEMO_GUIDE.md.
3. **Validation:** `deliverables/test_logs/` and `VALIDATION_REPORT.md` contain actual test output and limitations.
4. **Architecture:** `deliverables/TECHNICAL_DOCUMENTATION.md` and `SETUP_GUIDE.md`.
5. **Interface:** the user reports completing the signed-in dashboard demonstration, including a verified sandbox lead and outbox, CRM notes update and a resolved support ticket. The assistant did not independently verify these results or capture screenshots. If screenshots were taken, add their actual paths after checking them; do not present unverified images as evidence.

Presentation description: AgentX coordinates sandbox sales and support tasks through a human-approved, durable workflow. Fixture research and sandbox outbox are clearly labeled; no real email is sent.

**Known demo issues:** the user observed an approval error popup, repeated submissions and two failed CRM update jobs. Causes remain unverified; do not imply every attempt succeeded. Support resolution was human-written, knowledge chat was disabled, and no live external CRM or email action was demonstrated.
