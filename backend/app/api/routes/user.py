from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.user import UserResponse, UserUpdate
from app.services import auth_service, user_service

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return current_user


@router.put("/me", response_model=UserResponse)
def update_current_user(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update allowed profile fields for the authenticated user."""
    return user_service.update_user(db, current_user, payload)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_current_user(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Soft-delete the authenticated account and revoke all active refresh-token families."""
    auth_service.deactivate_account(db, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
