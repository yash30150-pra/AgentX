"""Explicit opt-in, caller-credentialed research; no autonomous execution."""
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ConfigDict, StrictBool, field_validator

from app.core.authentication import get_current_user
from app.core.config import get_settings
from app.services.tavily_service import TavilyError, TavilySearchInput, TavilySearchOutput, search_public_web
from app.services.provider_security import contains_credential

router = APIRouter(prefix="/research", tags=["research"])


class UserResearchRequest(TavilySearchInput):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirm_external_transmission: StrictBool

    @field_validator('confirm_external_transmission')
    @classmethod
    def consent(cls,value):
        if value is not True:raise ValueError('Explicit research consent is required.')
        return value


@router.post('/search', response_model=TavilySearchOutput)
def research(data: UserResearchRequest, request: Request, response: Response,
             user=Depends(get_current_user)):
    """Search only when caller consents and supplies their own ephemeral key.

    Credentials are not stored, shared with other users, returned, or used by
    workers. The result is untrusted evidence, never authorization for action.
    """
    settings = get_settings()
    if not settings.tavily_user_search_enabled or not settings.tavily_research_enabled:
        raise HTTPException(503, 'External research is disabled.')
    key = request.headers.get('x-agentx-tavily-key', '')
    if not key or len(key) > 512 or any(ord(char) < 33 or ord(char) > 126 for char in key):
        raise HTTPException(400, 'A valid caller-supplied research credential is required.')
    try:
        result = search_public_web(
            TavilySearchInput(query=data.query, max_results=data.max_results),
            settings=SimpleNamespace(tavily_research_enabled=True, tavily_api_key=key),
        )
    except TavilyError as exc:
        status = {'research_rate_limited': 429, 'research_unavailable': 503}.get(exc.code, 502)
        raise HTTPException(status, 'External research could not be completed.') from None
    response.headers['Cache-Control'] = 'no-store'
    if contains_credential(result.model_dump(mode='json'),key):
        raise HTTPException(502,'External research could not be completed.')
    return result
