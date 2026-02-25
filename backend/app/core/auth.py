"""Authentication middleware and dependencies for FastAPI."""

from typing import Optional
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.redis import get_session_storage, SessionStorage
from app.services.auth import AuthService
from app.models.user import User

# HTTP Bearer token security scheme
security = HTTPBearer(auto_error=False)


class AuthenticatedUser:
    """Container for authenticated user information."""
    
    def __init__(self, user: User, session_id: str, session_data: dict):
        self.user = user
        self.session_id = session_id
        self.session_data = session_data
    
    @property
    def user_id(self) -> str:
        return self.user.id
    
    @property
    def email(self) -> str:
        return self.user.email


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
    session_storage: SessionStorage = Depends(get_session_storage),
) -> AuthenticatedUser:
    """
    Dependency to get the current authenticated user.
    
    Supports two auth modes:
    1. Bearer JWT token (normal user auth)
    2. X-Internal-Key + X-User-Id headers (agent tool → backend API)
    """
    # Check internal auth first (agent tools calling backend)
    internal_key = request.headers.get("X-Internal-Key")
    internal_user_id = request.headers.get("X-User-Id")
    if internal_key and internal_user_id:
        from app.core.config import get_settings
        settings = get_settings()
        if internal_key != settings.resolved_internal_api_key:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid internal key")
        from sqlalchemy import select
        result = await db.execute(select(User).where(User.id == internal_user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
        return AuthenticatedUser(user=user, session_id="internal", session_data={"user_id": internal_user_id})

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    token = credentials.credentials
    auth_service = AuthService(db, session_storage)
    
    # Validate token and session
    session_info = await auth_service.validate_session(token)
    if session_info is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Get user from database
    user = await auth_service.get_user_by_id(session_info["user_id"])
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return AuthenticatedUser(
        user=user,
        session_id=session_info["session_id"],
        session_data=session_info,
    )


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
    session_storage: SessionStorage = Depends(get_session_storage),
) -> Optional[AuthenticatedUser]:
    """
    Dependency to optionally get the current authenticated user.
    
    Returns None if no valid authentication is provided instead of raising an exception.
    Useful for endpoints that work differently for authenticated vs anonymous users.
    """
    if credentials is None:
        return None
    
    try:
        return await get_current_user(credentials, db, session_storage)
    except HTTPException:
        return None


def require_user(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """
    Dependency that requires an authenticated user.
    
    This is an alias for get_current_user that makes the intent clearer in route definitions.
    """
    return user
