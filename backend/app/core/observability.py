"""
Observability - Structured logging and distributed tracing.

Provides comprehensive observability with structured logging, trace ID
propagation, span tracking, and operation timing for full request lifecycle.
"""

import logging
import time
import uuid
import json
from typing import Optional, Dict, Any, List
from datetime import datetime
from contextvars import ContextVar
from functools import wraps

# Context variables for trace propagation
trace_id_var: ContextVar[Optional[str]] = ContextVar('trace_id', default=None)
span_id_var: ContextVar[Optional[str]] = ContextVar('span_id', default=None)
parent_span_id_var: ContextVar[Optional[str]] = ContextVar('parent_span_id', default=None)

logger = logging.getLogger(__name__)


class TraceContext:
    """
    Context manager for distributed tracing spans.

    Automatically logs operation start/completion with timing and provides
    nested span support through context variables.
    """

    def __init__(
        self,
        operation: str,
        logger: logging.Logger,
        trace_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        **context,
    ):
        """
        Initialize trace context.

        Args:
            operation: Operation name (e.g., "execute_plan", "call_llm")
            logger: Logger instance
            trace_id: Optional trace ID (auto-generated if not provided)
            parent_span_id: Optional parent span ID for nested spans
            **context: Additional context fields
        """
        self.operation = operation
        self.logger = logger
        self.context = context
        self.start_time = None
        self.span_id = str(uuid.uuid4())[:8]

        # Use provided trace_id or get from context or generate new
        self.trace_id = trace_id or trace_id_var.get() or str(uuid.uuid4())[:16]
        self.parent_span_id = parent_span_id or parent_span_id_var.get()

    def __enter__(self):
        """Start the span."""
        self.start_time = time.time()

        # Set context variables
        self.trace_id_token = trace_id_var.set(self.trace_id)
        self.span_id_token = span_id_var.set(self.span_id)
        if self.parent_span_id:
            self.parent_span_token = parent_span_id_var.set(self.span_id)

        # Log span start
        self._log(
            "span_started",
            level=logging.INFO,
            **self.context
        )

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Complete the span."""
        duration = time.time() - self.start_time if self.start_time else 0

        # Log span completion
        self._log(
            "span_completed",
            level=logging.INFO if exc_type is None else logging.ERROR,
            duration_seconds=duration,
            success=exc_type is None,
            error_type=exc_type.__name__ if exc_type else None,
            error_message=str(exc_val) if exc_val else None,
            **self.context
        )

        # Reset context variables
        trace_id_var.reset(self.trace_id_token)
        span_id_var.reset(self.span_id_token)
        if hasattr(self, 'parent_span_token'):
            parent_span_id_var.reset(self.parent_span_token)

    def _log(self, event: str, level: int = logging.INFO, **fields):
        """
        Log structured event.

        Args:
            event: Event name
            level: Log level
            **fields: Additional fields
        """
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "event": event,
            "operation": self.operation,
            "trace_id": self.trace_id,
            "span_id": self.span_id,
        }

        if self.parent_span_id:
            log_data["parent_span_id"] = self.parent_span_id

        log_data.update(fields)

        self.logger.log(level, json.dumps(log_data))

    def add_context(self, **fields):
        """Add additional context fields to the span."""
        self.context.update(fields)


class StructuredLogger:
    """
    Structured logger with automatic trace context injection.

    Provides JSON-formatted logging with trace IDs and span IDs
    automatically included from context variables.
    """

    def __init__(self, name: str):
        """
        Initialize structured logger.

        Args:
            name: Logger name (usually __name__)
        """
        self.logger = logging.getLogger(name)

    def _enrich_fields(self, **fields) -> Dict[str, Any]:
        """
        Enrich log fields with trace context.

        Args:
            **fields: User-provided fields

        Returns:
            Enriched fields dict
        """
        enriched = {
            "timestamp": datetime.utcnow().isoformat(),
        }

        # Add trace context if available
        trace_id = trace_id_var.get()
        if trace_id:
            enriched["trace_id"] = trace_id

        span_id = span_id_var.get()
        if span_id:
            enriched["span_id"] = span_id

        parent_span_id = parent_span_id_var.get()
        if parent_span_id:
            enriched["parent_span_id"] = parent_span_id

        enriched.update(fields)
        return enriched

    def info(self, message: str, **fields):
        """Log info level message."""
        enriched = self._enrich_fields(message=message, level="INFO", **fields)
        self.logger.info(json.dumps(enriched))

    def warning(self, message: str, **fields):
        """Log warning level message."""
        enriched = self._enrich_fields(message=message, level="WARNING", **fields)
        self.logger.warning(json.dumps(enriched))

    def error(self, message: str, **fields):
        """Log error level message."""
        enriched = self._enrich_fields(message=message, level="ERROR", **fields)
        self.logger.error(json.dumps(enriched))

    def debug(self, message: str, **fields):
        """Log debug level message."""
        enriched = self._enrich_fields(message=message, level="DEBUG", **fields)
        self.logger.debug(json.dumps(enriched))

    def trace(self, operation: str, **context) -> TraceContext:
        """
        Create a trace context for an operation.

        Args:
            operation: Operation name
            **context: Additional context fields

        Returns:
            TraceContext instance
        """
        return TraceContext(operation, self.logger, **context)


def traced(operation: Optional[str] = None):
    """
    Decorator for automatic tracing of async functions.

    Args:
        operation: Optional operation name (defaults to function name)

    Example:
        @traced("process_message")
        async def process_message(content: str):
            return result
    """
    def decorator(func):
        op_name = operation or func.__name__

        @wraps(func)
        async def wrapper(*args, **kwargs):
            logger = StructuredLogger(func.__module__)

            with logger.trace(op_name, function=func.__name__):
                return await func(*args, **kwargs)

        return wrapper
    return decorator


class OperationTimer:
    """
    Timer for measuring operation durations.

    Supports both context manager and manual start/stop usage.
    """

    def __init__(self, operation: str):
        """
        Initialize operation timer.

        Args:
            operation: Operation name
        """
        self.operation = operation
        self.start_time = None
        self.end_time = None
        self.duration = None

    def __enter__(self):
        """Start timing."""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Stop timing."""
        self.stop()

    def start(self):
        """Start the timer."""
        self.start_time = time.time()

    def stop(self) -> float:
        """
        Stop the timer.

        Returns:
            Duration in seconds
        """
        self.end_time = time.time()
        self.duration = self.end_time - self.start_time
        return self.duration

    def get_duration(self) -> Optional[float]:
        """Get duration in seconds."""
        return self.duration


