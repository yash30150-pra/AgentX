from app.tools.base import Tool
from app.tools.crm_tools import CreateSalesDraft, QualifyLead, SearchLeads, UpdateCRMLead
from app.tools.support_tools import ClassifySupportTicket


def get_tool(name: str) -> Tool | None:
    """Create a registered mock tool by its declared workflow name."""
    tools: dict[str, type[Tool]] = {
        "search_leads": SearchLeads,
        "qualify_lead": QualifyLead,
        "create_sales_draft": CreateSalesDraft,
        "update_crm_lead": UpdateCRMLead,
        "classify_support_ticket": ClassifySupportTicket,
    }
    tool_type = tools.get(name)
    return tool_type() if tool_type else None
