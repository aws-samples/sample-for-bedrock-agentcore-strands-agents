"""
Property-Based Tests for KnowledgeBaseService.

P7: Store-retrieve consistency
P8: Delete completeness
P9: Tag filtering correctness
P10: Publish triggers review (structural test)
"""

import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from hypothesis import given, strategies as st, settings
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.knowledge_item import KnowledgeItem
from app.models.user import User
from app.services.knowledge_base import KnowledgeBaseService


TEST_USER_ID = "test-kb-user"


@pytest.fixture
async def kb_engine():
    """Create a fresh in-memory SQLite engine for each test."""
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
async def kb_session(kb_engine) -> AsyncSession:
    """Create a session and seed a test user."""
    maker = async_sessionmaker(kb_engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as session:
        user = User(id=TEST_USER_ID, email="kb@test.com", name="KB Tester", picture="")
        session.add(user)
        await session.commit()
        yield session


def _mock_s3():
    """Return a mock S3Storage that records calls."""
    mock = MagicMock()
    mock.upload_bytes = AsyncMock(return_value={
        "id": "mock-id", "key": "mock-key", "url": "https://mock", "size": 10, "content_type": "text/markdown",
    })
    mock.upload_bytes_to_key = AsyncMock(return_value="mock-public-key")
    mock.download_file = AsyncMock(return_value=b"mock content")
    mock.delete_file = AsyncMock(return_value=True)
    mock.delete_directory = AsyncMock(return_value=True)
    return mock


# --- Strategies ---

def title_strategy():
    return st.text(
        alphabet=st.characters(whitelist_categories=("L", "N", "Zs")),
        min_size=1, max_size=100,
    ).filter(lambda t: t.strip())


def content_strategy():
    return st.text(min_size=1, max_size=500).filter(lambda t: t.strip())


def tag_strategy():
    return st.lists(
        st.from_regex(r"[a-zA-Z0-9]{2,10}", fullmatch=True),
        min_size=0, max_size=5,
    )


class TestP7StoreRetrieveConsistency:
    """
    P7: Saving a knowledge item and then searching for it must return
    the item with matching title and tags.

    **Validates: Requirements 5.1, 5.2**
    """

    @given(title=title_strategy(), content=content_strategy(), tags=tag_strategy())
    @settings(max_examples=15)
    def test_save_then_search_finds_item(self, title, content, tags):
        """Saved items are retrievable by title search."""

        async def _run():
            engine = create_async_engine(
                "sqlite+aiosqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with maker() as session:
                session.add(User(id=TEST_USER_ID, email="t@t.com", name="T", picture=""))
                await session.commit()

                with patch("app.services.knowledge_base.S3Storage", return_value=_mock_s3()):
                    svc = KnowledgeBaseService(session)
                    svc.s3 = _mock_s3()

                    item = await svc.save_item(
                        user_id=TEST_USER_ID, title=title, content=content, tags=tags or None,
                    )
                    await session.commit()

                    # Search by first word of title
                    search_term = title.split()[0] if title.split() else title
                    results = await svc.search(user_id=TEST_USER_ID, query=search_term)

                    ids = [r.id for r in results]
                    assert item.id in ids, f"Saved item '{title}' not found when searching '{search_term}'"

            await engine.dispose()

        asyncio.run(_run())


class TestP8DeleteCompleteness:
    """
    P8: After deleting a knowledge item, searching must not return it.

    **Validates: Requirements 5.5**
    """

    @given(title=title_strategy(), content=content_strategy())
    @settings(max_examples=15)
    def test_delete_then_search_empty(self, title, content):
        """Deleted items are not returned by search."""

        async def _run():
            engine = create_async_engine(
                "sqlite+aiosqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with maker() as session:
                session.add(User(id=TEST_USER_ID, email="t@t.com", name="T", picture=""))
                await session.commit()

                mock_s3 = _mock_s3()
                svc = KnowledgeBaseService(session)
                svc.s3 = mock_s3

                item = await svc.save_item(
                    user_id=TEST_USER_ID, title=title, content=content,
                )
                await session.commit()

                deleted = await svc.delete_item(item.id, TEST_USER_ID)
                await session.commit()
                assert deleted is True

                results = await svc.search(user_id=TEST_USER_ID, query=title)
                ids = [r.id for r in results]
                assert item.id not in ids, f"Deleted item '{title}' still found in search"

            await engine.dispose()

        asyncio.run(_run())


class TestP9TagFilterCorrectness:
    """
    P9: Items with specific tags are returned when filtering by those tags,
    and items without those tags are excluded.

    **Validates: Requirements 5.3**
    """

    @given(
        tag=st.from_regex(r"[a-zA-Z]{3,8}", fullmatch=True),
        other_tag=st.from_regex(r"[a-zA-Z]{3,8}", fullmatch=True),
    )
    @settings(max_examples=10)
    def test_tag_filter_returns_matching_items(self, tag, other_tag):
        """Tag filtering returns only items with the specified tag."""
        from hypothesis import assume
        assume(tag.lower() != other_tag.lower())

        async def _run():
            engine = create_async_engine(
                "sqlite+aiosqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with maker() as session:
                session.add(User(id=TEST_USER_ID, email="t@t.com", name="T", picture=""))
                await session.commit()

                svc = KnowledgeBaseService(session)
                svc.s3 = _mock_s3()

                # Save item with target tag
                item_with = await svc.save_item(
                    user_id=TEST_USER_ID, title="Tagged item", content="content", tags=[tag],
                )
                # Save item with different tag
                item_without = await svc.save_item(
                    user_id=TEST_USER_ID, title="Other item", content="content", tags=[other_tag],
                )
                await session.commit()

                # Filter by target tag
                results = await svc.search(user_id=TEST_USER_ID, tags=[tag])
                ids = [r.id for r in results]

                assert item_with.id in ids, f"Item with tag '{tag}' not found"
                assert item_without.id not in ids, f"Item with tag '{other_tag}' should not match '{tag}'"

            await engine.dispose()

        asyncio.run(_run())


class TestP10PublishReviewProperty:
    """
    P10: Publishing a knowledge item updates its status to 'published'
    and sets a publish_url.

    **Validates: Requirements 5.11**
    """

    @given(title=title_strategy())
    @settings(max_examples=10)
    def test_publish_sets_status_and_url(self, title):
        """Publishing updates status to published and sets publish_url."""

        async def _run():
            engine = create_async_engine(
                "sqlite+aiosqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with maker() as session:
                session.add(User(id=TEST_USER_ID, email="t@t.com", name="T", picture=""))
                await session.commit()

                svc = KnowledgeBaseService(session)
                svc.s3 = _mock_s3()

                item = await svc.save_item(
                    user_id=TEST_USER_ID, title=title, content="publish test",
                )
                await session.commit()

                url = await svc.publish(item.id, TEST_USER_ID)
                await session.commit()

                assert url is not None, "Publish should return a URL"

                # Re-fetch to verify status
                refreshed = await svc.get_item(item.id, TEST_USER_ID)
                assert refreshed.publish_status.value == "published"
                assert refreshed.publish_url is not None
                assert refreshed.published_at is not None

            await engine.dispose()

        asyncio.run(_run())
