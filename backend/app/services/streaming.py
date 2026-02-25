"""Streaming service for handling agent events and WebSocket communication."""

import logging
import asyncio
from typing import AsyncGenerator, Dict, Any, Optional, Callable
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class StreamEventType(str, Enum):
    """Types of streaming events sent to the client."""
    THINKING = "thinking"
    STEP = "step"
    TEXT = "text"
    TOOL_USE = "tool_use"
    TOOL_RESULT = "tool_result"
    FILE = "file"
    ERROR = "error"
    COMPLETE = "complete"
    CREDENTIAL_REQUEST = "credential_request"
    RECONNECT = "reconnect"
    # Browser events
    BROWSER_SESSION_STARTED = "browser_session_started"
    BROWSER_ACTION = "browser_action"
    BROWSER_SCREENSHOT = "browser_screenshot"
    BROWSER_SESSION_ENDED = "browser_session_ended"
    BROWSER_FALLBACK_MODE = "browser_fallback_mode"
    BROWSER_PERMISSION_ERROR = "browser_permission_error"
    AGENT_REASONING = "agent_reasoning"
    # Task planning events
    PLAN_CREATED = "plan_created"
    SUBTASK_STARTED = "subtask_started"
    SUBTASK_COMPLETED = "subtask_completed"


@dataclass
class StreamEvent:
    """Represents a streaming event to be sent to the client."""
    type: StreamEventType
    data: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "type": self.type.value,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class DeliverableFile:
    """Represents a file/deliverable created by the agent."""
    id: str
    name: str
    type: str  # 'image', 'video', 'document', 'webpage'
    url: str
    preview_url: Optional[str] = None
    size: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "url": self.url,
            "preview_url": self.preview_url,
            "size": self.size,
        }


