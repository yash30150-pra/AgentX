"""Disabled, read-only Resend status adapter; no email can be sent here.

This transport is not an authorization boundary and is deliberately not wired
to an API or worker. A future caller must first bind the credential and message
ID to the authenticated owner. Never use a shared credential as user identity.
"""
import json
from dataclasses import dataclass
from uuid import UUID
import httpx
from pydantic import SecretStr
from app.core.config import get_settings

_BASE="https://api.resend.com/emails/"
_MAX_BODY=64*1024
_EVENTS=frozenset({"sent","delivered","delivery_delayed","complained","bounced","opened","clicked","failed","scheduled","canceled"})


class ResendStatusError(RuntimeError):
    def __init__(self, code: str):
        self.code=code
        super().__init__("Email status could not be retrieved.")


@dataclass(frozen=True)
class ResendStatus:
    email_id: UUID
    event: str
    mode: str = "LIVE_READ_ONLY"


def retrieve_status(email_id: UUID, *, credential: SecretStr, settings=None, transport: httpx.BaseTransport | None = None) -> ResendStatus:
    """Fetch bounded, non-content status for a caller-authorized provider ID."""
    settings=settings or get_settings()
    if not settings.resend_status_enabled: raise ResendStatusError("status_disabled")
    if not isinstance(email_id,UUID) or not isinstance(credential,SecretStr): raise ResendStatusError("invalid_request")
    key=credential.get_secret_value()
    if not key or len(key)>1024 or any(ord(ch)<33 or ord(ch)>126 for ch in key): raise ResendStatusError("invalid_configuration")
    timeout=httpx.Timeout(connect=5.0,read=10.0,write=5.0,pool=5.0)
    try:
        with httpx.Client(timeout=timeout,follow_redirects=False,transport=transport) as client:
            with client.stream("GET",_BASE+str(email_id),headers={"Authorization":f"Bearer {key}"}) as response:
                if response.status_code in {401,403}: raise ResendStatusError("authentication_failed")
                if response.status_code==404: raise ResendStatusError("not_found")
                if response.status_code==429: raise ResendStatusError("rate_limited")
                if response.status_code>=500: raise ResendStatusError("provider_unavailable")
                if response.status_code!=200: raise ResendStatusError("provider_error")
                body=bytearray()
                for block in response.iter_bytes():
                    if len(body)+len(block)>_MAX_BODY: raise ResendStatusError("invalid_response")
                    body.extend(block)
        data=json.loads(body)
        if not isinstance(data,dict) or UUID(data.get("id","")) != email_id: raise ValueError
        event=data.get("last_event")
        return ResendStatus(email_id=email_id,event=event if isinstance(event,str) and event in _EVENTS else "unknown")
    except ResendStatusError:
        raise
    except httpx.RequestError:
        raise ResendStatusError("provider_unavailable") from None
    except (ValueError,TypeError,AttributeError):
        raise ResendStatusError("invalid_response") from None
