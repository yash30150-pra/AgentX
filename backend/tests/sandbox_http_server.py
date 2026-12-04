"""Isolated integration-test server. Never import this in the application."""
import os
from types import SimpleNamespace
from uuid import UUID

from fastapi import Header, HTTPException
from sqlalchemy import text
import uvicorn

from app.core.authentication import get_authenticated_identity, get_current_user
from app.core.database import get_engine
from app.main import app


def main():
    if os.environ.get("APP_ENV") != "test" or os.environ.get("AGENTX_ISOLATED_POSTGRES_TESTS") != "1":
        raise RuntimeError("Test-only server requires isolated test mode")
    engine = get_engine()
    url = engine.url
    if (url.host, url.port, url.database, url.username) != ("127.0.0.1",5433,"agentx_test","agentx_test"):
        raise RuntimeError("Unexpected test database")
    with engine.connect() as conn:
        if tuple(conn.execute(text("select current_database(), current_user")).one()) != ("agentx_test","agentx_test"):
            raise RuntimeError("Unexpected connected database")
    token = os.environ["AGENTX_TEST_HTTP_TOKEN"]
    if len(token) < 32:
        raise RuntimeError("Missing test server token")
    def user(x_test_user: str = Header(default=""), x_test_token: str = Header(default="")):
        if x_test_token != token: raise HTTPException(401)
        try: return SimpleNamespace(id=UUID(x_test_user))
        except ValueError: raise HTTPException(401) from None
    app.dependency_overrides[get_current_user] = user
    app.dependency_overrides[get_authenticated_identity] = lambda: SimpleNamespace(subject="isolated-test")
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["AGENTX_TEST_HTTP_PORT"]), log_level="error", access_log=False)


if __name__ == "__main__": main()
