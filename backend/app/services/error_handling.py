"""Error handling service for agent execution."""

import logging
from typing import Optional, Dict, Any
from enum import Enum
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class ErrorCode(str, Enum):
    """Error codes for agent execution errors."""
    # Authentication errors
    AUTH_INVALID_TOKEN = "AUTH_INVALID_TOKEN"
    AUTH_EXPIRED_TOKEN = "AUTH_EXPIRED_TOKEN"
    AUTH_UNAUTHORIZED = "AUTH_UNAUTHORIZED"
    
    # Task errors
    TASK_NOT_FOUND = "TASK_NOT_FOUND"
    TASK_NOT_RUNNING = "TASK_NOT_RUNNING"
    TASK_TIMEOUT = "TASK_TIMEOUT"
    TASK_CANCELLED = "TASK_CANCELLED"
    
    # Execution errors
    EXECUTION_ERROR = "EXECUTION_ERROR"
    AGENT_ERROR = "AGENT_ERROR"
    TOOL_ERROR = "TOOL_ERROR"
    MODEL_ERROR = "MODEL_ERROR"
    
    # Resource errors
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    RESOURCE_ACCESS_DENIED = "RESOURCE_ACCESS_DENIED"
    RESOURCE_LIMIT_EXCEEDED = "RESOURCE_LIMIT_EXCEEDED"
    
    # Input errors
    INVALID_INPUT = "INVALID_INPUT"
    INVALID_FILE_TYPE = "INVALID_FILE_TYPE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    
    # Connection errors
    CONNECTION_ERROR = "CONNECTION_ERROR"
    WEBSOCKET_ERROR = "WEBSOCKET_ERROR"
    
    # Unknown errors
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


@dataclass
class UserFriendlyError:
    """User-friendly error with guidance."""
    code: ErrorCode
    message: str
    guidance: str
    details: Optional[str] = None
    retryable: bool = False


