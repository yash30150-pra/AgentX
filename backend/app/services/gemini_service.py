import logging
import re
import time
from collections.abc import Mapping
from collections.abc import Callable

from google import genai
from google.genai import types

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class GeminiConfigurationError(RuntimeError):
    pass


class GeminiUpstreamError(RuntimeError):
    pass


_SAFE_PROVIDER_CODES = frozenset({
    "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED", "INVALID_ARGUMENT",
    "FAILED_PRECONDITION", "PERMISSION_DENIED", "UNAUTHENTICATED", "INTERNAL",
    "NOT_FOUND", "CANCELLED", "ABORTED", "ALREADY_EXISTS", "DATA_LOSS",
    "OUT_OF_RANGE", "UNIMPLEMENTED", "UNKNOWN", "RATE_LIMIT", "BAD_REQUEST",
    "MODEL_NOT_FOUND", "API_KEY_INVALID",
})


def _safe_provider_value(value: object) -> str | None:
    """Keep recognized codes or small numeric values, never arbitrary text."""
    if isinstance(value, bool) or not isinstance(value,(str,int)):
        return None
    text=str(value)
    return text if text in _SAFE_PROVIDER_CODES or re.fullmatch(r"[0-9]{1,6}",text) else None


def _error_attribute(error: object, name: str) -> object | None:
    value = getattr(error, name, None)
    if value is not None:
        return value
    nested = getattr(error, "error", None)
    if isinstance(nested, Mapping):
        return nested.get(name)
    return getattr(nested, name, None)


def _gemini_failure_details(error: Exception) -> dict[str, object]:
    """Extract safe, structured diagnostics from SDK/HTTP exceptions."""
    response = getattr(error, "response", None)
    status = _error_attribute(error, "status_code") or getattr(response, "status_code", None)
    if not isinstance(status, int):
        candidate = _error_attribute(error, "code")
        status = candidate if isinstance(candidate, int) else None

    headers = getattr(response, "headers", None) or getattr(error, "headers", None) or {}
    retry_after = None
    if isinstance(headers, Mapping):
        retry_after = _safe_provider_value(headers.get("retry-after") or headers.get("Retry-After"))

    provider_code = _safe_provider_value(_error_attribute(error, "code"))
    provider_category = _safe_provider_value(
        _error_attribute(error, "category") or _error_attribute(error, "status") or _error_attribute(error, "reason")
    )
    retryable = status in {408, 429, 500, 502, 503, 504} or error.__class__.__name__.lower() in {
        "timeout", "timeouterror", "connecterror", "connectionerror"
    }
    return {
        "exception_type": error.__class__.__name__,
        "http_status": status,
        "provider_code": provider_code,
        "provider_category": provider_category,
        "retry_after": retry_after,
        "retryable": retryable,
    }


def generate_response(prompt: str, *, sleep: Callable[[float], None] = time.sleep, response_schema: dict | None = None) -> tuple[str, str]:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured.")
    if not settings.gemini_model:
        raise GeminiConfigurationError("GEMINI_MODEL is not configured. Set it to a model available to your Gemini account.")
    retries=getattr(settings,"gemini_generation_max_retries",0)
    for attempt in range(retries+1):
        client=None
        try:
            client = genai.Client(api_key=settings.gemini_api_key,http_options=types.HttpOptions(timeout=getattr(settings,"gemini_timeout_ms",30000)))
            options = {'config':types.GenerateContentConfig(response_mime_type='application/json',response_json_schema=response_schema)} if response_schema is not None else {}
            result = client.models.generate_content(model=settings.gemini_model, contents=prompt, **options)
            response_text = (getattr(result, "text", None) or "").strip()
            break
        except Exception as exc:
            # Log structured safe fields only; never include the prompt,
            # exception message, credentials, headers or provider body.
            detail=_gemini_failure_details(exc)
            logger.warning("gemini_api_failure", extra={"gemini_failure": detail})
            if not detail["retryable"] or attempt >= retries:
                raise GeminiUpstreamError("Gemini request failed. Verify the configured model and API key permissions.") from exc
            retry_after=detail.get("retry_after")
            delay=min(5.0,float(retry_after)) if isinstance(retry_after,str) and retry_after.isdigit() else 0.25*(2**attempt)
            sleep(delay)
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    logger.warning("gemini_client_close_failed")
    if not response_text:
        raise GeminiUpstreamError("Gemini returned an empty response.")
    return settings.gemini_model, response_text
