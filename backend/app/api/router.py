from fastapi import APIRouter

from app.api.routes.academic import router as academic_router
from app.api.routes.ai import router as ai_router
from app.api.routes.auth import router as auth_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.finance import router as finance_router
from app.api.routes.knowledge import router as knowledge_router
from app.api.routes.study import router as study_router
from app.api.routes.user import router as user_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth_router)
api_router.include_router(user_router)
api_router.include_router(academic_router)
api_router.include_router(knowledge_router)
api_router.include_router(study_router)
api_router.include_router(finance_router)
api_router.include_router(dashboard_router)
api_router.include_router(ai_router)
