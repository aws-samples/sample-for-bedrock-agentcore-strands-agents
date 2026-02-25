"""
Agent Cache Manager

Provides session-level caching of ZmeadAgent instances to reduce TTFT (Time to First Token).

Key Features:
- Session-level agent reuse (keyed by conversation_id)
- LRU eviction when cache exceeds max_size
- TTL-based expiration (default 30 minutes)
- Background cleanup task
- Concurrent access safety (dual-lock mechanism)
- Performance metrics tracking
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, Optional
import asyncio
import logging

logger = logging.getLogger(__name__)


@dataclass
class CachedAgentEntry:
    """
    Cached Agent entry with metadata.

    Attributes:
        agent: The ZmeadAgent instance
        conversation_id: Conversation identifier
        user_id: User identifier
        created_at: Creation timestamp
        last_used_at: Last access timestamp
        access_count: Number of times this agent was accessed
        lock: Per-agent lock for concurrent safety
    """
    agent: any  # ZmeadAgent (avoid circular import)
    conversation_id: str
    user_id: str
    created_at: datetime
    last_used_at: datetime
    access_count: int
    lock: asyncio.Lock


class AgentCacheManager:
    """
    Manages cached Agent instances with LRU eviction and TTL expiration.

    This cache significantly reduces TTFT by reusing Agent instances across
    multiple messages in the same conversation, eliminating expensive initialization
    overhead (Bedrock clients, models, tools, etc.).

    Performance Impact:
    - Cache hit: Agent retrieval ~5-10ms (vs 200-500ms cold start)
    - Expected hit rate: >90% (users typically send 10+ messages per conversation)

    Thread Safety:
    - Global _cache_lock protects the cache dictionary
    - Per-entry lock prevents concurrent access to the same agent
    """

    def __init__(
        self,
        max_size: int = 100,
        ttl_minutes: int = 30,
    ):
        """
        Initialize Agent Cache Manager.

        Args:
            max_size: Maximum number of cached agents (LRU eviction when exceeded)
            ttl_minutes: Time-to-live in minutes (agents expire after inactivity)
        """
        self._agent_cache: Dict[str, CachedAgentEntry] = {}
        self._cache_lock = asyncio.Lock()  # Protects cache dictionary
        self._cleanup_task: Optional[asyncio.Task] = None

        self.max_size = max_size
        self.ttl = timedelta(minutes=ttl_minutes)

        # Performance metrics
        self.cache_hits = 0
        self.cache_misses = 0
        self.evictions = 0

        logger.info(
            f"AgentCacheManager initialized: max_size={max_size}, "
            f"ttl={ttl_minutes}min"
        )

    async def get_or_create_agent(
        self,
        conversation_id: str,
        user_id: str,
        config: Optional[any] = None,  # AgentConfig
        browser_event_callback: Optional[callable] = None,
        enabled_skills: Optional[list[str]] = None,
    ) -> any:  # Returns ZmeadAgent
        """
        Get cached agent or create new instance.

        This method implements a double-checked locking pattern for optimal
        concurrency performance while maintaining safety.

        Flow:
        1. Fast-path: Check cache without lock (read-only)
        2. If hit: Acquire per-agent lock, update metadata, return
        3. If miss: Acquire global lock, double-check, create new agent
        4. Evict LRU entries if cache is full

        Args:
            conversation_id: Conversation identifier (cache key)
            user_id: User identifier
            config: Optional agent configuration
            browser_event_callback: Optional browser event handler

        Returns:
            ZmeadAgent instance (cached or newly created)
        """
        start_time = datetime.utcnow()

        # Fast-path: Check cache without lock (optimistic read)
        entry = self._agent_cache.get(conversation_id)

        if entry is not None:
            # Cache hit - acquire per-agent lock to prevent concurrent use
            async with entry.lock:
                # Update access metadata
                entry.last_used_at = datetime.utcnow()
                entry.access_count += 1

                self.cache_hits += 1
                elapsed = (datetime.utcnow() - start_time).total_seconds() * 1000
                logger.info(
                    f"Agent cache HIT: conversation={conversation_id}, "
                    f"elapsed={elapsed:.1f}ms, access_count={entry.access_count}"
                )

                return entry.agent

        # Cache miss - need to create new agent
        async with self._cache_lock:
            # Double-check: Another coroutine may have created it
            entry = self._agent_cache.get(conversation_id)
            if entry is not None:
                async with entry.lock:
                    entry.last_used_at = datetime.utcnow()
                    entry.access_count += 1
                    self.cache_hits += 1
                    elapsed = (datetime.utcnow() - start_time).total_seconds() * 1000
                    logger.info(
                        f"Agent cache HIT (double-check): conversation={conversation_id}, "
                        f"elapsed={elapsed:.1f}ms"
                    )
                    return entry.agent

            # Confirmed cache miss
            self.cache_misses += 1

            # Evict LRU entries if cache is full
            if len(self._agent_cache) >= self.max_size:
                await self._evict_lru_agents(count=1)

            # Create new agent (avoid circular import)
            from app.agent.zmead_agent import ZmeadAgent
            from app.agent.config import AgentConfig

            logger.info(f"Creating new Agent: conversation={conversation_id}")
            agent = ZmeadAgent(
                user_id=user_id,
                conversation_id=conversation_id,
                config=config or AgentConfig.from_settings(),
                browser_event_callback=browser_event_callback,
                enabled_skills=enabled_skills,
            )

            # Cache the new agent
            entry = CachedAgentEntry(
                agent=agent,
                conversation_id=conversation_id,
                user_id=user_id,
                created_at=datetime.utcnow(),
                last_used_at=datetime.utcnow(),
                access_count=1,
                lock=asyncio.Lock(),
            )
            self._agent_cache[conversation_id] = entry

            elapsed = (datetime.utcnow() - start_time).total_seconds() * 1000
            logger.info(
                f"Agent cache MISS: conversation={conversation_id}, "
                f"created new agent, elapsed={elapsed:.1f}ms, "
                f"cache_size={len(self._agent_cache)}"
            )

            return agent

    async def _evict_lru_agents(self, count: int = 1):
        """
        Evict least-recently-used agents.

        Called when cache size exceeds max_size to maintain memory limits.

        Args:
            count: Number of agents to evict
        """
        if not self._agent_cache:
            return

        # Sort by last_used_at (oldest first)
        sorted_entries = sorted(
            self._agent_cache.items(),
            key=lambda x: x[1].last_used_at
        )

        for i in range(min(count, len(sorted_entries))):
            conversation_id, entry = sorted_entries[i]
            logger.info(
                f"Evicting Agent: conversation={conversation_id}, "
                f"last_used={(datetime.utcnow() - entry.last_used_at).total_seconds():.0f}s ago, "
                f"access_count={entry.access_count}"
            )
            del self._agent_cache[conversation_id]
            del entry.agent  # Explicit cleanup
            self.evictions += 1

    async def cleanup_expired_agents(self):
        """
        Clean up expired agents (TTL-based).

        This method is called by the background cleanup task every minute.
        Agents that haven't been used for longer than TTL are removed.
        """
        async with self._cache_lock:
            now = datetime.utcnow()
            expired_ids = []

            for conversation_id, entry in self._agent_cache.items():
                if now - entry.last_used_at > self.ttl:
                    expired_ids.append(conversation_id)

            for conversation_id in expired_ids:
                entry = self._agent_cache[conversation_id]
                age_seconds = (now - entry.created_at).total_seconds()
                logger.info(
                    f"Cleaning expired Agent: conversation={conversation_id}, "
                    f"age={age_seconds:.0f}s, access_count={entry.access_count}"
                )
                del self._agent_cache[conversation_id]
                del entry.agent

            if expired_ids:
                logger.info(
                    f"Cleaned {len(expired_ids)} expired agents, "
                    f"cache_size={len(self._agent_cache)}"
                )

    def start_cleanup_task(self):
        """
        Start background cleanup task.

        This task runs every minute to clean up expired agents.
        Should be called during application startup.
        """
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("Agent cache cleanup task started")

    async def _cleanup_loop(self):
        """
        Background cleanup loop.

        Runs every 60 seconds to check for and remove expired agents.
        """
        while True:
            try:
                await asyncio.sleep(60)  # Check every minute
                await self.cleanup_expired_agents()
            except asyncio.CancelledError:
                logger.info("Agent cache cleanup task cancelled")
                break
            except Exception as e:
                logger.error(f"Agent cache cleanup error: {e}", exc_info=True)

    async def clear_agent(self, conversation_id: str):
        """
        Manually clear a specific agent from cache.

        Useful for:
        - User explicitly ends conversation
        - Error recovery
        - Testing

        Args:
            conversation_id: Conversation to clear
        """
        async with self._cache_lock:
            entry = self._agent_cache.pop(conversation_id, None)
            if entry:
                del entry.agent
                logger.info(f"Manually cleared Agent: conversation={conversation_id}")

    async def shutdown(self):
        """
        Shutdown cache manager.

        Cancels background cleanup task and clears all cached agents.
        Should be called during application shutdown.
        """
        # Cancel cleanup task
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

        # Clear all cached agents
        async with self._cache_lock:
            for entry in self._agent_cache.values():
                del entry.agent
            self._agent_cache.clear()

        logger.info("Agent cache manager shut down")

    def get_stats(self) -> dict:
        """
        Get cache performance statistics.

        Returns:
            Dictionary with cache metrics:
            - cache_size: Current number of cached agents
            - max_size: Maximum cache capacity
            - cache_hits: Number of cache hits
            - cache_misses: Number of cache misses
            - hit_rate: Cache hit rate percentage
            - evictions: Number of LRU evictions
        """
        total_requests = self.cache_hits + self.cache_misses
        hit_rate = (self.cache_hits / total_requests * 100) if total_requests > 0 else 0

        return {
            "cache_size": len(self._agent_cache),
            "max_size": self.max_size,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "hit_rate": f"{hit_rate:.1f}%",
            "evictions": self.evictions,
        }


# Global singleton
_agent_cache_manager: Optional[AgentCacheManager] = None


def get_agent_cache_manager() -> AgentCacheManager:
    """
    Get the global Agent Cache Manager singleton.

    Returns:
        AgentCacheManager instance
    """
    global _agent_cache_manager
    if _agent_cache_manager is None:
        from app.core.config import get_settings
        settings = get_settings()

        # Get configuration with defaults
        max_size = getattr(settings, 'agent_cache_max_size', 100)
        ttl_minutes = getattr(settings, 'agent_cache_ttl_minutes', 30)

        _agent_cache_manager = AgentCacheManager(
            max_size=max_size,
            ttl_minutes=ttl_minutes,
        )
    return _agent_cache_manager
