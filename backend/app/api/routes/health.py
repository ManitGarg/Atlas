import logging

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.dependencies import get_db

router = APIRouter(tags=["Health"])
logger = logging.getLogger("atlas.health")


@router.get("/")
def root() -> dict[str, str]:
    """Return lightweight service metadata without querying the database."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "ok",
    }


@router.get("/health/live")
def liveness() -> dict[str, str]:
    """Liveness probe indicating the API process is responsive."""
    return {"status": "alive"}


@router.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    """Readiness probe verifying PostgreSQL connectivity via SELECT 1."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("readiness_check_failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unready", "database": "disconnected"},
        )

    return {"status": "ready", "database": "connected"}
