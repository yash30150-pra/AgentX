from app.tools.base import Tool
class SearchLeads(Tool):
 name="search_leads"; description="Search mock CRM leads"
 def run(self,p): return {"mode":"MOCK","leads":[],"message":"Mock CRM has no matching leads. This is not evidence about sandbox or external CRM records."}
class QualifyLead(Tool):
 name="qualify_lead"; description="Qualify a lead"
 def run(self,p):
  result={"score":None,"status":"insufficient_evidence","recommendation":"Collect verifiable lead evidence before qualification."}
  if 'records' in p:return {"mode":"SANDBOX_DERIVED","provenance":p['provenance'],"qualifications":[{"lead_id":row['id'],**result} for row in p['records']]}
  return {"mode":"UNVERIFIED",**result}
class CreateSalesDraft(Tool):
 name="create_sales_draft"; description="Draft sales outreach"
 def run(self,p):
  if 'records' in p:return {"mode":"SANDBOX_DRAFT","provenance":p['provenance'],"drafts":[{"lead_id":row['id'],"draft":f"Hello {row['company']} team, I would welcome a conversation about your business priorities."} for row in p['records']]}
  return {"mode":"TEMPLATE","draft":f"Hello, I would love to discuss how AgentX can help with {p.get('topic','your revenue goals')}."}
class UpdateCRMLead(Tool):
 name="update_crm_lead"; description="Update a CRM lead"; requires_approval=True
 def run(self,p): return {"status":"mock","message":"No real CRM was updated."}
