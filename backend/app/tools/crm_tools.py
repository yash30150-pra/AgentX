from app.tools.base import Tool
class SearchLeads(Tool):
 name="search_leads"; description="Search mock CRM leads"
 def run(self,p): return {"leads":[],"message":"Mock CRM has no matching leads."}
class QualifyLead(Tool):
 name="qualify_lead"; description="Qualify a lead"
 def run(self,p): return {"score":None,"status":"insufficient_evidence","recommendation":"Collect verifiable lead evidence before qualification."}
class CreateSalesDraft(Tool):
 name="create_sales_draft"; description="Draft sales outreach"
 def run(self,p): return {"draft":f"Hello, I would love to discuss how AgentX can help with {p.get('topic','your revenue goals')}."}
class UpdateCRMLead(Tool):
 name="update_crm_lead"; description="Update a CRM lead"; requires_approval=True
 def run(self,p): return {"status":"mock","message":"No real CRM was updated."}
