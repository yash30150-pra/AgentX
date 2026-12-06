from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import activity, agents, ai, approvals, agent, conversations, documents, health, sandbox_workflows, sandbox_leads, sandbox_tickets, sandbox_queue, research, provider_records, workspace_actions, provider_analysis
from app.core.config import get_settings
from app.core.request_logging import RequestLoggingMiddleware
from app.core.authentication import get_authenticated_identity
from fastapi import Depends

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    description="Authenticated owner-scoped AgentX API for conversations, specialist planning, evidence retrieval, approval-gated sandbox workflows, private documents, operational health, and authorized read-only provider evidence. Real email sending and external business mutations are disabled.",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key", "X-AgentX-Tavily-Key", "X-AgentX-Provider-Key"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(RequestLoggingMiddleware)
app.include_router(health.router)
app.include_router(health.router, prefix=settings.api_v1_prefix)
app.include_router(ai.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(agents.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(conversations.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(agent.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(approvals.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(activity.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(documents.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(sandbox_workflows.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(sandbox_leads.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(sandbox_tickets.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(sandbox_queue.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(research.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])
app.include_router(provider_records.router, prefix=settings.api_v1_prefix, dependencies=[Depends(get_authenticated_identity)])

app.include_router(workspace_actions.router,prefix=settings.api_v1_prefix,dependencies=[Depends(get_authenticated_identity)])
app.include_router(provider_analysis.router,prefix=settings.api_v1_prefix,dependencies=[Depends(get_authenticated_identity)])
