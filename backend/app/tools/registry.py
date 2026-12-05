from app.tools.base import Tool
from app.tools.crm_tools import CreateSalesDraft, QualifyLead, SearchLeads, UpdateCRMLead
from app.tools.support_tools import ClassifySupportTicket


def get_tool(name: str, *, db=None, owner=None) -> Tool | None:
    """Resolve a tool, binding sandbox reads to a trusted database and owner."""
    if name in {'list_sandbox_leads','list_open_support_tickets'}:
        from app.tools.sandbox_read_tools import ListSandboxLeads, ListOpenSupportTickets
        if db is None or owner is None:return None
        return (ListSandboxLeads if name=='list_sandbox_leads' else ListOpenSupportTickets)(db,owner)
    tools: dict[str, type[Tool]] = {
        "search_leads": SearchLeads,
        "qualify_lead": QualifyLead,
        "create_sales_draft": CreateSalesDraft,
        "update_crm_lead": UpdateCRMLead,
        "classify_support_ticket": ClassifySupportTicket,
    }
    tool_type = tools.get(name)
    return tool_type() if tool_type else None
