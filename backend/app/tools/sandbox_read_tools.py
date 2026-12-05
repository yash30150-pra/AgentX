"""Bounded, owner-bound reads of existing sandbox records."""
from app.core.config import get_settings
from app.models import SandboxLead, SandboxTicket
from app.tools.base import Tool


class SandboxRead(Tool):
    def __init__(self,db,owner):self.db=db;self.owner=owner
    def run(self,payload):
        if not get_settings().sandbox_workflows_enabled or self.owner is None:
            raise PermissionError('Sandbox reads are unavailable')
        query=self.db.query(self.model).filter(self.model.user_id==self.owner)
        if self.model is SandboxTicket:query=query.filter(SandboxTicket.status=='open')
        rows=query.order_by(self.model.created_at.desc(),self.model.id).limit(51).all()
        return {'mode':'SANDBOX','records':[self.serialize(row) for row in rows[:50]],'truncated':len(rows)>50}


class ListSandboxLeads(SandboxRead):
    name='list_sandbox_leads';description='Read owned sandbox CRM leads';model=SandboxLead
    def serialize(self,row):return {'id':str(row.id),'updated_at':row.updated_at.isoformat(),'company':row.company,'notes':row.notes[:2000],'notes_truncated':len(row.notes)>2000}


class ListOpenSupportTickets(SandboxRead):
    name='list_open_support_tickets';description='Read owned open sandbox support tickets';model=SandboxTicket
    def serialize(self,row):return {'id':str(row.id),'updated_at':row.updated_at.isoformat(),'title':row.title,'description':row.description[:2000],'description_truncated':len(row.description)>2000,'priority':row.priority,'status':row.status}
