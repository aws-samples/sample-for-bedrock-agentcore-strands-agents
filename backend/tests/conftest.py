"""Test configuration and fixtures for integration tests."""

import pytest
import asyncio
from typing import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.core.redis import get_redis, get_session_storage, SessionStorage
from app.core.s3 import get_s3_storage, S3Storage
from app.core.auth import get_current_user, AuthenticatedUser
from app.models.user import User
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.deliverable import Deliverable


# Use SQLite for testing
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest.fixture
async def test_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    
    async with async_session() as session:
        # Create test user
        test_user = User(
            id="test-user-123",
            email="test@example.com",
            name="Test User",
            picture="https://example.com/picture.jpg",
        )
        session.add(test_user)
        await session.commit()
        
        yield session


@pytest.fixture
def mock_redis():
    """Create mock Redis client."""
    mock = MagicMock()
    mock.get = AsyncMock(return_value=None)
    mock.set = AsyncMock(return_value=True)
    mock.delete = AsyncMock(return_value=True)
    mock.setex = AsyncMock(return_value=True)
    mock.exists = AsyncMock(return_value=0)
    return mock


@pytest.fixture
def mock_session_storage(mock_redis):
    """Create mock session storage."""
    storage = SessionStorage(mock_redis)
    return storage


@pytest.fixture
def mock_s3_storage():
    """Create mock S3 storage."""
    mock = MagicMock(spec=S3Storage)
    mock.upload_file = AsyncMock(return_value="test-key")
    mock.download_file = AsyncMock(return_value=b"test content")
    mock.delete_file = AsyncMock(return_value=True)
    mock.delete_directory = AsyncMock(return_value=True)
    mock.generate_presigned_url = MagicMock(return_value="https://test-url.com")
    mock.file_exists = AsyncMock(return_value=True)
    return mock


@pytest.fixture
def test_user() -> AuthenticatedUser:
    """Create test authenticated user."""
    # Create a mock User object
    mock_user = MagicMock()
    mock_user.id = "test-user-123"
    mock_user.email = "test@example.com"
    mock_user.name = "Test User"
    mock_user.picture = "https://example.com/picture.jpg"
    
    return AuthenticatedUser(
        user=mock_user,
        session_id="test-session-123",
        session_data={"user_id": "test-user-123", "email": "test@example.com"},
    )


@pytest.fixture
async def client(
    test_session: AsyncSession,
    mock_redis,
    mock_session_storage,
    mock_s3_storage,
    test_user: AuthenticatedUser,
) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client with mocked dependencies."""
    
    async def override_get_db():
        yield test_session
    
    async def override_get_redis():
        return mock_redis
    
    async def override_get_session_storage():
        return mock_session_storage
    
    async def override_get_s3_storage():
        return mock_s3_storage
    
    async def override_get_current_user():
        return test_user
    
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    app.dependency_overrides[get_session_storage] = override_get_session_storage
    app.dependency_overrides[get_s3_storage] = override_get_s3_storage
    app.dependency_overrides[get_current_user] = override_get_current_user
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    
    app.dependency_overrides.clear()


@pytest.fixture
async def unauthenticated_client(
    test_session: AsyncSession,
    mock_redis,
    mock_session_storage,
    mock_s3_storage,
) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client without authentication."""
    
    async def override_get_db():
        yield test_session
    
    async def override_get_redis():
        return mock_redis
    
    async def override_get_session_storage():
        return mock_session_storage
    
    async def override_get_s3_storage():
        return mock_s3_storage
    
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    app.dependency_overrides[get_session_storage] = override_get_session_storage
    app.dependency_overrides[get_s3_storage] = override_get_s3_storage
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    
    app.dependency_overrides.clear()
