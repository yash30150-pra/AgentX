from fastapi import APIRouter, HTTPException, status

from app.schemas import AITestRequest, AITestResponse
from app.services.gemini_service import GeminiConfigurationError, GeminiUpstreamError, generate_response
from app.core.config import get_settings

router = APIRouter(prefix="/ai", tags=["AI"])


@router.post("/test", response_model=AITestResponse, summary="Test Gemini generation")
def test_gemini(payload: AITestRequest) -> AITestResponse:
    if get_settings().app_env != "development":
        raise HTTPException(status_code=404, detail="Not found")
    try:
        model, response = generate_response(payload.prompt)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return AITestResponse(status="success", model=model, response=response)
