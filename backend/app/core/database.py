from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker, AsyncEngine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from sqlalchemy import text
from app.core.config import get_settings
from typing import Optional
import os

settings = get_settings()

# Lambda environment detection
IS_LAMBDA = os.environ.get('AWS_LAMBDA_FUNCTION_NAME') is not None


def get_engine() -> AsyncEngine:
    # In Lambda, create a new engine each time to avoid event loop issues
    pool_class = NullPool if IS_LAMBDA else None
    engine_kwargs = {
        "echo": settings.debug,
        "pool_pre_ping": True,
    }
    if IS_LAMBDA:
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs.update({
            "pool_size": 5,
            "max_overflow": 10,
            "pool_timeout": 30,
            "pool_recycle": 1800,
        })
    return create_async_engine(settings.database_url, **engine_kwargs)


def get_session_maker() -> async_sessionmaker:
    return async_sessionmaker(
        get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
    )

# Legacy compatibility
def async_session_maker():
    return get_session_maker()()


class Base(DeclarativeBase):
    """Base class for all database models."""
    pass


async def get_db() -> AsyncSession:
    """Dependency to get database session."""
    async with get_session_maker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Initialize database tables."""
    # Ensure all models are imported so Base.metadata has table definitions
    from app.models import (  # noqa: F401
        User, Conversation, Message, Deliverable, TaskPlan, SubTask, Project,
        KnowledgeItem, SATask, MCPServerConfig,
    )
    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Fix: SQLAlchemy create_all may have created ENUM with uppercase names.
        # Alter column to VARCHAR, normalize to lowercase, then restore ENUM.
        try:
            await conn.execute(text(
                "ALTER TABLE conversations MODIFY COLUMN status VARCHAR(20) DEFAULT 'active'"
            ))
            await conn.execute(text(
                "UPDATE conversations SET status = LOWER(status)"
            ))
            await conn.execute(text(
                "ALTER TABLE conversations MODIFY COLUMN status ENUM('active','completed','error') DEFAULT 'active'"
            ))
            await conn.execute(text(
                "ALTER TABLE conversations MODIFY COLUMN task_status VARCHAR(20) NULL"
            ))
            await conn.execute(text(
                "UPDATE conversations SET task_status = LOWER(task_status) WHERE task_status IS NOT NULL"
            ))
            await conn.execute(text(
                "ALTER TABLE conversations MODIFY COLUMN task_status ENUM('running','stopped','completed','error') NULL"
            ))
        except Exception:
            pass  # Already fixed or different schema


async def close_db():
    """Close database connections."""
    pass  # NullPool doesn't need explicit close
