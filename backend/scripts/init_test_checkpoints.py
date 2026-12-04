"""Initialize LangGraph tables ONLY in the approved disposable test DB."""
from sqlalchemy import text
from app.core.config import get_settings
from app.core.database import get_engine
from app.graph.sandbox_checkpoints import checkpoint_saver


def main():
    if get_settings().app_env != "test": raise RuntimeError("Test mode is required")
    engine=get_engine(); url=engine.url
    if (url.host,url.port,url.database,url.username)!=("127.0.0.1",5433,"agentx_test","agentx_test"):
        raise RuntimeError("Unexpected database target")
    with engine.begin() as conn:
        if tuple(conn.execute(text("select current_database(), current_user")).one()) != ("agentx_test","agentx_test"):
            raise RuntimeError("Unexpected database identity")
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS agentx_checkpoints"))
    with checkpoint_saver() as saver: saver.setup()
    print("Initialized checkpoint schema in the isolated test database.")


if __name__ == "__main__": main()
