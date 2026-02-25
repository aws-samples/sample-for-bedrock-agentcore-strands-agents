"""
Intelligent Cache Manager - Multi-layer Redis-based caching system.

Provides three cache layers:
1. Tool Results Cache - 1 hour TTL
2. LLM Response Cache - 24 hour TTL
3. User Preferences Cache - 1 week TTL
"""

import logging
import hashlib
import json
import pickle
from typing import Any, Optional, Callable, Dict
from datetime import timedelta
from functools import wraps

from redis.asyncio import Redis

logger = logging.getLogger(__name__)


class CacheManager:
    """
    Multi-layer cache manager using Redis.

    Supports different cache strategies with configurable TTLs,
    cache key generation, and cache penetration protection.
    """

    # Cache prefixes
    PREFIX_TOOL = "cache:tool"
    PREFIX_LLM = "cache:llm"
    PREFIX_USER = "cache:user"
    PREFIX_NULL = "cache:null"  # For null value protection

    # Default TTLs (seconds)
    TTL_TOOL = 3600  # 1 hour
    TTL_LLM = 86400  # 24 hours
    TTL_USER = 604800  # 1 week
    TTL_NULL = 300  # 5 minutes for null values

    def __init__(self, redis: Redis):
        """
        Initialize cache manager.

        Args:
            redis: Redis client instance
        """
        self.redis = redis
        logger.info("CacheManager initialized")

    @staticmethod
    def generate_cache_key(prefix: str, *args, **kwargs) -> str:
        """
        Generate a stable cache key from arguments.

        Uses SHA256 hash of sorted JSON representation for stability.

        Args:
            prefix: Cache key prefix
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Cache key string
        """
        try:
            # Create a stable representation
            cache_data = {
                "args": args,
                "kwargs": {k: v for k, v in sorted(kwargs.items())},
            }

            # Convert to JSON and hash
            json_str = json.dumps(cache_data, sort_keys=True, default=str)
            hash_value = hashlib.sha256(json_str.encode()).hexdigest()[:16]

            return f"{prefix}:{hash_value}"

        except Exception as e:
            logger.error(f"Failed to generate cache key: {e}")
            # Fallback to simple string concatenation
            return f"{prefix}:{hash(str(args) + str(kwargs))}"

    async def get(self, key: str, deserialize: bool = True) -> Optional[Any]:
        """
        Get value from cache.

        Args:
            key: Cache key
            deserialize: Whether to deserialize the value

        Returns:
            Cached value or None
        """
        try:
            value = await self.redis.get(key)

            if value is None:
                return None

            if deserialize:
                try:
                    # Try pickle first (for complex objects)
                    return json.loads(value)
                except:
                    # Fallback to JSON
                    try:
                        return json.loads(value)
                    except:
                        return value.decode('utf-8')

            return value

        except Exception as e:
            logger.error(f"Cache get failed for key {key}: {e}")
            return None

    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        serialize: bool = True,
    ) -> bool:
        """
        Set value in cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time to live in seconds
            serialize: Whether to serialize the value

        Returns:
            True if successful
        """
        try:
            if serialize:
                try:
                    # Try pickle for complex objects
                    serialized = json.dumps(value, default=str).encode("utf-8")
                except:
                    # Fallback to JSON
                    serialized = json.dumps(value, default=str).encode('utf-8')
            else:
                serialized = value

            if ttl:
                await self.redis.setex(key, ttl, serialized)
            else:
                await self.redis.set(key, serialized)

            return True

        except Exception as e:
            logger.error(f"Cache set failed for key {key}: {e}")
            return False

    async def delete(self, key: str) -> bool:
        """
        Delete value from cache.

        Args:
            key: Cache key

        Returns:
            True if successful
        """
        try:
            await self.redis.delete(key)
            return True
        except Exception as e:
            logger.error(f"Cache delete failed for key {key}: {e}")
            return False

    async def clear_pattern(self, pattern: str) -> int:
        """
        Clear all keys matching a pattern.

        Args:
            pattern: Key pattern (e.g., "cache:tool:*")

        Returns:
            Number of keys deleted
        """
        try:
            cursor = 0
            deleted = 0

            while True:
                cursor, keys = await self.redis.scan(
                    cursor=cursor,
                    match=pattern,
                    count=100
                )

                if keys:
                    await self.redis.delete(*keys)
                    deleted += len(keys)

                if cursor == 0:
                    break

            logger.info(f"Cleared {deleted} keys matching pattern: {pattern}")
            return deleted

        except Exception as e:
            logger.error(f"Cache clear pattern failed: {e}")
            return 0

    async def cache_tool_result(
        self,
        tool_name: str,
        inputs: Dict[str, Any],
        result: Any,
    ) -> bool:
        """
        Cache tool execution result.

        Args:
            tool_name: Name of the tool
            inputs: Tool input parameters
            result: Tool execution result

        Returns:
            True if cached successfully
        """
        key = self.generate_cache_key(self.PREFIX_TOOL, tool_name, **inputs)
        return await self.set(key, result, ttl=self.TTL_TOOL)

    async def get_cached_tool_result(
        self,
        tool_name: str,
        inputs: Dict[str, Any],
    ) -> Optional[Any]:
        """
        Get cached tool result.

        Args:
            tool_name: Name of the tool
            inputs: Tool input parameters

        Returns:
            Cached result or None
        """
        key = self.generate_cache_key(self.PREFIX_TOOL, tool_name, **inputs)
        return await self.get(key)

    async def cache_llm_response(
        self,
        model: str,
        prompt: str,
        params: Dict[str, Any],
        response: str,
    ) -> bool:
        """
        Cache LLM response.

        Args:
            model: Model identifier
            prompt: Input prompt
            params: Model parameters
            response: LLM response

        Returns:
            True if cached successfully
        """
        key = self.generate_cache_key(
            self.PREFIX_LLM,
            model=model,
            prompt=prompt,
            **params
        )
        return await self.set(key, response, ttl=self.TTL_LLM)

    async def get_cached_llm_response(
        self,
        model: str,
        prompt: str,
        params: Dict[str, Any],
    ) -> Optional[str]:
        """
        Get cached LLM response.

        Args:
            model: Model identifier
            prompt: Input prompt
            params: Model parameters

        Returns:
            Cached response or None
        """
        key = self.generate_cache_key(
            self.PREFIX_LLM,
            model=model,
            prompt=prompt,
            **params
        )
        return await self.get(key)

    async def cache_user_preferences(
        self,
        user_id: str,
        preferences: Dict[str, Any],
    ) -> bool:
        """
        Cache user preferences.

        Args:
            user_id: User identifier
            preferences: User preferences dict

        Returns:
            True if cached successfully
        """
        key = f"{self.PREFIX_USER}:{user_id}:preferences"
        return await self.set(key, preferences, ttl=self.TTL_USER)

    async def get_cached_user_preferences(
        self,
        user_id: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Get cached user preferences.

        Args:
            user_id: User identifier

        Returns:
            Cached preferences or None
        """
        key = f"{self.PREFIX_USER}:{user_id}:preferences"
        return await self.get(key)

    async def mark_null_value(self, key: str) -> bool:
        """
        Mark a cache key as having a null value (cache penetration protection).

        Args:
            key: Cache key

        Returns:
            True if successful
        """
        null_key = f"{self.PREFIX_NULL}:{key}"
        return await self.set(null_key, "null", ttl=self.TTL_NULL, serialize=False)

    async def is_null_cached(self, key: str) -> bool:
        """
        Check if a key is marked as null.

        Args:
            key: Cache key

        Returns:
            True if marked as null
        """
        null_key = f"{self.PREFIX_NULL}:{key}"
        value = await self.get(null_key, deserialize=False)
        return value is not None

    async def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        Returns:
            Dict with cache statistics
        """
        try:
            info = await self.redis.info("stats")

            # Count keys by prefix
            tool_count = len(await self.redis.keys(f"{self.PREFIX_TOOL}:*"))
            llm_count = len(await self.redis.keys(f"{self.PREFIX_LLM}:*"))
            user_count = len(await self.redis.keys(f"{self.PREFIX_USER}:*"))

            return {
                "total_keys": await self.redis.dbsize(),
                "tool_cache_keys": tool_count,
                "llm_cache_keys": llm_count,
                "user_cache_keys": user_count,
                "keyspace_hits": info.get("keyspace_hits", 0),
                "keyspace_misses": info.get("keyspace_misses", 0),
                "hit_rate": self._calculate_hit_rate(
                    info.get("keyspace_hits", 0),
                    info.get("keyspace_misses", 0)
                ),
            }

        except Exception as e:
            logger.error(f"Failed to get cache stats: {e}")
            return {}

    @staticmethod
    def _calculate_hit_rate(hits: int, misses: int) -> float:
        """Calculate cache hit rate percentage."""
        total = hits + misses
        if total == 0:
            return 0.0
        return (hits / total) * 100


def cached(
    cache_type: str = "tool",
    ttl: Optional[int] = None,
    key_func: Optional[Callable] = None,
):
    """
    Decorator for caching function results.

    Args:
        cache_type: Type of cache ("tool", "llm", "user")
        ttl: Time to live in seconds
        key_func: Optional function to generate cache key

    Example:
        @cached(cache_type="tool", ttl=3600)
        async def expensive_operation(param1, param2):
            return result
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Get cache manager from args/kwargs if available
            cache_manager = kwargs.get('cache_manager')
            if not cache_manager:
                # Try to find it in args
                for arg in args:
                    if isinstance(arg, CacheManager):
                        cache_manager = arg
                        break

            if not cache_manager:
                # No cache manager available, execute without caching
                return await func(*args, **kwargs)

            # Generate cache key
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                prefix = {
                    "tool": CacheManager.PREFIX_TOOL,
                    "llm": CacheManager.PREFIX_LLM,
                    "user": CacheManager.PREFIX_USER,
                }.get(cache_type, "cache")

                cache_key = CacheManager.generate_cache_key(
                    prefix,
                    func.__name__,
                    *args,
                    **kwargs
                )

            # Try to get from cache
            cached_result = await cache_manager.get(cache_key)
            if cached_result is not None:
                logger.debug(f"Cache hit: {cache_key}")
                return cached_result

            # Check if null value is cached (penetration protection)
            if await cache_manager.is_null_cached(cache_key):
                logger.debug(f"Null value cached: {cache_key}")
                return None

            # Execute function
            logger.debug(f"Cache miss: {cache_key}")
            result = await func(*args, **kwargs)

            # Cache the result
            if result is None:
                await cache_manager.mark_null_value(cache_key)
            else:
                cache_ttl = ttl or {
                    "tool": CacheManager.TTL_TOOL,
                    "llm": CacheManager.TTL_LLM,
                    "user": CacheManager.TTL_USER,
                }.get(cache_type, 3600)

                await cache_manager.set(cache_key, result, ttl=cache_ttl)

            return result

        return wrapper
    return decorator
