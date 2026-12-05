"""Policy-owned input requirements for bounded, read-only plan steps."""
RECORD_SOURCES={
    'qualify_lead':'list_sandbox_leads',
    'create_sales_draft':'list_sandbox_leads',
    'classify_support_ticket':'list_open_support_tickets',
}


def evidence_inputs(step, results):
    ancestors=set()
    pending=list(step.depends_on)
    while pending:
        key=pending.pop()
        if key in ancestors:continue
        ancestors.add(key)
        pending.extend(results[key].get('depends_on',[]))
    if not step.tool and not step.requires_records_from:return {},None
    if any(results[key]['status'] in {'failed','skipped'} for key in step.depends_on):
        return {},'dependency_unavailable'
    source=RECORD_SOURCES.get(step.tool)
    required=set(step.requires_records_from)
    if source:
        required.update(key for key in ancestors if results[key].get('tool_name')==source)
        if not any(results[key].get('tool_name')==source for key in required):
            return {},'required_record_source_missing'
    if step.tool=='search_leads' and any(results[key].get('tool_name')=='list_sandbox_leads' for key in ancestors):
        return {},'mock_search_not_applicable_to_sandbox_records'
    records=[];sources=[];seen=set()
    for key in sorted(required):
        row=results[key];output=row.get('output',{})
        if output.get('mode')!='SANDBOX' or not output.get('records'):
            return {},'required_records_absent'
        if source and row.get('tool_name')!=source:continue
        sources.append(key)
        for record in output['records']:
            if record['id'] not in seen:records.append(record);seen.add(record['id'])
    if not required:return {},None
    if not records:return {},'required_records_absent'
    return {'records':records,'provenance':{'mode':'SANDBOX','source_steps':sources,'record_ids':[row['id'] for row in records]}},None
