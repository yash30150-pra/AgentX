"""Disabled-by-default, read-only HubSpot company lookup.

This adapter is not an authorization boundary. A future caller must bind both
the credential and company ID to an authenticated owner before enabling it.
It is deliberately not connected to routes, agents, or workers.
"""
import json
import re
from dataclasses import dataclass

import httpx
from pydantic import SecretStr

_BASE = "https://api.hubapi.com/crm/v3/objects/companies/"
_MAX_BODY = 64 * 1024
_ID = re.compile(r"[1-9][0-9]{0,31}\Z")


class HubSpotLookupError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__("Company lookup could not be completed.")


@dataclass(frozen=True)
class HubSpotCompany:
    company_id: str
    name: str | None
    domain: str | None
    mode: str = "LIVE_READ_ONLY"


def lookup_company(company_id: str, *, credential: SecretStr, enabled: bool = False,
                   transport: httpx.BaseTransport | None = None) -> HubSpotCompany:
    """Fetch only name and domain; never perform mutations or automatic retries."""
    if enabled is not True:
        raise HubSpotLookupError("lookup_disabled")
    if not isinstance(company_id, str) or not _ID.fullmatch(company_id) or not isinstance(credential, SecretStr):
        raise HubSpotLookupError("invalid_request")
    key = credential.get_secret_value()
    if not key or len(key) > 1024 or any(ord(ch) < 33 or ord(ch) > 126 for ch in key):
        raise HubSpotLookupError("invalid_configuration")
    timeout = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False, transport=transport) as client:
            with client.stream("GET", _BASE + company_id, params={"properties": "name,domain"},
                               headers={"Authorization": f"Bearer {key}"}) as response:
                if response.status_code in {401, 403}:
                    raise HubSpotLookupError("authentication_failed")
                if response.status_code == 404:
                    raise HubSpotLookupError("not_found")
                if response.status_code == 429:
                    raise HubSpotLookupError("rate_limited")
                if response.status_code >= 500:
                    raise HubSpotLookupError("provider_unavailable")
                if response.status_code != 200:
                    raise HubSpotLookupError("provider_error")
                body = bytearray()
                for block in response.iter_bytes():
                    if len(body) + len(block) > _MAX_BODY:
                        raise HubSpotLookupError("invalid_response")
                    body.extend(block)
        data = json.loads(body)
        if not isinstance(data, dict) or data.get("id") != company_id or not isinstance(data.get("properties"), dict):
            raise ValueError
        name = data["properties"].get("name")
        domain = data["properties"].get("domain")
        for value in (name, domain):
            if value is not None and (not isinstance(value, str) or len(value) > 1024 or any(ord(ch) < 32 for ch in value)):
                raise ValueError
        return HubSpotCompany(company_id=company_id, name=name, domain=domain)
    except HubSpotLookupError:
        raise
    except httpx.RequestError:
        raise HubSpotLookupError("provider_unavailable") from None
    except (ValueError, TypeError, AttributeError, UnicodeError):
        raise HubSpotLookupError("invalid_response") from None