class RequestLogger:
    """
    Logger for HTTP requests with automatic trace ID generation.

    Useful for API endpoint logging.
    """

    def __init__(self):
        """Initialize request logger."""
        self.logger = StructuredLogger(__name__)

    def log_request(
        self,
        method: str,
        path: str,
        user_id: Optional[str] = None,
        **fields,
    ):
        """
        Log incoming request.

        Args:
            method: HTTP method
            path: Request path
            user_id: Optional user ID
            **fields: Additional fields
        """
        # Generate new trace ID for request
        trace_id = str(uuid.uuid4())[:16]
        trace_id_var.set(trace_id)

        self.logger.info(
            "request_received",
            method=method,
            path=path,
            user_id=user_id,
            **fields
        )

        return trace_id

    def log_response(
        self,
        method: str,
        path: str,
        status_code: int,
        duration: float,
        **fields,
    ):
        """
        Log outgoing response.

        Args:
            method: HTTP method
            path: Request path
            status_code: HTTP status code
            duration: Request duration in seconds
            **fields: Additional fields
        """
        self.logger.info(
            "request_completed",
            method=method,
            path=path,
            status_code=status_code,
            duration_seconds=duration,
            **fields
        )


class ErrorLogger:
    """
    Specialized logger for error tracking.

    Captures error context including stack traces and user impact.
    """

    def __init__(self):
        """Initialize error logger."""
        self.logger = StructuredLogger(__name__)

    def log_error(
        self,
        error: Exception,
        context: str,
        severity: str = "ERROR",
        user_impact: Optional[str] = None,
        **fields,
    ):
        """
        Log error with context.

        Args:
            error: Exception instance
            context: Error context description
            severity: Severity level (ERROR, CRITICAL, WARNING)
            user_impact: Description of user impact
            **fields: Additional fields
        """
        import traceback

        self.logger.error(
            "error_occurred",
            error_type=type(error).__name__,
            error_message=str(error),
            error_context=context,
            severity=severity,
            user_impact=user_impact,
            stack_trace=traceback.format_exc(),
            **fields
        )


class PerformanceLogger:
    """
    Logger for performance metrics.

    Tracks operation durations and performance patterns.
    """

    def __init__(self):
        """Initialize performance logger."""
        self.logger = StructuredLogger(__name__)

    def log_performance(
        self,
        operation: str,
        duration: float,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        Log performance metric.

        Args:
            operation: Operation name
            duration: Duration in seconds
            metadata: Optional metadata
        """
        fields = {
            "operation": operation,
            "duration_seconds": duration,
            "duration_ms": int(duration * 1000),
        }

        if metadata:
            fields.update(metadata)

        self.logger.info("performance_metric", **fields)


# Global instances
request_logger = RequestLogger()
error_logger = ErrorLogger()
performance_logger = PerformanceLogger()


def get_current_trace_id() -> Optional[str]:
    """Get current trace ID from context."""
    return trace_id_var.get()


def set_trace_id(trace_id: str):
    """Set trace ID in context."""
    trace_id_var.set(trace_id)


def get_current_span_id() -> Optional[str]:
    """Get current span ID from context."""
    return span_id_var.get()
