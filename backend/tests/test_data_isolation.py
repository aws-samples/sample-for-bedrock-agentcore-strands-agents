"""
Property-Based Test for user data isolation.

P16: User A's knowledge base search must not return User B's personal data.

**Validates: Requirements 13.4**
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from hypothesis import given, strategies as st, settings, HealthCheck
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.knowledge_item import KnowledgeItem
from app.models.user import User
from app.services.knowledge_base import KnowledgeBaseService


USER_A_ID = "isolation-user-a"
USER_B_ID = "isolation-user-b"


@pytest.fixture
async def iso_engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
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
async def iso_session(iso_engine) -> AsyncSession:
    maker = async_sessionmaker(iso_engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as session:
        session.add(User(id=USER_A_ID, email="a@test.com", name="User A", picture=""))
        session.add(User(id=USER_B_ID, email="b@test.com", name="User B", picture=""))
        await session.commit()
        yield session


def _mock_s3():
    mock = MagicMock()
    mock.upload_bytes = AsyncMock(return_value={
        "id": "mock-id", "key": "mock-key", "url": "https://mock",
        "size": 10, "content_type": "text/markdown",
    })
    mock.download_file = AsyncMock(return_value=b"mock content")
    mock.delete_file = AsyncMock(return_value=True)
    return mock


class TestP16UserDataIsolation:
    """P16: User A's search results must not contain User B's personal data.

    **Validates: Requirements 13.4**
    """

    @given(
        title_a=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N")),
            min_size=3, max_size=30,
        ),
        title_b=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N")),
            min_size=3, max_size=30,
        ),
    )
    @settings(max_examples=15, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @pytest.mark.asyncio
    async def test_cross_user_search_isolation(
        self, iso_session, title_a: str, title_b: str,
    ):
        """Items saved by User A must not appear in User B's search results."""
        from hypothesis import assume
        assume(title_a.strip() and title_b.strip())
        assume(title_a != title_b)

        svc = KnowledgeBaseService(iso_session)

        with patch.object(svc, "s3", _mock_s3()):
            # User A saves an item
            item_a = await svc.save_item(
                user_id=USER_A_ID,
                title=title_a,
                content=f"Content by User A: {title_a}",
                tags=["private-a"],
            )

            # User B saves an item
            item_b = await svc.save_item(
                user_id=USER_B_ID,
                title=title_b,
                content=f"Content by User B: {title_b}",
                tags=["private-b"],
            )

            # User A searches — should only find their own items
            results_a = await svc.search(user_id=USER_A_ID, query=title_a)
            result_ids_a = {r.id for r in results_a}
            assert item_a.id in result_ids_a, "User A should find their own item"
            assert item_b.id not in result_ids_a, "User A must NOT see User B's item"

            # User B searches — should only find their own items
            results_b = await svc.search(user_id=USER_B_ID, query=title_b)
            result_ids_b = {r.id for r in results_b}
            assert item_b.id in result_ids_b, "User B should find their own item"
            assert item_a.id not in result_ids_b, "User B must NOT see User A's item"

            # Cleanup
            await svc.delete_item(item_a.id, USER_A_ID)
            await svc.delete_item(item_b.id, USER_B_ID)