# Error message mappings
ERROR_MESSAGES: Dict[ErrorCode, UserFriendlyError] = {
    ErrorCode.AUTH_INVALID_TOKEN: UserFriendlyError(
        code=ErrorCode.AUTH_INVALID_TOKEN,
        message="Your session is invalid.",
        guidance="Please sign in again to continue.",
        retryable=False,
    ),
    ErrorCode.AUTH_EXPIRED_TOKEN: UserFriendlyError(
        code=ErrorCode.AUTH_EXPIRED_TOKEN,
        message="Your session has expired.",
        guidance="Please sign in again to continue.",
        retryable=False,
    ),
    ErrorCode.AUTH_UNAUTHORIZED: UserFriendlyError(
        code=ErrorCode.AUTH_UNAUTHORIZED,
        message="You don't have permission to access this resource.",
        guidance="Please check your permissions or contact support.",
        retryable=False,
    ),
    ErrorCode.TASK_NOT_FOUND: UserFriendlyError(
        code=ErrorCode.TASK_NOT_FOUND,
        message="The requested task was not found.",
        guidance="The task may have expired or been deleted. Please start a new conversation.",
        retryable=False,
    ),
    ErrorCode.TASK_NOT_RUNNING: UserFriendlyError(
        code=ErrorCode.TASK_NOT_RUNNING,
        message="No task is currently running.",
        guidance="You can send a new message to start a task.",
        retryable=False,
    ),
    ErrorCode.TASK_TIMEOUT: UserFriendlyError(
        code=ErrorCode.TASK_TIMEOUT,
        message="The task exceeded the 60-minute time limit.",
        guidance="Please try breaking your request into smaller, more focused tasks.",
        retryable=True,
    ),
    ErrorCode.TASK_CANCELLED: UserFriendlyError(
        code=ErrorCode.TASK_CANCELLED,
        message="The task was cancelled.",
        guidance="You can send a new message to start a new task.",
        retryable=True,
    ),
    ErrorCode.EXECUTION_ERROR: UserFriendlyError(
        code=ErrorCode.EXECUTION_ERROR,
        message="An error occurred while processing your request.",
        guidance="Please try again. If the problem persists, try rephrasing your request.",
        retryable=True,
    ),
    ErrorCode.AGENT_ERROR: UserFriendlyError(
        code=ErrorCode.AGENT_ERROR,
        message="The AI agent encountered an error.",
        guidance="Please try again with a simpler request or different approach.",
        retryable=True,
    ),
    ErrorCode.TOOL_ERROR: UserFriendlyError(
        code=ErrorCode.TOOL_ERROR,
        message="A tool encountered an error during execution.",
        guidance="Please try again. The tool may be temporarily unavailable.",
        retryable=True,
    ),
    ErrorCode.MODEL_ERROR: UserFriendlyError(
        code=ErrorCode.MODEL_ERROR,
        message="The AI model encountered an error.",
        guidance="Please try again in a few moments.",
        retryable=True,
    ),
    ErrorCode.RESOURCE_NOT_FOUND: UserFriendlyError(
        code=ErrorCode.RESOURCE_NOT_FOUND,
        message="The requested resource was not found.",
        guidance="Please check that the resource exists and try again.",
        retryable=False,
    ),
    ErrorCode.RESOURCE_ACCESS_DENIED: UserFriendlyError(
        code=ErrorCode.RESOURCE_ACCESS_DENIED,
        message="Access to the resource was denied.",
        guidance="Please check your permissions or try a different resource.",
        retryable=False,
    ),
    ErrorCode.RESOURCE_LIMIT_EXCEEDED: UserFriendlyError(
        code=ErrorCode.RESOURCE_LIMIT_EXCEEDED,
        message="A resource limit has been exceeded.",
        guidance="Please wait a moment before trying again, or reduce the scope of your request.",
        retryable=True,
    ),
    ErrorCode.INVALID_INPUT: UserFriendlyError(
        code=ErrorCode.INVALID_INPUT,
        message="The input provided is invalid.",
        guidance="Please check your input and try again.",
        retryable=True,
    ),
    ErrorCode.INVALID_FILE_TYPE: UserFriendlyError(
        code=ErrorCode.INVALID_FILE_TYPE,
        message="The file type is not supported.",
        guidance="Supported formats: PDF, Word, Excel, PPT, CSV, JSON, Markdown, images, and videos.",
        retryable=True,
    ),
    ErrorCode.FILE_TOO_LARGE: UserFriendlyError(
        code=ErrorCode.FILE_TOO_LARGE,
        message="The file is too large.",
        guidance="Please upload a file smaller than 200MB.",
        retryable=True,
    ),
    ErrorCode.CONNECTION_ERROR: UserFriendlyError(
        code=ErrorCode.CONNECTION_ERROR,
        message="A connection error occurred.",
        guidance="Please check your internet connection and try again.",
        retryable=True,
    ),
    ErrorCode.WEBSOCKET_ERROR: UserFriendlyError(
        code=ErrorCode.WEBSOCKET_ERROR,
        message="The real-time connection was interrupted.",
        guidance="Reconnecting automatically. If the problem persists, refresh the page.",
        retryable=True,
    ),
    ErrorCode.UNKNOWN_ERROR: UserFriendlyError(
        code=ErrorCode.UNKNOWN_ERROR,
        message="An unexpected error occurred.",
        guidance="Please try again. If the problem persists, contact support.",
        retryable=True,
    ),
}


