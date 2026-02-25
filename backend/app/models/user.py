from enum import Enum as PyEnum
from sqlalchemy import Column, String, DateTime, Enum, func
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.config import get_settings


class UserRole(str, PyEnum):
    """User role enum."""
    USER = "user"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


class UserStatus(str, PyEnum):
    """User status enum."""
    PENDING = "pending"      # Pending approval
    APPROVED = "approved"    # Approved
    REJECTED = "rejected"    # Rejected


def get_super_admin_emails() -> list[str]:
    """Get super admin emails from config."""
    return get_settings().super_admin_emails_list


class User(Base):
    __tablename__ = "users"

    id = Column(String(255), primary_key=True)  # Google user ID
    email = Column(String(255), nullable=False, unique=True, index=True)
    name = Column(String(255), nullable=False)
    picture = Column(String(500), nullable=True)
    role = Column(
        Enum('user', 'admin', 'super_admin', name='userrole'),
        default='user',
        nullable=False
    )
    status = Column(
        Enum('pending', 'approved', 'rejected', name='userstatus'),
        default='pending',
        nullable=False
    )
    created_at = Column(DateTime, server_default=func.now())
    last_login = Column(DateTime, server_default=func.now(), onupdate=func.now())
    timezone = Column(String(50), default="Asia/Shanghai")

    # Relationships
    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    deliverables = relationship("Deliverable", back_populates="user", cascade="all, delete-orphan")

    @property
    def is_super_admin(self) -> bool:
        return self.role == 'super_admin'
    
    @property
    def is_admin(self) -> bool:
        return self.role in ('admin', 'super_admin')
    
    @property
    def is_approved(self) -> bool:
        return self.status == 'approved'

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, role={self.role}, status={self.status})>"
