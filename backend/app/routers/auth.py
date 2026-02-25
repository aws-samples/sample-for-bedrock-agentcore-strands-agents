"""Authentication router for Google OAuth endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.auth import GoogleAuthRequest, GitHubAuthRequest, CognitoAuthRequest, AuthResponse, LogoutRequest, UserResponse
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import get_settings, Settings
from app.core.database import get_db
from app.core.redis import get_session_storage, SessionStorage
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["authentication"])


async def get_auth_service(
    db: AsyncSession = Depends(get_db),
    session_storage: SessionStorage = Depends(get_session_storage),
) -> AuthService:
    """Dependency to get auth service."""
    return AuthService(db, session_storage)


@router.post("/google/callback", response_model=AuthResponse)
async def google_auth_callback(
    request: GoogleAuthRequest,
    auth_service: AuthService = Depends(get_auth_service),
):
    """
    Handle Google OAuth callback and create session.
    
    Exchanges the authorization code for tokens, retrieves user info,
    creates or updates the user in the database, and returns a JWT token.
    """
    try:
        access_token, user = await auth_service.authenticate_with_google(
            code=request.code,
            redirect_uri=request.redirect_uri,
        )
        
        return AuthResponse(
            access_token=access_token,
            user=UserResponse(
                id=user.id,
                email=user.email,
                name=user.name,
                picture=user.picture or "",
                role=user.role,
                status=user.status,
            )
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Authentication failed: {str(e)}",
        )


@router.post("/github/callback", response_model=AuthResponse)
async def github_auth_callback(
    request: GitHubAuthRequest,
    auth_service: AuthService = Depends(get_auth_service),
):
    """
    Handle GitHub OAuth callback and create session.
    
    Exchanges the authorization code for tokens, retrieves user info,
    creates or updates the user in the database, and returns a JWT token.
    """
    try:
        access_token, user = await auth_service.authenticate_with_github(
            code=request.code,
            redirect_uri=request.redirect_uri,
        )
        
        return AuthResponse(
            access_token=access_token,
            user=UserResponse(
                id=user.id,
                email=user.email,
                name=user.name,
                picture=user.picture or "",
                role=user.role,
                status=user.status,
            )
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Authentication failed: {str(e)}",
        )


@router.post("/cognito/callback", response_model=AuthResponse)
async def cognito_auth_callback(
    request: CognitoAuthRequest,
    auth_service: AuthService = Depends(get_auth_service),
):
    """
    Handle Amazon Cognito OAuth callback and create session.
    
    Exchanges the authorization code for tokens, retrieves user info,
    creates or updates the user in the database, and returns a JWT token.
    """
    try:
        access_token, user = await auth_service.authenticate_with_cognito(
            code=request.code,
            redirect_uri=request.redirect_uri,
        )
        
        return AuthResponse(
            access_token=access_token,
            user=UserResponse(
                id=user.id,
                email=user.email,
                name=user.name,
                picture=user.picture or "",
                role=user.role,
                status=user.status,
            )
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Authentication failed: {str(e)}",
        )


@router.post("/logout")
async def logout(
    request: LogoutRequest,
    auth_service: AuthService = Depends(get_auth_service),
):
    """
    Logout user and invalidate session.
    
    Removes the session from Redis, making the JWT token invalid
    for future requests.
    """
    try:
        await auth_service.logout(request.session_id)
        return {"success": True, "message": "Logged out successfully"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Logout failed: {str(e)}",
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    auth_service: AuthService = Depends(get_auth_service),
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
):
    """
    Get current user information from database.
    
    This endpoint fetches the latest user data from the database,
    ensuring the client has up-to-date role and status information.
    """
    from app.core.auth import get_current_user
    from app.core.redis import get_session_storage
    from app.core.database import get_db
    
    token = credentials.credentials
    
    # Validate session
    session_info = await auth_service.validate_session(token)
    if session_info is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    
    # Get fresh user data from database
    user = await auth_service.get_user_by_id(session_info["user_id"])
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    
    return UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        picture=user.picture or "",
        role=user.role,
        status=user.status,
    )


@router.put("/timezone")
async def update_timezone(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update user timezone (called by frontend on login)."""
    body = await request.json()
    tz = body.get("timezone", "")
    if not tz:
        raise HTTPException(status_code=400, detail="timezone required")
    user.user.timezone = tz
    db.add(user.user)
    await db.commit()
    return {"ok": True}