class AgentErrorHandler:
    """Handles errors during agent execution and converts them to user-friendly messages."""
    
    @staticmethod
    def get_user_friendly_error(
        code: ErrorCode,
        details: Optional[str] = None,
    ) -> UserFriendlyError:
        """
        Get a user-friendly error message for the given error code.
        
        Args:
            code: The error code
            details: Optional technical details
        
        Returns:
            UserFriendlyError with message and guidance
        """
        error = ERROR_MESSAGES.get(code, ERROR_MESSAGES[ErrorCode.UNKNOWN_ERROR])
        if details:
            error = UserFriendlyError(
                code=error.code,
                message=error.message,
                guidance=error.guidance,
                details=details,
                retryable=error.retryable,
            )
        return error
    
    @staticmethod
    def classify_exception(exception: Exception) -> ErrorCode:
        """
        Classify an exception into an error code.
        
        Args:
            exception: The exception to classify
        
        Returns:
            The appropriate ErrorCode
        """
        exception_type = type(exception).__name__
        exception_message = str(exception).lower()
        
        # Timeout errors
        if "timeout" in exception_message or "timed out" in exception_message:
            return ErrorCode.TASK_TIMEOUT
        
        # Cancelled errors
        if "cancelled" in exception_message or "canceled" in exception_message:
            return ErrorCode.TASK_CANCELLED
        
        # Authentication errors
        if "auth" in exception_message or "unauthorized" in exception_message:
            return ErrorCode.AUTH_UNAUTHORIZED
        
        # Connection errors
        if "connection" in exception_message or "network" in exception_message:
            return ErrorCode.CONNECTION_ERROR
        
        # Model errors
        if "model" in exception_message or "bedrock" in exception_message:
            return ErrorCode.MODEL_ERROR
        
        # Tool errors
        if "tool" in exception_message:
            return ErrorCode.TOOL_ERROR
        
        # Resource errors
        if "not found" in exception_message:
            return ErrorCode.RESOURCE_NOT_FOUND
        if "access denied" in exception_message or "permission" in exception_message:
            return ErrorCode.RESOURCE_ACCESS_DENIED
        if "limit" in exception_message or "quota" in exception_message:
            return ErrorCode.RESOURCE_LIMIT_EXCEEDED
        
        # Default to execution error
        return ErrorCode.EXECUTION_ERROR
    
    @staticmethod
    def handle_exception(
        exception: Exception,
        context: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Handle an exception and return a user-friendly error response.
        
        Args:
            exception: The exception to handle
            context: Optional context about where the error occurred
        
        Returns:
            Dictionary with error information for the client
        """
        error_code = AgentErrorHandler.classify_exception(exception)
        
        # Log the error with full details
        logger.error(
            f"Agent execution error: {error_code.value}",
            exc_info=True,
            extra={
                "error_code": error_code.value,
                "context": context,
                "exception_type": type(exception).__name__,
            }
        )
        
        # Get user-friendly error
        user_error = AgentErrorHandler.get_user_friendly_error(
            error_code,
            details=str(exception) if logger.isEnabledFor(logging.DEBUG) else None,
        )
        
        return {
            "type": "error",
            "data": {
                "error": {
                    "code": user_error.code.value,
                    "message": user_error.message,
                    "guidance": user_error.guidance,
                    "details": user_error.details,
                    "retryable": user_error.retryable,
                }
            }
        }
    
    @staticmethod
    def create_timeout_error() -> Dict[str, Any]:
        """Create a timeout error response."""
        user_error = AgentErrorHandler.get_user_friendly_error(ErrorCode.TASK_TIMEOUT)
        return {
            "type": "error",
            "data": {
                "error": {
                    "code": user_error.code.value,
                    "message": user_error.message,
                    "guidance": user_error.guidance,
                    "retryable": user_error.retryable,
                }
            }
        }
    
    @staticmethod
    def create_cancellation_error() -> Dict[str, Any]:
        """Create a cancellation error response."""
        user_error = AgentErrorHandler.get_user_friendly_error(ErrorCode.TASK_CANCELLED)
        return {
            "type": "error",
            "data": {
                "error": {
                    "code": user_error.code.value,
                    "message": user_error.message,
                    "guidance": user_error.guidance,
                    "retryable": user_error.retryable,
                }
            }
        }
