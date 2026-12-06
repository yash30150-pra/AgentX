from fastapi import APIRouter, status

from app.core.config import get_settings
from app.core.database import check_database_connection

router = APIRouter(tags=["health"])


@router.get("/", summary="API welcome")
def root() -> dict[str, str]:
    return {"name": get_settings().app_name, "status": "online", "docs": "/docs"}


@router.get("/health", summary="Application health")
def health() -> dict[str, str]:
    return {"status": "healthy", "environment": get_settings().app_env}


@router.get("/health/database", summary="Test the PostgreSQL connection")
def database_health():
    connected, message = check_database_connection()
    if not connected:
        return {"status": "disconnected", "message": message}
    return {"status": "connected", "message": message}


@router.get('/health/readiness',summary='Observed dependency readiness; providers are not called')
def observed_readiness():
    from fastapi.responses import JSONResponse
    from app.services.operational_health_service import readiness
    result=readiness()
    return JSONResponse(result,status_code=200 if result['status']=='ready' else 503)
