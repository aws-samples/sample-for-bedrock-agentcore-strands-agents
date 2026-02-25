"""Admin service for user management."""

from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.user import User

# Valid status and role values
VALID_STATUSES = ('pending', 'approved', 'rejected')
VALID_ROLES = ('user', 'admin', 'super_admin')


class AdminService:
    """Service for admin operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def get_all_users(
        self,
        status_filter: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[List[User], int]:
        """Get all users with optional status filter."""
        query = select(User)
        count_query = select(func.count(User.id))
        
        if status_filter and status_filter in VALID_STATUSES:
            query = query.where(User.status == status_filter)
            count_query = count_query.where(User.status == status_filter)
        
        # Get total count
        count_result = await self.db.execute(count_query)
        total = count_result.scalar() or 0
        
        # Get users with pagination
        query = query.order_by(User.created_at.desc()).offset(skip).limit(limit)
        result = await self.db.execute(query)
        users = result.scalars().all()
        
        return list(users), total
    
    async def get_pending_users(self) -> List[User]:
        """Get all users pending approval."""
        result = await self.db.execute(
            select(User)
            .where(User.status == 'pending')
            .order_by(User.created_at.desc())
        )
        return list(result.scalars().all())
    
    async def update_user_status(
        self,
        user_id: str,
        new_status: str,
        admin_user: User,
    ) -> Optional[User]:
        """Update user status (approve/reject)."""
        # Only admins can update status
        if not admin_user.is_admin:
            raise PermissionError("Only admins can update user status")
        
        # Validate status
        if new_status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {new_status}")
        
        # Get user
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            return None
        
        # Cannot modify super admin
        if user.is_super_admin and not admin_user.is_super_admin:
            raise PermissionError("Cannot modify super admin")
        
        # Update status
        user.status = new_status
        await self.db.flush()
        await self.db.refresh(user)
        return user
    
    async def update_user_role(
        self,
        user_id: str,
        new_role: str,
        admin_user: User,
    ) -> Optional[User]:
        """Update user role (only super admin can do this)."""
        # Only super admin can change roles
        if not admin_user.is_super_admin:
            raise PermissionError("Only super admin can change user roles")
        
        # Validate role
        if new_role not in VALID_ROLES:
            raise ValueError(f"Invalid role: {new_role}")
        
        # Get user
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            return None
        
        # Cannot demote yourself
        if user.id == admin_user.id:
            raise PermissionError("Cannot change your own role")
        
        # Update role
        user.role = new_role
        await self.db.flush()
        await self.db.refresh(user)
        return user
    
    async def delete_user(
        self,
        user_id: str,
        admin_user: User,
    ) -> bool:
        """Delete a user (only super admin can do this)."""
        # Only super admin can delete users
        if not admin_user.is_super_admin:
            raise PermissionError("Only super admin can delete users")
        
        # Get user
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            return False
        
        # Cannot delete yourself
        if user.id == admin_user.id:
            raise PermissionError("Cannot delete yourself")
        
        # Cannot delete super admin
        if user.is_super_admin:
            raise PermissionError("Cannot delete super admin")
        
        await self.db.delete(user)
        await self.db.flush()
        return True
