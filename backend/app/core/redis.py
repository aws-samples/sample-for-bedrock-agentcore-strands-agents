import json
from typing import Optional, Any
from datetime import timedelta
import os
import redis.asyncio as redis
from app.core.config import get_settings

settings = get_settings()

# Lambda environment detection
IS_LAMBDA = os.environ.get('AWS_LAMBDA_FUNCTION_NAME') is not None


def _create_redis_client() -> redis.Redis:
    """Create a new Redis client."""
    return redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True
    )


async def get_redis() -> redis.Redis:
    """Get Redis client instance. Creates new client each time in Lambda."""
    return _create_redis_client()


async def close_redis():
    """Close Redis connection."""
    pass  # Each request creates its own client in Lambda


class SessionStorage:
    """Session storage utilities using Redis."""
    
    PREFIX = "session:"
    TTL = timedelta(hours=24)
    
    def __init__(self, client: redis.Redis):
        self.client = client
    
    async def create(self, session_id: str, user_data: dict) -> None:
        """Create a new session."""
        key = f"{self.PREFIX}{session_id}"
        await self.client.setex(
            key,
            self.TTL,
            json.dumps(user_data)
        )
    
    async def get(self, session_id: str) -> Optional[dict]:
        """Get session data."""
        key = f"{self.PREFIX}{session_id}"
        data = await self.client.get(key)
        if data:
            return json.loads(data)
        return None
    
    async def delete(self, session_id: str) -> None:
        """Delete a session."""
        key = f"{self.PREFIX}{session_id}"
        await self.client.delete(key)
    
    async def refresh(self, session_id: str) -> bool:
        """Refresh session TTL."""
        key = f"{self.PREFIX}{session_id}"
        return await self.client.expire(key, self.TTL)


class TaskStatusStorage:
    """Task status storage utilities using Redis."""
    
    PREFIX = "task:"
    TTL = timedelta(hours=2)  # TTL after completion
    RUNNING_TTL = timedelta(hours=1)  # TTL for running tasks (60 minutes max)
    
    def __init__(self, client: redis.Redis):
        self.client = client
    
    async def create(self, task_id: str, conversation_id: str) -> None:
        """Create a new task status entry."""
        key = f"{self.PREFIX}{task_id}"
        data = {
            "conversation_id": conversation_id,
            "status": "running",
            "progress": 0,
            "started_at": None,  # Will be set by caller
            "updated_at": None,
            "partial_results": [],  # Store partial results for reconnection
            "accumulated_text": "",  # Store accumulated text content
        }
        # Set with running TTL (60 minutes)
        await self.client.setex(key, self.RUNNING_TTL, json.dumps(data))
    
    async def get(self, task_id: str) -> Optional[dict]:
        """Get task status."""
        key = f"{self.PREFIX}{task_id}"
        data = await self.client.get(key)
        if data:
            return json.loads(data)
        return None
    
    async def update(self, task_id: str, **kwargs) -> None:
        """Update task status fields."""
        key = f"{self.PREFIX}{task_id}"
        data = await self.get(task_id)
        if data:
            data.update(kwargs)
            # Preserve running TTL
            ttl = await self.client.ttl(key)
            if ttl > 0:
                await self.client.setex(key, ttl, json.dumps(data))
            else:
                await self.client.setex(key, self.RUNNING_TTL, json.dumps(data))
    
    async def append_partial_result(self, task_id: str, result: dict) -> None:
        """Append a partial result to the task."""
        key = f"{self.PREFIX}{task_id}"
        data = await self.get(task_id)
        if data:
            if "partial_results" not in data:
                data["partial_results"] = []
            data["partial_results"].append(result)
            ttl = await self.client.ttl(key)
            if ttl > 0:
                await self.client.setex(key, ttl, json.dumps(data))
    
    async def append_text(self, task_id: str, text: str) -> None:
        """Append text content to the accumulated text."""
        key = f"{self.PREFIX}{task_id}"
        data = await self.get(task_id)
        if data:
            data["accumulated_text"] = data.get("accumulated_text", "") + text
            ttl = await self.client.ttl(key)
            if ttl > 0:
                await self.client.setex(key, ttl, json.dumps(data))
    
    async def get_partial_results(self, task_id: str) -> list:
        """Get partial results for a task."""
        data = await self.get(task_id)
        if data:
            return data.get("partial_results", [])
        return []
    
    async def complete(self, task_id: str, status: str = "completed") -> None:
        """Mark task as complete and set TTL."""
        key = f"{self.PREFIX}{task_id}"
        data = await self.get(task_id)
        if data:
            data["status"] = status
            await self.client.setex(key, self.TTL, json.dumps(data))
    
    async def delete(self, task_id: str) -> None:
        """Delete task status."""
        key = f"{self.PREFIX}{task_id}"
        await self.client.delete(key)
    
    async def get_running_task_for_conversation(self, conversation_id: str) -> Optional[str]:
        """Find a running task for a conversation."""
        # Scan for task keys and find one matching the conversation
        cursor = 0
        while True:
            cursor, keys = await self.client.scan(cursor, match=f"{self.PREFIX}*", count=100)
            for key in keys:
                data = await self.client.get(key)
                if data:
                    task_data = json.loads(data)
                    if (task_data.get("conversation_id") == conversation_id and 
                        task_data.get("status") == "running"):
                        return key.replace(self.PREFIX, "")
            if cursor == 0:
                break
        return None