class StreamingEventHandler:
    """
    Handles streaming events from the Strands Agent and converts them
    to WebSocket events for the client.
    
    Ensures first response within 2 seconds by sending immediate acknowledgment.
    """
    
    def __init__(
        self,
        send_callback: Callable[[Dict[str, Any]], Any],
        task_id: str,
        conversation_id: str,
    ):
        """
        Initialize the streaming event handler.
        
        Args:
            send_callback: Async function to send events to the client
            task_id: The current task ID
            conversation_id: The conversation ID
        """
        self.send_callback = send_callback
        self.task_id = task_id
        self.conversation_id = conversation_id
        self.start_time = datetime.utcnow()
        self.first_response_sent = False
        self.accumulated_text = []
        self.current_step = None
        self.files_created = []
        self.execution_events = []  # Store events for persistence
    
    async def ensure_first_response(self) -> None:
        """
        Ensure first response is sent within 2 seconds.
        Called at the start of processing.
        """
        if not self.first_response_sent:
            await self.send_event(StreamEvent(
                type=StreamEventType.THINKING,
                data={"content": "Processing your request..."}
            ))
            self.first_response_sent = True
    
    async def send_event(self, event: StreamEvent) -> None:
        """Send an event to the client and store for persistence."""
        try:
            await self.send_callback(event.to_dict())
            self.first_response_sent = True
            # Store event for persistence (exclude large data like screenshots)
            if event.type not in [StreamEventType.BROWSER_SCREENSHOT]:
                self.execution_events.append(event.to_dict())
        except Exception as e:
            logger.error(f"Failed to send event: {e}")
    
    async def handle_thinking(self, content: str) -> None:
        """Handle thinking/reasoning event from agent."""
        await self.send_event(StreamEvent(
            type=StreamEventType.THINKING,
            data={"content": content}
        ))
    
    async def handle_step(self, step_name: str, content: Optional[str] = None) -> None:
        """Handle execution step event."""
        self.current_step = step_name
        await self.send_event(StreamEvent(
            type=StreamEventType.STEP,
            data={
                "step_name": step_name,
                "content": content or f"Executing: {step_name}",
            }
        ))
    
    async def handle_text(self, content: str) -> None:
        """Handle text content from agent."""
        self.accumulated_text.append(content)
        await self.send_event(StreamEvent(
            type=StreamEventType.TEXT,
            data={"content": content}
        ))
    
    async def handle_tool_use(
        self,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_use_id: str,
    ) -> None:
        """Handle tool invocation event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.TOOL_USE,
            data={
                "tool_name": tool_name,
                "tool_input": tool_input,
                "tool_use_id": tool_use_id,
            }
        ))
    
    async def handle_tool_result(
        self,
        tool_use_id: str,
        status: str,
        content: Any,
    ) -> None:
        """Handle tool execution result."""
        await self.send_event(StreamEvent(
            type=StreamEventType.TOOL_RESULT,
            data={
                "tool_use_id": tool_use_id,
                "status": status,
                "content": content,
            }
        ))
    
    async def handle_file(self, file: DeliverableFile) -> None:
        """Handle file/deliverable creation."""
        self.files_created.append(file)
        await self.send_event(StreamEvent(
            type=StreamEventType.FILE,
            data={"file": file.to_dict()}
        ))
    
    async def handle_error(
        self,
        code: str,
        message: str,
        details: Optional[str] = None,
    ) -> None:
        """Handle error event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.ERROR,
            data={
                "error": {
                    "code": code,
                    "message": message,
                    "details": details,
                }
            }
        ))
    
    async def handle_complete(self, stopped: bool = False) -> None:
        """Handle task completion."""
        await self.send_event(StreamEvent(
            type=StreamEventType.COMPLETE,
            data={
                "stopped": stopped,
                "duration_ms": int((datetime.utcnow() - self.start_time).total_seconds() * 1000),
                "files_count": len(self.files_created),
            }
        ))
    
    async def handle_credential_request(
        self,
        credential_type: str,
        prompt: str,
    ) -> None:
        """Handle credential request from browser tool."""
        await self.send_event(StreamEvent(
            type=StreamEventType.CREDENTIAL_REQUEST,
            data={
                "credential_type": credential_type,
                "credential_prompt": prompt,
            }
        ))
    
    async def handle_browser_session_started(
        self,
        session_id: str,
        live_view_url: Optional[str] = None,
        viewer_url: Optional[str] = None,
        dcv_stream_url: Optional[str] = None,
        mode: str = "agentcore",
        message: Optional[str] = None,
    ) -> None:
        """Handle browser session started event.

        Args:
            session_id: Browser session identifier
            live_view_url: DCV presigned URL (legacy field name, kept for compatibility)
            viewer_url: Local viewer server URL for iframe embedding (dev only)
            dcv_stream_url: DCV presigned URL for direct SDK integration (Requirements 4.3, 4.4)
            mode: Browser mode ('agentcore' or 'fallback')
            message: Optional status message
        """
        # Use dcv_stream_url if provided, otherwise fall back to live_view_url
        effective_dcv_url = dcv_stream_url or live_view_url

        logger.info(f"📤 StreamingHandler: Sending browser_session_started to frontend")
        logger.info(f"📤   session_id={session_id}")
        logger.info(f"📤   dcv_stream_url={effective_dcv_url[:80] if effective_dcv_url else None}...")
        logger.info(f"📤   viewer_url={viewer_url}")

        await self.send_event(StreamEvent(
            type=StreamEventType.BROWSER_SESSION_STARTED,
            data={
                "session_id": session_id,
                "live_view_url": effective_dcv_url,  # Legacy field for backward compatibility
                "dcv_stream_url": effective_dcv_url,  # New field per Requirements 4.3, 4.4
                "viewer_url": viewer_url,  # Local viewer server URL for iframe embedding
                "mode": mode,
                "message": message,
            }
        ))
    
    async def handle_browser_action(
        self,
        action: str,
        status: str,
        url: Optional[str] = None,
        selector: Optional[str] = None,
        title: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        """Handle browser action event."""
        data = {
            "action": action,
            "status": status,
        }
        if url:
            data["url"] = url
        if selector:
            data["selector"] = selector
        if title:
            data["title"] = title
        if error:
            data["error"] = error
        
        await self.send_event(StreamEvent(
            type=StreamEventType.BROWSER_ACTION,
            data=data
        ))
    
    async def handle_browser_screenshot(
        self,
        screenshot: str,
        url: Optional[str] = None,
        title: Optional[str] = None,
    ) -> None:
        """Handle browser screenshot event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.BROWSER_SCREENSHOT,
            data={
                "screenshot": screenshot,
                "url": url,
                "title": title,
            }
        ))
    
    async def handle_browser_session_ended(
        self,
        session_id: str,
        reason: str = "completed",
    ) -> None:
        """Handle browser session ended event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.BROWSER_SESSION_ENDED,
            data={
                "session_id": session_id,
                "reason": reason,
            }
        ))
    
    async def handle_browser_fallback_mode(
        self,
        message: str = "Using fallback browser mode",
    ) -> None:
        """Handle browser fallback mode event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.BROWSER_FALLBACK_MODE,
            data={
                "mode": "fallback",
                "message": message,
            }
        ))
    
    async def handle_browser_permission_error(
        self,
        error: str,
        message: str = "IAM permissions insufficient for AgentCore Browser",
        documentation: str = "See backend/app/agent/IAM_PERMISSIONS.md for required permissions.",
    ) -> None:
        """Handle browser IAM permission error event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.BROWSER_PERMISSION_ERROR,
            data={
                "error": error,
                "message": message,
                "documentation": documentation,
            }
        ))
    
    async def handle_agent_reasoning(
        self,
        text: str,
    ) -> None:
        """Handle agent reasoning event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.AGENT_REASONING,
            data={
                "text": text,
            }
        ))

    async def handle_plan_created(
        self,
        plan_id: str,
        subtasks: list,
        levels: int,
        total_estimated_duration: int,
    ) -> None:
        """Handle task plan created event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.PLAN_CREATED,
            data={
                "plan_id": plan_id,
                "subtasks": subtasks,
                "levels": levels,
                "total_estimated_duration": total_estimated_duration,
            }
        ))

    async def handle_subtask_started(
        self,
        subtask_id: str,
        description: str,
        tool: str,
    ) -> None:
        """Handle subtask started event."""
        await self.send_event(StreamEvent(
            type=StreamEventType.SUBTASK_STARTED,
            data={
                "subtask_id": subtask_id,
                "description": description,
                "tool": tool,
            }
        ))

    async def handle_subtask_completed(
        self,
        subtask_id: str,
        status: str,
        duration: Optional[float] = None,
        verification_score: Optional[float] = None,
        result: Optional[Any] = None,
        error: Optional[str] = None,
    ) -> None:
        """Handle subtask completed event."""
        data = {
            "subtask_id": subtask_id,
            "status": status,
        }
        if duration is not None:
            data["duration"] = duration
        if verification_score is not None:
            data["verification_score"] = verification_score
        if result is not None:
            data["result"] = result
        if error is not None:
            data["error"] = error

        await self.send_event(StreamEvent(
            type=StreamEventType.SUBTASK_COMPLETED,
            data=data
        ))

    def get_accumulated_text(self) -> str:
        """Get all accumulated text content."""
        return "".join(self.accumulated_text)
    
    def get_files_created(self) -> list:
        """Get list of files created during execution."""
        return self.files_created
    
    def get_execution_metadata(self) -> dict:
        """Get execution metadata for persistence."""
        return {
            "events": self.execution_events,
            "files": [f.to_dict() for f in self.files_created],
            "duration_ms": int((datetime.utcnow() - self.start_time).total_seconds() * 1000),
        }


