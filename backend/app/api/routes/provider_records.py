"""Explicit owner-authorized lookups for individual external records."""
import hashlib
import hmac
from dataclasses import asdict
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, model_validator

from app.core.authentication import get_current_user
from app.core.config import get_settings
from app.services.hubspot_lookup_service import HubSpotCompany, HubSpotLookupError, lookup_company
from app.services.resend_status_service import ResendStatus, ResendStatusError, retrieve_status
from app.services.provider_security import contains_credential

router = APIRouter(prefix="/providers", tags=["provider records"])


class RecordLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_id: str = Field(min_length=1, max_length=64)
    confirm_external_transmission: StrictBool

    @model_validator(mode="after")
    def require_consent(self):
        if not self.confirm_external_transmission:
            raise ValueError("Confirm the provider lookup before submitting.")
        return self


@router.post("/{provider}/lookup", response_model=HubSpotCompany | ResendStatus)
def lookup(provider: Literal["hubspot", "resend"], data: RecordLookup, request: Request,
           response: Response, user=Depends(get_current_user)):
    settings = get_settings()
    enabled = settings.hubspot_lookup_enabled if provider == "hubspot" else settings.resend_status_enabled
    if not enabled:
        raise HTTPException(503, "Provider lookup is disabled.")
    key = request.headers.get("X-AgentX-Provider-Key", "")
    if not key or len(key) > 1024 or not key.isascii() or any(not 33 <= ord(c) <= 126 for c in key):
        raise HTTPException(400, "A valid provider credential is required.")
    fingerprint = hashlib.sha256(key.encode("ascii")).hexdigest()
    if not any(grant.owner_id == user.id and grant.provider == provider and grant.record_id == data.record_id
               and hmac.compare_digest(grant.credential_sha256, fingerprint) for grant in settings.provider_read_grants):
        raise HTTPException(404, "Provider record unavailable.")
    try:
        if provider == "hubspot":
            result = lookup_company(data.record_id, credential=SecretStr(key), enabled=True)
        else:
            result = retrieve_status(UUID(data.record_id), credential=SecretStr(key), settings=settings)
    except ValueError:
        raise HTTPException(422, "Invalid provider record identifier.") from None
    except (HubSpotLookupError, ResendStatusError) as exc:
        code = {"not_found":404, "rate_limited":429, "provider_unavailable":503, "invalid_request":422}.get(exc.code,502)
        raise HTTPException(code, "Provider record unavailable.") from None
    response.headers["Cache-Control"] = "no-store"
    if contains_credential(asdict(result),key):
        raise HTTPException(502,"Provider record unavailable.")
    return result
