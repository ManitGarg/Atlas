from app.db.base import Base
from app.db.session import engine

# Import model registry so all models are attached to Base.metadata
import app.models  # noqa: F401


def init_db() -> None:
    """Create tables directly from metadata.

    NOTE: Schema changes should be managed exclusively via Alembic migrations.
    This helper is retained temporarily until Batch 4 removes the startup call.
    """
    Base.metadata.create_all(bind=engine)