class AgentEventProcessor:
    """
    Processes events from the Strands Agent and routes them
    to the appropriate handler methods.
    """
    
    def __init__(self, handler: StreamingEventHandler):
        self.handler = handler
    
    async def process_event(self, event: Dict[str, Any]) -> None:
        """
        Process a single event from the Strands Agent.
        
        Args:
            event: The event dictionary from the agent
        """
        if not event:
            return
        
        # Handle different event types from Strands
        if "reasoning" in event:
            await self.handler.handle_thinking(event.get("reasoning", ""))
        
        elif "data" in event and isinstance(event.get("data"), str):
            await self.handler.handle_text(event.get("data", ""))
        
        elif "tool_use" in event:
            tool_use = event["tool_use"]
            await self.handler.handle_tool_use(
                tool_name=tool_use.get("name", ""),
                tool_input=tool_use.get("input", {}),
                tool_use_id=tool_use.get("toolUseId", ""),
            )
        
        elif "tool_result" in event:
            tool_result = event["tool_result"]
            await self.handler.handle_tool_result(
                tool_use_id=tool_result.get("toolUseId", ""),
                status=tool_result.get("status", ""),
                content=tool_result.get("content", []),
            )
        
        elif "tool_stream_event" in event:
            stream_event = event["tool_stream_event"]
            tool_name = stream_event.get("tool_use", {}).get("name", "")
            content = stream_event.get("data", "")
            await self.handler.handle_step(tool_name, content)
        
        elif "message" in event:
            message = event["message"]
            content = message.get("content", [])
            if content and isinstance(content, list):
                for item in content:
                    if "text" in item:
                        await self.handler.handle_text(item["text"])
        
        elif "file" in event:
            file_data = event["file"]
            file = DeliverableFile(
                id=file_data.get("id", ""),
                name=file_data.get("name", ""),
                type=file_data.get("type", "document"),
                url=file_data.get("url", ""),
                preview_url=file_data.get("preview_url"),
                size=file_data.get("size", 0),
            )
            await self.handler.handle_file(file)
        
        elif "credential_request" in event:
            cred_request = event["credential_request"]
            await self.handler.handle_credential_request(
                credential_type=cred_request.get("type", "password"),
                prompt=cred_request.get("prompt", "Please enter credentials"),
            )
        
        elif "error" in event:
            error = event["error"]
            await self.handler.handle_error(
                code=error.get("code", "UNKNOWN_ERROR"),
                message=error.get("message", "An unknown error occurred"),
                details=error.get("details"),
            )
    
    async def process_agent_event(self, agent_event) -> None:
        """
        Process an AgentEvent from the ZmeadAgent.
        
        Args:
            agent_event: The AgentEvent object from the agent
        """
        event_type = agent_event.type
        data = agent_event.data
        
        if event_type == "thinking":
            await self.handler.handle_thinking(data.get("content", ""))
        
        elif event_type == "step":
            await self.handler.handle_step(
                data.get("step_name", ""),
                data.get("content"),
            )
        
        elif event_type == "text":
            await self.handler.handle_text(data.get("content", ""))
        
        elif event_type == "tool_use":
            await self.handler.handle_tool_use(
                tool_name=data.get("tool_name", ""),
                tool_input=data.get("tool_input", {}),
                tool_use_id=data.get("tool_use_id", ""),
            )
        
        elif event_type == "tool_result":
            await self.handler.handle_tool_result(
                tool_use_id=data.get("tool_use_id", ""),
                status=data.get("status", ""),
                content=data.get("content", []),
            )
        
        elif event_type == "file":
            file_data = data.get("file", {})
            if file_data:
                file = DeliverableFile(
                    id=file_data.get("id", ""),
                    name=file_data.get("name", ""),
                    type=file_data.get("type", "document"),
                    url=file_data.get("url", ""),
                    preview_url=file_data.get("preview_url"),
                    size=file_data.get("size", 0),
                )
                await self.handler.handle_file(file)
        
        elif event_type == "error":
            error = data.get("error", {})
            await self.handler.handle_error(
                code=error.get("code", "EXECUTION_ERROR"),
                message=error.get("message", "An error occurred"),
                details=error.get("details"),
            )
        
        elif event_type == "credential_request":
            await self.handler.handle_credential_request(
                credential_type=data.get("credential_type", "password"),
                prompt=data.get("credential_prompt", "Please enter credentials"),
            )
        
        elif event_type == "complete":
            await self.handler.handle_complete(stopped=data.get("stopped", False))
        
        # Browser events
        elif event_type == "browser_session_started":
            await self.handler.handle_browser_session_started(
                session_id=data.get("session_id", ""),
                live_view_url=data.get("live_view_url"),
                dcv_stream_url=data.get("dcv_stream_url"),
                viewer_url=data.get("viewer_url"),  # Local viewer server URL for iframe
                mode=data.get("mode", "agentcore"),
                message=data.get("message"),
            )
        
        elif event_type == "browser_action":
            await self.handler.handle_browser_action(
                action=data.get("action", ""),
                status=data.get("status", ""),
                url=data.get("url"),
                selector=data.get("selector"),
                title=data.get("title"),
                error=data.get("error"),
            )
        
        elif event_type == "browser_screenshot":
            await self.handler.handle_browser_screenshot(
                screenshot=data.get("screenshot", ""),
                url=data.get("url"),
                title=data.get("title"),
            )
        
        elif event_type == "browser_session_ended":
            await self.handler.handle_browser_session_ended(
                session_id=data.get("session_id", ""),
                reason=data.get("reason", "completed"),
            )
        
        elif event_type == "browser_fallback_mode":
            await self.handler.handle_browser_fallback_mode(
                message=data.get("message", "Using fallback browser mode"),
            )
        
        elif event_type == "browser_permission_error":
            await self.handler.handle_browser_permission_error(
                error=data.get("error", ""),
                message=data.get("message", "IAM permissions insufficient for AgentCore Browser"),
                documentation=data.get("documentation", "See backend/app/agent/IAM_PERMISSIONS.md for required permissions."),
            )
        
        elif event_type == "agent_reasoning":
            await self.handler.handle_agent_reasoning(
                text=data.get("text", ""),
            )

        # Task planning events
        elif event_type == "plan_created":
            await self.handler.handle_plan_created(
                plan_id=data.get("plan_id", ""),
                subtasks=data.get("subtasks", []),
                levels=data.get("levels", 1),
                total_estimated_duration=data.get("total_estimated_duration", 0),
            )

        elif event_type == "subtask_started":
            await self.handler.handle_subtask_started(
                subtask_id=data.get("subtask_id", ""),
                description=data.get("description", ""),
                tool=data.get("tool", ""),
            )

        elif event_type == "subtask_completed":
            await self.handler.handle_subtask_completed(
                subtask_id=data.get("subtask_id", ""),
                status=data.get("status", ""),
                duration=data.get("duration"),
                verification_score=data.get("verification_score"),
                result=data.get("result"),
                error=data.get("error"),
            )


async def create_timeout_task(
    timeout_seconds: int,
    on_timeout: Callable[[], Any],
) -> asyncio.Task:
    """
    Create a timeout task that calls the callback after the specified duration.
    
    Args:
        timeout_seconds: Timeout duration in seconds
        on_timeout: Callback to call when timeout occurs
    
    Returns:
        The asyncio Task object
    """
    async def timeout_handler():
        await asyncio.sleep(timeout_seconds)
        await on_timeout()
    
    return asyncio.create_task(timeout_handler())
