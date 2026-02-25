"""Error handling tests for Zmead API.

Tests that all error cases are handled gracefully with consistent error message format.
Requirements: 10.1, 10.2, 10.3, 10.4
"""

import pytest
from httpx import AsyncClient

from app.services.error_handling import (
    AgentErrorHandler,
    ErrorCode,
    UserFriendlyError,
    ERROR_MESSAGES,
)


class TestErrorMessageFormat:
    """Test that error messages follow a consistent format."""
    
    def test_all_error_codes_have_messages(self):
        """Verify all error codes have corresponding user-friendly messages."""
        for code in ErrorCode:
            assert code in ERROR_MESSAGES, f"Missing message for {code}"
    
    def test_error_message_structure(self):
        """Verify error messages have required fields."""
        for code, error in ERROR_MESSAGES.items():
            assert isinstance(error, UserFriendlyError)
            assert error.code == code
            assert error.message, f"Empty message for {code}"
            assert error.guidance, f"Empty guidance for {code}"
            assert isinstance(error.retryable, bool)
    
    def test_user_friendly_error_creation(self):
        """Test creating user-friendly errors."""
        error = AgentErrorHandler.get_user_friendly_error(ErrorCode.TASK_TIMEOUT)
        
        assert error.code == ErrorCode.TASK_TIMEOUT
        assert "60-minute" in error.message
        assert error.guidance
        assert error.retryable is True
    
    def test_user_friendly_error_with_details(self):
        """Test creating user-friendly errors with details."""
        error = AgentErrorHandler.get_user_friendly_error(
            ErrorCode.EXECUTION_ERROR,
            details="Connection refused"
        )
        
        assert error.code == ErrorCode.EXECUTION_ERROR
        assert error.details == "Connection refused"


class TestExceptionClassification:
    """Test exception classification into error codes."""
    
    def test_timeout_exception(self):
        """Test timeout exceptions are classified correctly."""
        exc = Exception("Operation timed out")
        code = AgentErrorHandler.classify_exception(exc)
        assert code == ErrorCode.TASK_TIMEOUT
    
    def test_cancelled_exception(self):
        """Test cancelled exceptions are classified correctly."""
        exc = Exception("Task was cancelled")
        code = AgentErrorHandler.classify_exception(exc)
        assert code == ErrorCode.TASK_CANCELLED
    
    def test_auth_exception(self):
        """Test auth exceptions are classified correctly."""
        exc = Exception("Unauthorized access")
        code = AgentErrorHandler.classify_exception(exc)
        assert code == ErrorCode.AUTH_UNAUTHORIZED
    
    def test_connection_exception(self):
        """Test connection exceptions are classified correctly."""
        exc = Exception("Connection refused")
        code = AgentErrorHandler.classify_exception(exc)
        assert code == ErrorCode.CONNECTION_ERROR
    
    def test_model_exception(self):
        """Test model exceptions are classified correctly."""
        exc = Exception("Bedrock model error")
        code = AgentErrorHandler.classify_exception(exc)
        assert code == ErrorCode.MODEL_ERROR
    
    def test_not_found_exception(self):
        """Test not found exceptions are classified correctly."""
        exc = Exception("Resource not found")
        code = AgentErrorHandler.classify_exception(exc)
        assert code == ErrorCode.RESOURCE_NOT_FOUND
    
    def test_unknown_exception(self):
        """Test unknown exceptions default to execution error."""
        exc = Exception("Some random error")
        code = AgentErrorHandler.classify_exception(exc)
        assert code == ErrorCode.EXECUTION_ERROR


class TestErrorHandlerResponses:
    """Test error handler response generation."""
    
    def test_handle_exception_response_format(self):
        """Test that exception handling returns correct format."""
        exc = Exception("Test error")
        response = AgentErrorHandler.handle_exception(exc)
        
        assert response["type"] == "error"
        assert "data" in response
        assert "error" in response["data"]
        
        error = response["data"]["error"]
        assert "code" in error
        assert "message" in error
        assert "guidance" in error
        assert "retryable" in error
    
    def test_timeout_error_response(self):
        """Test timeout error response."""
        response = AgentErrorHandler.create_timeout_error()
        
        assert response["type"] == "error"
        error = response["data"]["error"]
        assert error["code"] == ErrorCode.TASK_TIMEOUT.value
        assert "60-minute" in error["message"]
        assert error["retryable"] is True
    
    def test_cancellation_error_response(self):
        """Test cancellation error response."""
        response = AgentErrorHandler.create_cancellation_error()
        
        assert response["type"] == "error"
        error = response["data"]["error"]
        assert error["code"] == ErrorCode.TASK_CANCELLED.value
        assert error["retryable"] is True


