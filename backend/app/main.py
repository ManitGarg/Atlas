from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestIDMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan hook (no automatic schema creation on startup)."""
    configure_logging()
    yield


app = FastAPI(
    title="Atlas API",
    description="Backend API for Atlas - Personal Student Operating System",
    version="1.0.0",
    lifespan=lifespan,
)

# Register RequestIDMiddleware inside CORSMiddleware so CORS runs outermost
# (handling preflight OPTIONS immediately and attaching headers to error responses).
app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Retry-After"],
)
register_exception_handlers(app)

app.include_router(health_router)
app.include_router(api_router)