class WebSocketConnectionStorage:
    """WebSocket connection mapping using Redis."""
    
    PREFIX = "ws:user:"
    
    def __init__(self, client: redis.Redis):
        self.client = client
    
    async def add_connection(self, user_id: str, connection_id: str) -> None:
        """Add a WebSocket connection for a user."""
        key = f"{self.PREFIX}{user_id}"
        await self.client.sadd(key, connection_id)
    
    async def remove_connection(self, user_id: str, connection_id: str) -> None:
        """Remove a WebSocket connection for a user."""
        key = f"{self.PREFIX}{user_id}"
        await self.client.srem(key, connection_id)
    
    async def get_connections(self, user_id: str) -> set:
        """Get all WebSocket connections for a user."""
        key = f"{self.PREFIX}{user_id}"
        return await self.client.smembers(key)
    
    async def clear_connections(self, user_id: str) -> None:
        """Clear all WebSocket connections for a user."""
        key = f"{self.PREFIX}{user_id}"
        await self.client.delete(key)


class RateLimiter:
    """Rate limiting using Redis."""
    
    PREFIX = "rate:"
    WINDOW = timedelta(minutes=1)
    
    def __init__(self, client: redis.Redis):
        self.client = client
    
    async def check(self, user_id: str, endpoint: str, limit: int) -> bool:
        """Check if request is within rate limit. Returns True if allowed."""
        key = f"{self.PREFIX}{user_id}:{endpoint}"
        current = await self.client.get(key)
        
        if current is None:
            await self.client.setex(key, self.WINDOW, 1)
            return True
        
        if int(current) >= limit:
            return False
        
        await self.client.incr(key)
        return True
    
    async def get_remaining(self, user_id: str, endpoint: str, limit: int) -> int:
        """Get remaining requests in current window."""
        key = f"{self.PREFIX}{user_id}:{endpoint}"
        current = await self.client.get(key)
        if current is None:
            return limit
        return max(0, limit - int(current))


async def get_session_storage() -> SessionStorage:
    """Dependency to get session storage."""
    client = await get_redis()
    return SessionStorage(client)


async def get_task_storage() -> TaskStatusStorage:
    """Dependency to get task status storage."""
    client = await get_redis()
    return TaskStatusStorage(client)


async def get_ws_storage() -> WebSocketConnectionStorage:
    """Dependency to get WebSocket connection storage."""
    client = await get_redis()
    return WebSocketConnectionStorage(client)


async def get_rate_limiter() -> RateLimiter:
    """Dependency to get rate limiter."""
    client = await get_redis()
    return RateLimiter(client)


async def get_cache_manager():
    """Dependency to get cache manager."""
    from app.core.cache_manager import CacheManager
    client = await get_redis()
    return CacheManager(client)
