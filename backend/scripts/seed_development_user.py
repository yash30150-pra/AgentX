"""Create or retrieve a harmless development-only user for local API testing."""
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.models import User

DEVELOPMENT_EMAIL = "agentx.dev@example.test"


def main() -> None:
    settings = get_settings()
    if settings.app_env.lower() not in {"development", "dev", "local"}:
        raise RuntimeError("This seed script may only run when APP_ENV is development, dev, or local.")

    factory = get_session_factory()
    if factory is None:
        raise RuntimeError("DATABASE_URL is not configured.")

    with factory() as session:
        user = session.query(User).filter(User.email == DEVELOPMENT_EMAIL).one_or_none()
        if user is None:
            user = User(name="AgentX Development User", email=DEVELOPMENT_EMAIL)
            session.add(user)
            session.commit()
            session.refresh(user)
        print(user.id)


if __name__ == "__main__":
    main()
