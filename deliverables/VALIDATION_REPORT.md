# Validation report

The backend suite was run against the explicitly guarded local PostgreSQL test database with mocked external integrations. `test_logs/backend.txt` records **209 tests passed**, no reported failures or skips. It includes expected error messages from negative-path tests; these do not represent unhandled suite failures. Tests cover sandbox approval and rejection, CRM creation and updates, email outbox, ticket resolution, automatic worker execution, duplicate handling, isolation and selected recovery cases. These are automated isolated tests, not live-provider or production verification.

The frontend production build passed; see `test_logs/frontend.txt`. Four sample request bodies were checked against the actual Pydantic schemas; see `test_logs/sample_validation.txt`. Schema validation does not itself execute all sample steps.

## Manual demonstration — user-reported observations

The user reports that the interactive dashboard demonstration completed: sales planning and fixture research, verified sandbox CRM lead creation, a separately approved email draft and verified sandbox outbox, a CRM notes update, and creation and human-approved resolution of a support ticket. The assistant did not independently inspect these outcomes or capture screenshots. Live Gemini generation was not established by this demonstration.

During the demonstration the user also observed an approval error popup, repeated submissions, and two failed CRM update jobs. Their causes have not been investigated; a successful notes update does not mean every attempt succeeded. Treat these as known demo limitations rather than passing outcomes.

Research uses fixtures; the outbox does not deliver email and sandbox operations do not mutate external CRM records. The support response was human-written. RAG chat remains disabled because grounding and prompt-injection resistance are not verified. These observations do not establish production readiness or live provider integration.
