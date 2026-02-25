"""Admin router for user management."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.auth import get_current_user, AuthenticatedUser
from app.services.admin import AdminService
from app.schemas.auth import UserListResponse, UserStatusUpdateRequest, UserRoleUpdateRequest

router = APIRouter(prefix="/admin", tags=["admin"])


async def get_admin_service(
    db: AsyncSession = Depends(get_db),
) -> AdminService:
    """Dependency to get admin service."""
    return AdminService(db)


def require_super_admin(current_user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Dependency that requires super admin role."""
    if not current_user.user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super admin access required",
        )
    return current_user


def _user_to_response(u) -> dict:
    """Convert user model to response dict."""
    return UserListResponse(
        id=u.id,
        email=u.email,
        name=u.name,
        picture=u.picture,
        role=u.role,
        status=u.status,
        created_at=u.created_at.isoformat() if u.created_at else "",
        last_login=u.last_login.isoformat() if u.last_login else None,
    ).model_dump()


@router.get("/users", response_model=dict)
async def get_users(
    status_filter: Optional[str] = Query(None, description="Filter by status: pending, approved, rejected"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(require_super_admin),
    admin_service: AdminService = Depends(get_admin_service),
):
    """Get all users with optional filtering (super admin only)."""
    users, total = await admin_service.get_all_users(
        status_filter=status_filter,
        skip=skip,
        limit=limit,
    )
    
    return {
        "success": True,
        "data": {
            "users": [_user_to_response(u) for u in users],
            "total": total,
            "skip": skip,
            "limit": limit,
        }
    }


@router.get("/users/pending", response_model=dict)
async def get_pending_users(
    current_user: AuthenticatedUser = Depends(require_super_admin),
    admin_service: AdminService = Depends(get_admin_service),
):
    """Get all users pending approval (super admin only)."""
    users = await admin_service.get_pending_users()
    
    return {
        "success": True,
        "data": [_user_to_response(u) for u in users]
    }


@router.patch("/users/{user_id}/status", response_model=dict)
async def update_user_status(
    user_id: str,
    request: UserStatusUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_super_admin),
    admin_service: AdminService = Depends(get_admin_service),
):
    """Update user status (approve/reject) - super admin only."""
    try:
        user = await admin_service.update_user_status(
            user_id=user_id,
            new_status=request.status,
            admin_user=current_user.user,
        )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        return {"success": True, "data": _user_to_response(user)}
    except PermissionError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.patch("/users/{user_id}/role", response_model=dict)
async def update_user_role(
    user_id: str,
    request: UserRoleUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_super_admin),
    admin_service: AdminService = Depends(get_admin_service),
):
    """Update user role - super admin only."""
    try:
        user = await admin_service.update_user_role(
            user_id=user_id,
            new_role=request.role,
            admin_user=current_user.user,
        )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        return {"success": True, "data": _user_to_response(user)}
    except PermissionError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete("/users/{user_id}", response_model=dict)
async def delete_user(
    user_id: str,
    current_user: AuthenticatedUser = Depends(require_super_admin),
    admin_service: AdminService = Depends(get_admin_service),
):
    """Delete a user - super admin only."""
    try:
        success = await admin_service.delete_user(
            user_id=user_id,
            admin_user=current_user.user,
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        return {"success": True, "message": "User deleted successfully"}
    except PermissionError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        )


@router.post("/knowledge/republish-all", response_model=dict)
async def republish_all_knowledge(
    current_user: AuthenticatedUser = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    """Re-publish all published knowledge items to S3.

    Fixes items whose S3 upload failed silently during original publish.
    Super admin only.
    """
    from app.services.knowledge_base import KnowledgeBaseService

    service = KnowledgeBaseService(db)
    result = await service.republish_all()
    await db.commit()
    return {"success": True, "data": result}

