# Live provider verification checklist

Use dedicated test accounts and records. Keep external mutations disabled.

- [ ] Identify the authenticated application's user UUID and confirm authorization for the provider test accounts.
- [ ] Obtain one Tavily test key, a HubSpot company ID with a read-scoped credential, and an existing Resend email ID with a read-scoped credential. Enter secrets only through the authenticated credential fields or secure server configuration.
- [ ] Provision HubSpot and Resend server grants containing owner_id, provider, record_id and credential_sha256. Confirm each grant references the intended test resource. Restart API processes after grant changes.
- [ ] Enable only the relevant read gates for the controlled exercise. Tavily requires TAVILY_RESEARCH_ENABLED and TAVILY_USER_SEARCH_ENABLED. HubSpot uses HUBSPOT_LOOKUP_ENABLED. Resend uses RESEND_STATUS_ENABLED.
- [ ] Sign in through the isolated application and explicitly consent to each query or record lookup. Verify company name/domain and delivery event against the provider's test dashboard. Record timestamps and sanitized outcomes.
- [ ] For Tavily submit an explicitly authorized synthetic public search through POST /api/v1/research/search with confirm_external_transmission=true and the X-AgentX-Tavily-Key request header. Verify returned sources against public source pages.
- [ ] Verify rejection with another application user, another record ID and an unmatched credential. Confirm those requests perform no provider call where grants are required.
- [ ] Verify missing credentials and disabled gates return safe errors. Inspect sanitized application logs and responses for credential leakage.
- [ ] Remove temporary grants, restore disabled gates and restart API processes. Confirm lookups are disabled again.
- [ ] Record actual results in PROJECT_COMPLETION.md. Keep knowledge chat disabled until its separate grounding acceptance criteria pass.

All three credentials and the associated test-record authorization form one consolidated external prerequisite. Provider verification must not send an email or update external business records.
