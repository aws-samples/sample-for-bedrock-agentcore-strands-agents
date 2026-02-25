"""
AgentCore Memory integration for Zmead AI Agent.
Provides conversation persistence and semantic memory capabilities.
"""

import logging
import boto3
from typing import Optional, List, Dict, Any
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class AgentMemoryManager:
    """
    Manages AgentCore Memory for conversation persistence and user context.
    
    Uses AgentCore Memory service for:
    - Short-term memory (STM): Conversation events with automatic expiry
    - Long-term memory (LTM): Semantic memory for user context and facts
    """
    
    def __init__(
        self,
        user_id: str,
        region: str = "us-west-2",
        event_expiry_days: int = 90,
    ):
        """
        Initialize the memory manager.
        
        Args:
            user_id: The user's unique identifier
            region: AWS region for AgentCore services
            event_expiry_days: Number of days to retain events
        """
        self.user_id = user_id
        self.region = region
        self.event_expiry_days = event_expiry_days
        self.memory_id = f"zmead-{user_id}"
        
        # Initialize the AgentCore client
        self._client = None
        self._memory_resource_id: Optional[str] = None
    
    @property
    def client(self):
        """Lazy initialization of the AgentCore client."""
        if self._client is None:
            self._client = boto3.client(
                "bedrock-agentcore",
                region_name=self.region,
            )
        return self._client
    
    async def initialize(self) -> bool:
        """
        Initialize or retrieve the memory resource for this user.
        
        Returns:
            True if memory was initialized successfully
        """
        try:
            # Try to get existing memory resource
            existing = await self._get_memory_resource()
            if existing:
                self._memory_resource_id = existing["memoryId"]
                logger.info(f"Found existing memory resource: {self._memory_resource_id}")
                return True
            
            # Create new memory resource with semantic strategy
            self._memory_resource_id = await self._create_memory_resource()
            logger.info(f"Created new memory resource: {self._memory_resource_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize memory: {e}", exc_info=True)
            return False
    
    async def _get_memory_resource(self) -> Optional[Dict[str, Any]]:
        """Get existing memory resource for this user."""
        try:
            # List memory resources and find one matching our naming convention
            response = self.client.list_memories(maxResults=100)
            
            for memory in response.get("memories", []):
                if memory.get("name") == self.memory_id:
                    return memory
            
            return None
            
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                return None
            raise
    
    async def _create_memory_resource(self) -> str:
        """Create a new memory resource with semantic strategy."""
        try:
            response = self.client.create_memory(
                name=self.memory_id,
                description=f"Memory for Zmead user {self.user_id}",
                eventExpiryDays=self.event_expiry_days,
                strategies=[
                    {
                        "semanticMemoryStrategy": {
                            "name": "UserContext",
                        }
                    }
                ],
            )
            
            return response["memoryId"]
            
        except ClientError as e:
            logger.warning(f"Failed to create memory resource: {e}")
            raise
    
    async def store_event(
        self,
        event_type: str,
        content: Dict[str, Any],
        session_id: Optional[str] = None,
    ) -> bool:
        """
        Store an event in short-term memory.
        
        Args:
            event_type: Type of event (e.g., "message", "tool_use", "file_created")
            content: Event content
            session_id: Optional session identifier
            
        Returns:
            True if event was stored successfully
        """
        if not self._memory_resource_id:
            await self.initialize()
        
        try:
            self.client.create_memory_event(
                memoryId=self._memory_resource_id,
                eventType=event_type,
                content=content,
                sessionId=session_id,
            )
            return True
            
        except Exception as e:
            logger.error(f"Failed to store event: {e}")
            return False
    
    async def store_fact(
        self,
        fact: str,
        namespace: str = "UserContext",
    ) -> bool:
        """
        Store a fact in semantic (long-term) memory.
        
        Args:
            fact: The fact to store
            namespace: Memory namespace (strategy name)
            
        Returns:
            True if fact was stored successfully
        """
        if not self._memory_resource_id:
            await self.initialize()
        
        try:
            self.client.create_semantic_memory(
                memoryId=self._memory_resource_id,
                strategyName=namespace,
                content=fact,
            )
            return True
            
        except Exception as e:
            logger.error(f"Failed to store fact: {e}")
            return False
    
    async def retrieve_context(
        self,
        query: str,
        namespace: str = "UserContext",
        max_results: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant context from semantic memory.
        
        Args:
            query: Search query
            namespace: Memory namespace to search
            max_results: Maximum number of results
            
        Returns:
            List of relevant memory items
        """
        if not self._memory_resource_id:
            await self.initialize()
        
        try:
            response = self.client.search_semantic_memory(
                memoryId=self._memory_resource_id,
                strategyName=namespace,
                query=query,
                maxResults=max_results,
            )
            
            return response.get("results", [])
            
        except Exception as e:
            logger.error(f"Failed to retrieve context: {e}")
            return []
    
    async def get_recent_events(
        self,
        session_id: Optional[str] = None,
        max_results: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Get recent events from short-term memory.
        
        Args:
            session_id: Optional session to filter by
            max_results: Maximum number of events
            
        Returns:
            List of recent events
        """
        if not self._memory_resource_id:
            await self.initialize()
        
        try:
            params = {
                "memoryId": self._memory_resource_id,
                "maxResults": max_results,
            }
            if session_id:
                params["sessionId"] = session_id
            
            response = self.client.list_memory_events(**params)
            
            return response.get("events", [])
            
        except Exception as e:
            logger.error(f"Failed to get recent events: {e}")
            return []
    
    async def delete_memory(self) -> bool:
        """
        Delete the memory resource for this user.
        
        Returns:
            True if memory was deleted successfully
        """
        if not self._memory_resource_id:
            return True
        
        try:
            self.client.delete_memory(memoryId=self._memory_resource_id)
            self._memory_resource_id = None
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete memory: {e}")
            return False
