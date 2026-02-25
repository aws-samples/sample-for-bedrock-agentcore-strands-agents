"""End-to-end integration tests for Zmead API.

Tests complete user flows and verifies all components work together.
Requirements: 18.1, 18.2, 18.3, 18.4
"""

import pytest
from httpx import AsyncClient


class TestHealthCheck:
    """Test health check endpoint."""
    
    async def test_health_check(self, client: AsyncClient):
        """Test that health check returns healthy status."""
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}


class TestConversationFlow:
    """Test complete conversation lifecycle flow."""
    
    async def test_create_conversation(self, client: AsyncClient):
        """Test creating a new conversation."""
        response = await client.post(
            "/api/conversations",
            json={}
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["status"] == "active"
        assert data["user_id"] == "test-user-123"
    
    async def test_list_conversations(self, client: AsyncClient):
        """Test listing conversations after creation."""
        # Create a conversation first
        create_response = await client.post("/api/conversations", json={})
        assert create_response.status_code == 200
        
        # List conversations
        response = await client.get("/api/conversations")
        assert response.status_code == 200
        data = response.json()
        assert "conversations" in data
        assert len(data["conversations"]) >= 1
    
    async def test_get_conversation_detail(self, client: AsyncClient):
        """Test getting conversation details."""
        # Create a conversation
        create_response = await client.post("/api/conversations", json={})
        conversation_id = create_response.json()["id"]
        
        # Get conversation detail
        response = await client.get(f"/api/conversations/{conversation_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["conversation"]["id"] == conversation_id
        assert "messages" in data
    
    async def test_delete_conversation(self, client: AsyncClient):
        """Test deleting a conversation."""
        # Create a conversation
        create_response = await client.post("/api/conversations", json={})
        conversation_id = create_response.json()["id"]
        
        # Delete conversation
        response = await client.delete(f"/api/conversations/{conversation_id}")
        assert response.status_code == 200
        assert response.json()["success"] is True
        
        # Verify it's deleted
        get_response = await client.get(f"/api/conversations/{conversation_id}")
        assert get_response.status_code == 404
    
    async def test_conversation_not_found(self, client: AsyncClient):
        """Test getting non-existent conversation returns 404."""
        response = await client.get("/api/conversations/non-existent-id")
        assert response.status_code == 404


class TestLibraryFlow:
    """Test library (deliverables) flow."""
    
    async def test_list_empty_library(self, client: AsyncClient):
        """Test listing empty library."""
        response = await client.get("/api/library")
        assert response.status_code == 200
        data = response.json()
        assert "deliverables" in data
        assert isinstance(data["deliverables"], list)
    
    async def test_deliverable_not_found(self, client: AsyncClient):
        """Test getting non-existent deliverable returns 404."""
        response = await client.get("/api/library/non-existent-id")
        assert response.status_code == 404


class TestTemplateFlow:
    """Test template flow."""
    
    async def test_list_templates(self, client: AsyncClient):
        """Test listing available templates."""
        response = await client.get("/api/templates")
        assert response.status_code == 200
        data = response.json()
        assert "templates" in data
        assert isinstance(data["templates"], list)


class TestCompleteUserFlow:
    """Test complete user flow from start to finish."""
    
    async def test_full_conversation_lifecycle(self, client: AsyncClient):
        """
        Test complete conversation lifecycle:
        1. Create conversation
        2. Verify it appears in list
        3. Get conversation details
        4. Delete conversation
        5. Verify it's removed from list
        """
        # 1. Create conversation
        create_response = await client.post("/api/conversations", json={})
        assert create_response.status_code == 200
        conversation_id = create_response.json()["id"]
        
        # 2. Verify it appears in list
        list_response = await client.get("/api/conversations")
        assert list_response.status_code == 200
        conversations = list_response.json()["conversations"]
        assert any(c["id"] == conversation_id for c in conversations)
        
        # 3. Get conversation details
        detail_response = await client.get(f"/api/conversations/{conversation_id}")
        assert detail_response.status_code == 200
        assert detail_response.json()["conversation"]["id"] == conversation_id
        
        # 4. Delete conversation
        delete_response = await client.delete(f"/api/conversations/{conversation_id}")
        assert delete_response.status_code == 200
        
        # 5. Verify it's removed
        final_list_response = await client.get("/api/conversations")
        final_conversations = final_list_response.json()["conversations"]
        assert not any(c["id"] == conversation_id for c in final_conversations)
    
    async def test_multiple_conversations(self, client: AsyncClient):
        """Test creating and managing multiple conversations."""
        # Create multiple conversations
        conversation_ids = []
        for i in range(3):
            response = await client.post("/api/conversations", json={})
            assert response.status_code == 200
            conversation_ids.append(response.json()["id"])
        
        # Verify all appear in list
        list_response = await client.get("/api/conversations")
        conversations = list_response.json()["conversations"]
        for conv_id in conversation_ids:
            assert any(c["id"] == conv_id for c in conversations)
        
        # Delete all
        for conv_id in conversation_ids:
            delete_response = await client.delete(f"/api/conversations/{conv_id}")
            assert delete_response.status_code == 200


class TestErrorHandling:
    """Test error handling across the API."""
    
    async def test_invalid_conversation_id(self, client: AsyncClient):
        """Test handling of invalid conversation ID."""
        response = await client.get("/api/conversations/invalid-uuid-format")
        assert response.status_code == 404
    
    async def test_delete_nonexistent_conversation(self, client: AsyncClient):
        """Test deleting non-existent conversation."""
        response = await client.delete("/api/conversations/nonexistent-id")
        assert response.status_code == 404
    
    async def test_delete_nonexistent_deliverable(self, client: AsyncClient):
        """Test deleting non-existent deliverable."""
        response = await client.delete("/api/library/nonexistent-id")
        assert response.status_code == 404


class TestResponseTimes:
    """Test response time requirements."""
    
    async def test_health_check_response_time(self, client: AsyncClient):
        """Test health check responds quickly."""
        import time
        start = time.time()
        response = await client.get("/health")
        elapsed = time.time() - start
        
        assert response.status_code == 200
        # Should respond in under 2 seconds (Requirement 18.2)
        assert elapsed < 2.0
    
    async def test_list_conversations_response_time(self, client: AsyncClient):
        """Test list conversations responds within 2 seconds."""
        import time
        start = time.time()
        response = await client.get("/api/conversations")
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0
    
    async def test_create_conversation_response_time(self, client: AsyncClient):
        """Test create conversation responds within 2 seconds."""
        import time
        start = time.time()
        response = await client.post("/api/conversations", json={})
        elapsed = time.time() - start
        
        assert response.status_code == 200
        assert elapsed < 2.0
