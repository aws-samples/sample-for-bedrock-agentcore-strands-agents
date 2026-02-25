"""
Property-Based Tests for TaskService.

P11: Task sorting property
P12: Task completion state property
P13: Weekly summary completeness property
"""

import asyncio
from datetime import datetime, timedelta

import pytest
from hypothesis import given, strategies as st, settings, assume
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.sa_task import SATask, SATaskStatus
from app.models.user import User
from app.services.task_service import TaskService


TEST_USER_ID = "test-task-user"


def _make_engine_and_session():
    """Helper to create fresh engine + session for each PBT example."""
    async def _setup():
        engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        session = maker()
        session.add(User(id=TEST_USER_ID, email="task@test.com", name="Task Tester", picture=""))
        await session.commit()
        return engine, session

    return _setup


# Strategies
def due_date_strategy():
    """Generate due dates within a reasonable range around now."""
    now = datetime.utcnow()
    return st.integers(min_value=-7, max_value=14).map(
        lambda days: now + timedelta(days=days, hours=3)
    )


def priority_strategy():
    return st.sampled_from(["low", "medium", "high", "urgent"])


def client_strategy():
    return st.sampled_from(["ClientA", "ClientB", "ClientC", "Unassigned"])


class TestP11TaskSorting:
    """
    P11: Tasks returned by list_tasks are sorted by due_date ascending,
    with overdue tasks correctly annotated.

    **Validates: Requirements 6.2**
    """

    @given(
        due_offsets=st.lists(
            st.integers(min_value=-5, max_value=10),
            min_size=2, max_size=6,
        )
    )
    @settings(max_examples=15)
    def test_tasks_sorted_by_due_date(self, due_offsets):
        """Listed tasks are sorted by due date ascending."""
        async def _run():
            setup = _make_engine_and_session()
            engine, session = await setup()
            try:
                svc = TaskService(session)
                now = datetime.utcnow()

                for offset in due_offsets:
                    due = now + timedelta(days=offset)
                    await svc.create(
                        user_id=TEST_USER_ID,
                        description=f"Task due in {offset} days",
                        due_date=due,
                    )
                await session.commit()

                items = await svc.list_tasks(user_id=TEST_USER_ID)

                # Extract due dates (only tasks with due dates)
                dated = [i for i in items if i["task"].due_date is not None]
                dates = [i["task"].due_date for i in dated]

                for i in range(len(dates) - 1):
                    assert dates[i] <= dates[i + 1], (
                        f"Tasks not sorted: {dates[i]} > {dates[i+1]}"
                    )

                # Verify overdue annotation
                for item in items:
                    t = item["task"]
                    if t.due_date and t.due_date < now and t.status not in (SATaskStatus.COMPLETED, SATaskStatus.CANCELLED):
                        assert item["is_overdue"] is True, f"Task due {t.due_date} should be overdue"
            finally:
                await session.close()
                await engine.dispose()

        asyncio.run(_run())


class TestP12TaskCompletionState:
    """
    P12: Completing a task sets status=completed and completed_at >= created_at.

    **Validates: Requirements 6.3**
    """

    @given(
        description=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N", "Zs")),
            min_size=3, max_size=50,
        ).filter(lambda t: t.strip()),
        priority=priority_strategy(),
    )
    @settings(max_examples=15)
    def test_complete_sets_status_and_timestamp(self, description, priority):
        """Completing a task sets correct status and timestamp."""
        async def _run():
            setup = _make_engine_and_session()
            engine, session = await setup()
            try:
                svc = TaskService(session)

                result = await svc.create(
                    user_id=TEST_USER_ID,
                    description=description,
                    priority=priority,
                )
                await session.commit()

                task = result["task"]
                created_at = task.created_at

                completed = await svc.complete(task.id, TEST_USER_ID)
                await session.commit()

                assert completed is not None
                assert completed.status == SATaskStatus.COMPLETED
                assert completed.completed_at is not None
                assert completed.completed_at >= created_at, (
                    f"completed_at {completed.completed_at} < created_at {created_at}"
                )
            finally:
                await session.close()
                await engine.dispose()

        asyncio.run(_run())


class TestP13WeeklySummaryCompleteness:
    """
    P13: Weekly summary groups all tasks by client and counts are correct.

    **Validates: Requirements 6.4**
    """

    @given(
        tasks_data=st.lists(
            st.tuples(client_strategy(), priority_strategy()),
            min_size=2, max_size=8,
        )
    )
    @settings(max_examples=10)
    def test_weekly_summary_groups_correctly(self, tasks_data):
        """Weekly summary groups tasks by client with correct counts."""
        async def _run():
            setup = _make_engine_and_session()
            engine, session = await setup()
            try:
                svc = TaskService(session)

                created_ids = []
                for client, priority in tasks_data:
                    result = await svc.create(
                        user_id=TEST_USER_ID,
                        description=f"Task for {client}",
                        client=client if client != "Unassigned" else None,
                        priority=priority,
                    )
                    created_ids.append(result["task"].id)
                await session.commit()

                # Complete some tasks
                completed_count = 0
                for i, task_id in enumerate(created_ids):
                    if i % 3 == 0:
                        await svc.complete(task_id, TEST_USER_ID)
                        completed_count += 1
                await session.commit()

                summary = await svc.get_weekly_summary(TEST_USER_ID, week_offset=0)

                # Total tasks in summary should match created
                total_in_summary = sum(len(tasks) for tasks in summary["by_client"].values())
                assert total_in_summary == len(tasks_data), (
                    f"Summary has {total_in_summary} tasks, expected {len(tasks_data)}"
                )

                assert summary["total_completed"] == completed_count
                assert summary["total_pending"] == len(tasks_data) - completed_count
                assert summary["total_completed"] + summary["total_pending"] == len(tasks_data)
            finally:
                await session.close()
                await engine.dispose()

        asyncio.run(_run())
