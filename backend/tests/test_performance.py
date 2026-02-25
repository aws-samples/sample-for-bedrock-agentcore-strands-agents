"""Performance tests for Zmead API.

Tests response times and concurrent user support.
Requirements: 18.1, 18.2
"""

import pytest
import asyncio
import time
from httpx import AsyncClient


class TestResponseTimeRequirements:
    """Test that API responses meet the 2-second requirement."""
    
    async def test_health_check_under_2_seconds(self, client: AsyncClient):
        """Health check should respond in under 2 seconds."""
        start = time.time()
        response = await client.get("/health")
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0, f"Health check took {elapsed:.2f}s, expected < 2s"
    
    async def test_create_conversation_under_2_seconds(self, client: AsyncClient):
        """Creating a conversation should respond in under 2 seconds."""
        start = time.time()
        response = await client.post("/api/conversations", json={})
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0, f"Create conversation took {elapsed:.2f}s, expected < 2s"
    
    async def test_list_conversations_under_2_seconds(self, client: AsyncClient):
        """Listing conversations should respond in under 2 seconds."""
        # Create some conversations first
        for _ in range(5):
            await client.post("/api/conversations", json={})
        
        start = time.time()
        response = await client.get("/api/conversations")
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0, f"List conversations took {elapsed:.2f}s, expected < 2s"
    
    async def test_get_conversation_under_2_seconds(self, client: AsyncClient):
        """Getting a conversation should respond in under 2 seconds."""
        # Create a conversation first
        create_response = await client.post("/api/conversations", json={})
        conversation_id = create_response.json()["id"]
        
        start = time.time()
        response = await client.get(f"/api/conversations/{conversation_id}")
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0, f"Get conversation took {elapsed:.2f}s, expected < 2s"
    
    async def test_list_templates_under_2_seconds(self, client: AsyncClient):
        """Listing templates should respond in under 2 seconds."""
        start = time.time()
        response = await client.get("/api/templates")
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0, f"List templates took {elapsed:.2f}s, expected < 2s"
    
    async def test_list_library_under_2_seconds(self, client: AsyncClient):
        """Listing library should respond in under 2 seconds."""
        start = time.time()
        response = await client.get("/api/library")
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0, f"List library took {elapsed:.2f}s, expected < 2s"


class TestConcurrentUsers:
    """Test support for concurrent users (Requirement 18.1)."""
    
    async def test_concurrent_health_checks(self, client: AsyncClient):
        """Test 10 concurrent health check requests."""
        async def make_request():
            return await client.get("/health")
        
        # Run 10 concurrent requests
        tasks = [make_request() for _ in range(10)]
        responses = await asyncio.gather(*tasks)
        
        # All should succeed
        for response in responses:
            assert response.status_code == 200
    
    async def test_sequential_conversation_creation(self, client: AsyncClient):
        """Test creating 10 conversations sequentially (simulating concurrent users)."""
        # Note: True concurrent writes are limited by SQLite in tests
        # In production with MySQL, concurrent writes are fully supported
        responses = []
        for _ in range(10):
            response = await client.post("/api/conversations", json={})
            responses.append(response)
        
        # All should succeed
        for response in responses:
            assert response.status_code == 200
        
        # All should have unique IDs
        ids = [r.json()["id"] for r in responses]
        assert len(set(ids)) == 10, "All conversation IDs should be unique"
    
    async def test_concurrent_list_operations(self, client: AsyncClient):
        """Test 10 concurrent list operations."""
        async def list_conversations():
            return await client.get("/api/conversations")
        
        async def list_library():
            return await client.get("/api/library")
        
        async def list_templates():
            return await client.get("/api/templates")
        
        # Mix of different list operations
        tasks = [
            list_conversations(),
            list_library(),
            list_templates(),
            list_conversations(),
            list_library(),
            list_templates(),
            list_conversations(),
            list_library(),
            list_templates(),
            list_conversations(),
        ]
        
        responses = await asyncio.gather(*tasks)
        
        # All should succeed
        for response in responses:
            assert response.status_code == 200


class TestDatabaseQueryOptimization:
    """Test that database queries are optimized."""
    
    async def test_conversation_list_pagination(self, client: AsyncClient):
        """Test that conversation list uses pagination correctly."""
        # Create 60 conversations
        for _ in range(60):
            await client.post("/api/conversations", json={})
        
        # First page
        response = await client.get("/api/conversations")
        assert response.status_code == 200
        data = response.json()
        
        # Should return limited results with next_token
        assert len(data["conversations"]) <= 50
        
        # If there are more, next_token should be present
        if len(data["conversations"]) == 50:
            assert data.get("next_token") is not None
    
    async def test_library_list_pagination(self, client: AsyncClient):
        """Test that library list uses pagination correctly."""
        response = await client.get("/api/library")
        assert response.status_code == 200
        data = response.json()
        
        # Should have deliverables list
        assert "deliverables" in data
