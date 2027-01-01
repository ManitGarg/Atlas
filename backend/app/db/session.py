from sqlalchemy import create_engine, pool
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

engine_kwargs = {
    "echo": settings.DB_ECHO,
    "pool_pre_ping": True,
}
if settings.DB_USE_NULL_POOL:
    # Avoid holding idle pooled connections inside ephemeral serverless instances.
    engine_kwargs["poolclass"] = pool.NullPool

engine = create_engine(
    settings.DATABASE_URL,
    **engine_kwargs,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)
