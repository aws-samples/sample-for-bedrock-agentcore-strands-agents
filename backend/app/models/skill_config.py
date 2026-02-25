"""SQLAlchemy model for per-user skill configuration (skill_configs table)."""

from sqlalchemy import Column, String, Boolean, DateTime, Enum, func
from app.core.database import Base


class SkillConfig(Base):
    __tablename__ = "skill_configs"

    id = Column(String(36), primary_key=True)
    user_id = Column(String(255), nullable=False, index=True)
    skill_name = Column(String(255), nullable=False)
    source = Column(
        Enum("preset", "custom", "shared", name="skill_source"),
        default="preset",
    )
    source_path = Column(String(1000), nullable=True)
    is_enabled = Column(Boolean, default=True)
    installed_at = Column(DateTime, server_default=func.now())
