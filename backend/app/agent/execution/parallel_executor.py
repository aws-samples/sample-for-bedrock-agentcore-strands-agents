"""
Parallel Executor - Optimized concurrent task execution with rate limiting.

Provides advanced parallel execution with per-tool rate limiting,
semaphore-based concurrency control, and resource pooling.
"""

import logging
import asyncio
from typing import Dict, List, Any, Callable, Optional
from datetime import datetime, timedelta
from collections import defaultdict

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Token bucket rate limiter for tool execution.

    Prevents API rate limit errors by enforcing per-tool request limits.
    """

    def __init__(self, calls: int, period: int):
        """
        Initialize rate limiter.

        Args:
            calls: Number of calls allowed
            period: Time period in seconds
        """
        self.calls = calls
        self.period = period
        self.tokens = calls
        self.last_refill = datetime.now()
        self.lock = asyncio.Lock()

    async def acquire(self) -> bool:
        """
        Acquire a token for execution.

        Returns:
            True if token acquired, False if rate limited
        """
        async with self.lock:
            await self._refill_tokens()

            if self.tokens > 0:
                self.tokens -= 1
                return True
            return False

    async def _refill_tokens(self):
        """Refill tokens based on elapsed time."""
        now = datetime.now()
        elapsed = (now - self.last_refill).total_seconds()

        if elapsed >= self.period:
            # Full refill
            self.tokens = self.calls
            self.last_refill = now
        else:
            # Partial refill
            tokens_to_add = int((elapsed / self.period) * self.calls)
            self.tokens = min(self.calls, self.tokens + tokens_to_add)
            if tokens_to_add > 0:
                self.last_refill = now

    async def wait_for_token(self, timeout: float = 60.0) -> bool:
        """
        Wait for a token to become available.

        Args:
            timeout: Maximum wait time in seconds

        Returns:
            True if token acquired, False if timeout
        """
        start_time = datetime.now()

        while (datetime.now() - start_time).total_seconds() < timeout:
            if await self.acquire():
                return True
            # Wait for a fraction of the period
            await asyncio.sleep(self.period / self.calls / 2)

        return False


class ParallelExecutor:
    """
    Advanced parallel executor with rate limiting and resource management.

    Manages concurrent task execution with per-tool rate limits,
    semaphore-based concurrency control, and failure isolation.
    """

    # Default rate limits (calls per minute)
    DEFAULT_RATE_LIMITS = {
        "web_search": {"calls": 10, "period": 60},
        "browser": {"calls": 5, "period": 60},
        "code_interpreter": {"calls": 20, "period": 60},
        "image_generation": {"calls": 3, "period": 60},
        "video_generation": {"calls": 2, "period": 60},
        "web_deployment": {"calls": 5, "period": 60},
    }

    def __init__(
        self,
        max_concurrent: int = 3,
        rate_limits: Optional[Dict[str, Dict[str, int]]] = None,
    ):
        """
        Initialize parallel executor.

        Args:
            max_concurrent: Maximum number of concurrent tasks
            rate_limits: Custom rate limits per tool
        """
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)

        # Initialize rate limiters
        limits = rate_limits or self.DEFAULT_RATE_LIMITS
        self.rate_limiters: Dict[str, RateLimiter] = {}

        for tool_name, config in limits.items():
            self.rate_limiters[tool_name] = RateLimiter(
                calls=config["calls"],
                period=config["period"],
            )

        logger.info(
            f"ParallelExecutor initialized: max_concurrent={max_concurrent}, "
            f"rate_limiters={len(self.rate_limiters)}"
        )

    async def execute_batch(
        self,
        tasks: List[Dict[str, Any]],
        executor_func: Callable,
    ) -> List[Dict[str, Any]]:
        """
        Execute a batch of tasks in parallel with rate limiting.

        Args:
            tasks: List of task dicts with 'id', 'tool_name', 'inputs'
            executor_func: Async function to execute each task

        Returns:
            List of result dicts with 'id', 'success', 'result', 'error'
        """
        if not tasks:
            return []

        logger.info(f"Executing batch of {len(tasks)} tasks")

        # Execute all tasks concurrently
        results = await asyncio.gather(
            *[self._execute_with_limits(task, executor_func) for task in tasks],
            return_exceptions=True
        )

        # Process results
        processed_results = []
        for task, result in zip(tasks, results):
            if isinstance(result, Exception):
                logger.error(f"Task {task['id']} raised exception: {result}")
                processed_results.append({
                    "id": task["id"],
                    "success": False,
                    "result": None,
                    "error": str(result),
                })
            else:
                processed_results.append(result)

        success_count = sum(1 for r in processed_results if r["success"])
        logger.info(
            f"Batch execution complete: {success_count}/{len(tasks)} succeeded"
        )

        return processed_results

    async def _execute_with_limits(
        self,
        task: Dict[str, Any],
        executor_func: Callable,
    ) -> Dict[str, Any]:
        """
        Execute a single task with concurrency and rate limiting.

        Args:
            task: Task dict with 'id', 'tool_name', 'inputs'
            executor_func: Async function to execute the task

        Returns:
            Result dict
        """
        task_id = task["id"]
        tool_name = task["tool_name"]

        try:
            # Acquire semaphore for concurrency control
            async with self.semaphore:
                # Apply rate limiting
                await self._apply_rate_limit(tool_name)

                # Execute the task
                start_time = datetime.now()
                result = await executor_func(
                    tool_name=tool_name,
                    inputs=task.get("inputs", {}),
                )
                duration = (datetime.now() - start_time).total_seconds()

                logger.debug(
                    f"Task {task_id} ({tool_name}) completed in {duration:.2f}s"
                )

                return {
                    "id": task_id,
                    "success": True,
                    "result": result,
                    "error": None,
                    "duration": duration,
                }

        except Exception as e:
            logger.error(f"Task {task_id} ({tool_name}) failed: {e}", exc_info=True)
            return {
                "id": task_id,
                "success": False,
                "result": None,
                "error": str(e),
            }

    async def _apply_rate_limit(self, tool_name: str, timeout: float = 60.0):
        """
        Apply rate limiting for a tool.

        Args:
            tool_name: Name of the tool
            timeout: Maximum wait time for rate limit

        Raises:
            TimeoutError: If rate limit wait times out
        """
        rate_limiter = self.rate_limiters.get(tool_name)

        if rate_limiter:
            success = await rate_limiter.wait_for_token(timeout=timeout)
            if not success:
                raise TimeoutError(
                    f"Rate limit timeout for tool '{tool_name}' after {timeout}s"
                )
        # No rate limiter = no limit

    def get_rate_limit_status(self) -> Dict[str, Dict[str, Any]]:
        """
        Get current rate limit status for all tools.

        Returns:
            Dict mapping tool names to status
        """
        status = {}

        for tool_name, limiter in self.rate_limiters.items():
            status[tool_name] = {
                "tokens_available": limiter.tokens,
                "max_tokens": limiter.calls,
                "period_seconds": limiter.period,
            }

        return status


class BrowserSessionPool:
    """
    Pool of reusable browser sessions to reduce initialization overhead.

    Maintains a pool of browser instances that can be reused across
    multiple operations, reducing cold start time.
    """

    def __init__(self, pool_size: int = 3):
        """
        Initialize browser session pool.

        Args:
            pool_size: Maximum number of pooled sessions
        """
        self.pool_size = pool_size
        self.pool: asyncio.Queue = asyncio.Queue(maxsize=pool_size)
        self.active_sessions: Dict[str, Any] = {}
        self.lock = asyncio.Lock()

        logger.info(f"BrowserSessionPool initialized with size {pool_size}")

    async def acquire(self, session_id: str) -> Optional[Any]:
        """
        Acquire a browser session from the pool.

        Args:
            session_id: Session identifier

        Returns:
            Browser session object or None
        """
        try:
            # Try to get from pool (non-blocking)
            session = self.pool.get_nowait()
            self.active_sessions[session_id] = session
            logger.debug(f"Acquired pooled browser session for {session_id}")
            return session
        except asyncio.QueueEmpty:
            # Pool is empty, caller should create new session
            logger.debug(f"Browser pool empty, creating new session for {session_id}")
            return None

    async def release(self, session_id: str, session: Any):
        """
        Release a browser session back to the pool.

        Args:
            session_id: Session identifier
            session: Browser session object
        """
        async with self.lock:
            if session_id in self.active_sessions:
                del self.active_sessions[session_id]

            try:
                # Try to return to pool (non-blocking)
                self.pool.put_nowait(session)
                logger.debug(f"Released browser session {session_id} to pool")
            except asyncio.QueueFull:
                # Pool is full, close the session
                logger.debug(f"Browser pool full, closing session {session_id}")
                await self._close_session(session)

    async def _close_session(self, session: Any):
        """Close a browser session."""
        try:
            if hasattr(session, 'close'):
                await session.close()
        except Exception as e:
            logger.error(f"Failed to close browser session: {e}")

    async def close_all(self):
        """Close all pooled sessions."""
        async with self.lock:
            # Close active sessions
            for session in self.active_sessions.values():
                await self._close_session(session)
            self.active_sessions.clear()

            # Close pooled sessions
            while not self.pool.empty():
                try:
                    session = self.pool.get_nowait()
                    await self._close_session(session)
                except asyncio.QueueEmpty:
                    break

            logger.info("All browser sessions closed")

    def get_pool_status(self) -> Dict[str, Any]:
        """Get current pool status."""
        return {
            "pool_size": self.pool_size,
            "available": self.pool.qsize(),
            "active": len(self.active_sessions),
        }