class TestAPIErrorResponses:
    """Test API endpoint error responses."""
    
    async def test_conversation_not_found_error(self, client: AsyncClient):
        """Test 404 error for non-existent conversation."""
        response = await client.get("/api/conversations/non-existent-id")
        
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data
    
    async def test_deliverable_not_found_error(self, client: AsyncClient):
        """Test 404 error for non-existent deliverable."""
        response = await client.get("/api/library/non-existent-id")
        
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data
    
    async def test_delete_nonexistent_conversation_error(self, client: AsyncClient):
        """Test 404 error when deleting non-existent conversation."""
        response = await client.delete("/api/conversations/non-existent-id")
        
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data
    
    async def test_delete_nonexistent_deliverable_error(self, client: AsyncClient):
        """Test 404 error when deleting non-existent deliverable."""
        response = await client.delete("/api/library/non-existent-id")
        
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data


class TestErrorGuidance:
    """Test that errors provide helpful guidance."""
    
    def test_timeout_guidance(self):
        """Test timeout error provides helpful guidance."""
        error = AgentErrorHandler.get_user_friendly_error(ErrorCode.TASK_TIMEOUT)
        assert "smaller" in error.guidance.lower() or "break" in error.guidance.lower()
    
    def test_file_too_large_guidance(self):
        """Test file too large error provides size limit."""
        error = AgentErrorHandler.get_user_friendly_error(ErrorCode.FILE_TOO_LARGE)
        assert "200MB" in error.guidance
    
    def test_invalid_file_type_guidance(self):
        """Test invalid file type error lists supported formats."""
        error = AgentErrorHandler.get_user_friendly_error(ErrorCode.INVALID_FILE_TYPE)
        assert "supported" in error.guidance.lower()
    
    def test_auth_error_guidance(self):
        """Test auth error provides sign-in guidance."""
        error = AgentErrorHandler.get_user_friendly_error(ErrorCode.AUTH_EXPIRED_TOKEN)
        assert "sign in" in error.guidance.lower()


class TestRetryableErrors:
    """Test that retryable flag is set correctly."""
    
    def test_retryable_errors(self):
        """Test that appropriate errors are marked as retryable."""
        retryable_codes = [
            ErrorCode.TASK_TIMEOUT,
            ErrorCode.TASK_CANCELLED,
            ErrorCode.EXECUTION_ERROR,
            ErrorCode.AGENT_ERROR,
            ErrorCode.TOOL_ERROR,
            ErrorCode.MODEL_ERROR,
            ErrorCode.RESOURCE_LIMIT_EXCEEDED,
            ErrorCode.INVALID_INPUT,
            ErrorCode.INVALID_FILE_TYPE,
            ErrorCode.FILE_TOO_LARGE,
            ErrorCode.CONNECTION_ERROR,
            ErrorCode.WEBSOCKET_ERROR,
            ErrorCode.UNKNOWN_ERROR,
        ]
        
        for code in retryable_codes:
            error = ERROR_MESSAGES[code]
            assert error.retryable is True, f"{code} should be retryable"
    
    def test_non_retryable_errors(self):
        """Test that appropriate errors are marked as non-retryable."""
        non_retryable_codes = [
            ErrorCode.AUTH_INVALID_TOKEN,
            ErrorCode.AUTH_EXPIRED_TOKEN,
            ErrorCode.AUTH_UNAUTHORIZED,
            ErrorCode.TASK_NOT_FOUND,
            ErrorCode.TASK_NOT_RUNNING,
            ErrorCode.RESOURCE_NOT_FOUND,
            ErrorCode.RESOURCE_ACCESS_DENIED,
        ]
        
        for code in non_retryable_codes:
            error = ERROR_MESSAGES[code]
            assert error.retryable is False, f"{code} should not be retryable"
