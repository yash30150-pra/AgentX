"""Explicit provider and AI consent; reuse existing authorization before any read."""
from typing import Literal
from fastapi import APIRouter, Depends, Request, Response, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from app.core.authentication import get_current_user
from app.core.database import get_db_session
from app.api.routes.provider_records import lookup, RecordLookup
from app.api.routes.research import research, UserResearchRequest
from app.services.provider_analysis_service import analyze_provider_evidence
from app.services.provider_security import contains_credential

router=APIRouter(prefix='/providers',tags=['provider evidence'])


class ProviderAnalysisRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    record_id: str | None=Field(default=None,min_length=1,max_length=64)
    query: str | None=Field(default=None,min_length=1,max_length=400)
    confirm_external_transmission: StrictBool
    confirm_ai_transmission: StrictBool
    specialist: Literal['supervisor','sales','support']='supervisor'

    @model_validator(mode='after')
    def consent(self):
        if not self.confirm_external_transmission or not self.confirm_ai_transmission:
            raise ValueError('Both provider and AI transmission consent are required.')
        return self


@router.post('/{provider}/analyze')
def analyze(provider:Literal['tavily','hubspot','resend'],data:ProviderAnalysisRequest,request:Request,response:Response,
            db:Session=Depends(get_db_session),user=Depends(get_current_user)):
    if provider=='tavily':
        if data.query is None or data.record_id is not None:raise HTTPException(422,'A research query is required.')
        # Validate before calling existing route/service. No arbitrary URLs or body credentials.
        from pydantic import ValidationError
        try:search=UserResearchRequest(query=data.query,max_results=3,confirm_external_transmission=True)
        except ValidationError:raise HTTPException(422,'Invalid research query.') from None
        result=research(search,request,response,user)
        evidence=result.model_dump(mode='json')
        credential=request.headers.get('X-AgentX-Tavily-Key','')
    else:
        if data.record_id is None or data.query is not None:raise HTTPException(422,'An exact provider record is required.')
        result=lookup(provider,RecordLookup(record_id=data.record_id,confirm_external_transmission=True),request,response,user)
        from pydantic import TypeAdapter
        evidence=TypeAdapter(type(result)).dump_python(result,mode='json')
        credential=request.headers.get('X-AgentX-Provider-Key','')
    # Defensive rejection of a provider echo before persistence or AI transmission.
    if contains_credential(evidence,credential):raise HTTPException(502,'Provider evidence is unavailable.')
    response.headers['Cache-Control']='no-store'
    try:
        return analyze_provider_evidence(db,user.id,provider,evidence,data.specialist,research_query=data.query if provider=='tavily' else None)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503,'Provider evidence review could not be saved.') from None
