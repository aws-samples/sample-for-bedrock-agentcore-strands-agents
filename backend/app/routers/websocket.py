"""WebSocket router for real-time chat streaming."""

import json
import logging
import asyncio
import time
from typing import Optional, Dict, Any
from uuid import uuid4
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query, status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.redis import (
    get_redis,
    get_session_storage,
    get_task_storage,
    get_ws_storage,
    SessionStorage,
    TaskStatusStorage,
    WebSocketConnectionStorage,
)
from app.services.auth import AuthService
from app.services.conversation import ConversationService
from app.services.streaming import (
    StreamingEventHandler,
    AgentEventProcessor,
    StreamEventType,
    StreamEvent,
)
from app.services.error_handling import AgentErrorHandler, ErrorCode
from app.models.conversation import TaskStatus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["websocket"])


class ConnectionManager:
    """Manages WebSocket connections and message broadcasting."""
    
    def __init__(self):
        # In-memory connection storage: {connection_id: WebSocket}
        self.active_connections: Dict[str, WebSocket] = {}
        # Mapping: {conversation_id: set of connection_ids}
        self.conversation_connections: Dict[str, set] = {}
        # Mapping: {connection_id: (user_id, conversation_id)}
        self.connection_info: Dict[str, tuple] = {}
    
    async def connect(
        self,
        websocket: WebSocket,
        connection_id: str,
        user_id: str,
        conversation_id: str,
        ws_storage: WebSocketConnectionStorage,
    ) -> None:
        """Accept and register a new WebSocket connection.
        
        Enforces single-connection-per-conversation: if an older connection
        exists for the same conversation, it is silently evicted so that
        broadcast_to_conversation never sends duplicate events.
        """
        await websocket.accept()
        
        # Evict stale connections for the same conversation to prevent
        # duplicate event delivery (e.g. after browser reconnect).
        if conversation_id in self.conversation_connections:
            stale_ids = list(self.conversation_connections[conversation_id])
            for stale_id in stale_ids:
                if stale_id != connection_id:
                    logger.info(f"Evicting stale connection {stale_id} for conversation {conversation_id}")
                    stale_ws = self.active_connections.pop(stale_id, None)
                    self.connection_info.pop(stale_id, None)
                    self.conversation_connections[conversation_id].discard(stale_id)
                    if stale_ws:
                        try:
                            await stale_ws.close(code=1000, reason="replaced")
                        except Exception:
                            pass
        
        self.active_connections[connection_id] = websocket
        self.connection_info[connection_id] = (user_id, conversation_id)
        
        if conversation_id not in self.conversation_connections:
            self.conversation_connections[conversation_id] = set()
        self.conversation_connections[conversation_id].add(connection_id)
        
        # Store in Redis for distributed tracking
        await ws_storage.add_connection(user_id, connection_id)
        
        logger.info(f"WebSocket connected: {connection_id} for conversation {conversation_id}")
    
    async def disconnect(
        self,
        connection_id: str,
        ws_storage: WebSocketConnectionStorage,
    ) -> None:
        """Remove a WebSocket connection."""
        if connection_id in self.active_connections:
            del self.active_connections[connection_id]
        
        if connection_id in self.connection_info:
            user_id, conversation_id = self.connection_info[connection_id]
            del self.connection_info[connection_id]
            
            # Remove from conversation connections
            if conversation_id in self.conversation_connections:
                self.conversation_connections[conversation_id].discard(connection_id)
                if not self.conversation_connections[conversation_id]:
                    del self.conversation_connections[conversation_id]
            
            # Remove from Redis
            await ws_storage.remove_connection(user_id, connection_id)
        
        logger.info(f"WebSocket disconnected: {connection_id}")
    
    async def send_event(self, connection_id: str, event: Dict[str, Any]) -> bool:
        """Send an event to a specific connection."""
        if connection_id not in self.active_connections:
            return False

        websocket = self.active_connections[connection_id]
        try:
            # Check if WebSocket is still open before sending
            try:
                client_state = websocket.client_state.name
            except Exception:
                # If we can't get the state, assume disconnected
                await self._remove_connection_sync(connection_id)
                return False

            if client_state != "CONNECTED":
                logger.debug(f"WebSocket {connection_id} is not connected (state: {client_state}), skipping send")
                # Remove from active connections
                await self._remove_connection_sync(connection_id)
                return False

            await websocket.send_json(event)
            return True
        except RuntimeError as e:
            # Handle "WebSocket is not connected" or "Cannot call send once a close message has been sent"
            # This is common during shutdown, only log at debug level
            error_msg = str(e)
            if "close message has been sent" in error_msg or "not connected" in error_msg.lower() or "handler is closed" in error_msg.lower():
                logger.debug(f"WebSocket {connection_id} already closed: {e}")
            else:
                logger.warning(f"Failed to send event to {connection_id}: {e}")
            # Remove from active connections
            await self._remove_connection_sync(connection_id)
            return False
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError) as e:
            # Connection errors - log at debug level as these are expected when clients disconnect
            logger.debug(f"WebSocket {connection_id} connection broken: {e}")
            await self._remove_connection_sync(connection_id)
            return False
        except Exception as e:
            # Unexpected errors should still be logged
            error_msg = str(e)
            # Don't log expected transport/connection errors
            if "transport" in error_msg.lower() or "closed" in error_msg.lower():
                logger.debug(f"WebSocket {connection_id} transport error: {e}")
            else:
                logger.error(f"Unexpected error sending to {connection_id}: {e}")
            await self._remove_connection_sync(connection_id)
            return False

    async def _remove_connection_sync(self, connection_id: str) -> None:
        """Remove a connection from active connections (synchronous helper)."""
        if connection_id in self.active_connections:
            del self.active_connections[connection_id]

        if connection_id in self.connection_info:
            user_id, conversation_id = self.connection_info[connection_id]
            del self.connection_info[connection_id]

            # Remove from conversation connections
            if conversation_id in self.conversation_connections:
                self.conversation_connections[conversation_id].discard(connection_id)
                if not self.conversation_connections[conversation_id]:
                    del self.conversation_connections[conversation_id]
    
    async def broadcast_to_conversation(
        self,
        conversation_id: str,
        event: Dict[str, Any],
    ) -> None:
        """Broadcast an event to all connections for a conversation."""
        if conversation_id in self.conversation_connections:
            # Use copy() to avoid modification during iteration
            connection_ids = list(self.conversation_connections[conversation_id])
            failed_connections = []

            for connection_id in connection_ids:
                success = await self.send_event(connection_id, event)
                if not success:
                    failed_connections.append(connection_id)

            if failed_connections:
                # Only log at debug level - failed sends during shutdown are normal
                logger.debug(f"Failed to send to {len(failed_connections)} connections in conversation {conversation_id}")
    
    def get_websocket(self, connection_id: str) -> Optional[WebSocket]:
        """Get WebSocket by connection ID."""
        return self.active_connections.get(connection_id)


# Global connection manager instance
manager = ConnectionManager()


async def authenticate_websocket(
    token: str,
    db: AsyncSession,
    session_storage: SessionStorage,
) -> Optional[Dict[str, Any]]:
    """Authenticate a WebSocket connection using the provided token."""
    if not token:
        return None
    
    auth_service = AuthService(db, session_storage)
    session_info = await auth_service.validate_session(token)
    
    if session_info is None:
        return None
    
    user = await auth_service.get_user_by_id(session_info["user_id"])
    if user is None:
        return None
    
    return {
        "user_id": user.id,
        "email": user.email,
        "session_id": session_info["session_id"],
    }


async def verify_conversation_access(
    conversation_id: str,
    user_id: str,
    db: AsyncSession,
) -> bool:
    """Verify that the user has access to the conversation, or create it if new."""
    service = ConversationService(db)
    conversation = await service.get_conversation(conversation_id, user_id)
    
    if conversation is not None:
        return True
    
    # If conversation doesn't exist, create it (for new conversations)
    # This handles the case where frontend navigates to a new conversation URL
    try:
        from app.models.conversation import Conversation, ConversationStatus
        new_conversation = Conversation(
            id=conversation_id,
            user_id=user_id,
            title="New Conversation",
            status=ConversationStatus.ACTIVE,
        )
        db.add(new_conversation)
        await db.commit()
        logger.info(f"Created new conversation {conversation_id} for user {user_id}")
        return True
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to create conversation {conversation_id}: {e}")
        return False


@router.websocket("/chat/{conversation_id}")
async def websocket_chat_endpoint(
    websocket: WebSocket,
    conversation_id: str,
    token: str = Query(...),
):
    """
    WebSocket endpoint for real-time chat streaming.
    
    Handles message types:
    - message: Send a new message to the agent
    - stop: Stop the current task execution
    - credential_input: Provide credentials for browser authentication
    
    Streams events:
    - thinking: Agent is reasoning
    - step: Execution step update
    - text: Text content from agent
    - tool_use: Tool being invoked
    - tool_result: Tool execution result
    - file: File/deliverable created
    - error: Error occurred
    - complete: Task completed
    - credential_request: Browser needs credentials
    """
    # Get dependencies manually for WebSocket
    db = None
    connection_id = str(uuid4())
    ws_storage = None
    connected = False
    
    try:
        # Get Redis storage instances
        session_storage = await get_session_storage()
        task_storage = await get_task_storage()
        ws_storage = await get_ws_storage()

        # Create a temporary database session for authentication and setup
        # We'll close it after setup to avoid holding connections long-term
        from app.core.database import async_session_maker
        async with async_session_maker() as temp_db:
            # Authenticate the connection
            auth_info = await authenticate_websocket(token, temp_db, session_storage)
            if auth_info is None:
                # Need to accept before closing with error
                await websocket.accept()
                await websocket.close(code=http_status.WS_1008_POLICY_VIOLATION)
                return

            user_id = auth_info["user_id"]

            # Verify conversation access
            has_access = await verify_conversation_access(conversation_id, user_id, temp_db)
            if not has_access:
                # Need to accept before closing with error
                await websocket.accept()
                await websocket.close(code=http_status.WS_1008_POLICY_VIOLATION)
                return

            # Check for ongoing task and send status
            conversation_service = ConversationService(temp_db)
            conversation = await conversation_service.get_conversation(conversation_id, user_id)
            initial_task_info = None
            if conversation and conversation.task_id:
                task_status = await task_storage.get(conversation.task_id)
                if task_status:
                    initial_task_info = (conversation.task_id, task_status)

        # temp_db is now closed - we don't hold the connection anymore

        # Connect and register
        await manager.connect(websocket, connection_id, user_id, conversation_id, ws_storage)
        connected = True

        # Send initial task status if there was an ongoing task
        if initial_task_info:
            task_id, task_status = initial_task_info
            task_current_status = task_status.get("status")
            if task_current_status == "running":
                # Send reconnection event with current status and partial results
                partial_results = task_status.get("partial_results", [])
                accumulated_text = task_status.get("accumulated_text", "")

                await manager.send_event(connection_id, {
                    "type": "reconnect",
                    "data": {
                        "task_id": task_id,
                        "status": task_current_status,
                        "progress": task_status.get("progress", 0),
                        "started_at": task_status.get("started_at"),
                        "partial_results": partial_results,
                        "accumulated_text": accumulated_text,
                    }
                })

                # Send any partial results as individual events
                for result in partial_results:
                    await manager.send_event(connection_id, result)

            elif task_current_status in ["completed", "stopped", "error"]:
                # Task finished while disconnected, send final status
                await manager.send_event(connection_id, {
                    "type": "task_finished",
                    "data": {
                        "task_id": task_id,
                        "status": task_current_status,
                        "accumulated_text": task_status.get("accumulated_text", ""),
                    }
                })
        
        # Main message loop
        logger.debug(f"Entering message loop for connection: {connection_id}")
        while True:
            try:
                # Receive message from client
                logger.debug(f"Waiting for message from connection: {connection_id}")
                data = await websocket.receive_text()
                logger.debug(f"Received raw data from {connection_id}: {data[:200]}..." if len(data) > 200 else f"Received raw data: {data}")
                message = json.loads(data)

                message_type = message.get("type")
                logger.info(f"Received WebSocket message type: {message_type} from connection: {connection_id}")

                if message_type == "message":
                    content = message.get("content", "")
                    logger.info(f"Handling chat message from {connection_id}, content length: {len(content)}")
                    await handle_chat_message(
                        connection_id=connection_id,
                        conversation_id=conversation_id,
                        user_id=user_id,
                        content=content,
                        files=message.get("files"),
                        task_storage=task_storage,
                    )

                elif message_type == "stop":
                    await handle_stop_task(
                        connection_id=connection_id,
                        conversation_id=conversation_id,
                        user_id=user_id,
                        task_storage=task_storage,
                    )
                
                elif message_type == "credential_input":
                    await handle_credential_input(
                        connection_id=connection_id,
                        conversation_id=conversation_id,
                        credentials=message.get("credentials"),
                    )
                
                elif message_type == "stop_browser_session":
                    await handle_stop_browser_session(
                        connection_id=connection_id,
                        conversation_id=conversation_id,
                        user_id=user_id,
                        db=db,
                    )
                
                else:
                    await manager.send_event(connection_id, {
                        "type": "error",
                        "data": {
                            "error": {
                                "code": "INVALID_MESSAGE_TYPE",
                                "message": f"Unknown message type: {message_type}",
                            }
                        }
                    })
            
            except json.JSONDecodeError:
                await manager.send_event(connection_id, {
                    "type": "error",
                    "data": {
                        "error": {
                            "code": "INVALID_JSON",
                            "message": "Invalid JSON message format",
                        }
                    }
                })

            except RuntimeError as e:
                # WebSocket disconnected during receive - this is normal
                error_msg = str(e)
                if "not connected" in error_msg.lower() or "accept" in error_msg.lower():
                    logger.debug(f"WebSocket {connection_id} disconnected during receive: {e}")
                    break  # Exit the message loop
                else:
                    # Unexpected runtime error
                    logger.error(f"WebSocket runtime error: {e}", exc_info=True)
                    break

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {connection_id}")

    except RuntimeError as e:
        # WebSocket connection errors (e.g., during shutdown)
        error_msg = str(e)
        if "not connected" in error_msg.lower() or "close message" in error_msg:
            logger.debug(f"WebSocket {connection_id} connection error (likely during shutdown): {e}")
        else:
            logger.error(f"WebSocket runtime error: {e}", exc_info=True)

    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
    
    finally:
        # Clean up connection only if it was established
        if connected:
            if ws_storage is None:
                ws_storage = await get_ws_storage()
            await manager.disconnect(connection_id, ws_storage)
        # Note: Database session is managed via async context manager
        # and is automatically closed after authentication/setup


# Task execution state storage (in-memory for now, could be moved to Redis)
running_tasks: Dict[str, asyncio.Task] = {}
task_cancel_events: Dict[str, asyncio.Event] = {}
credential_queues: Dict[str, asyncio.Queue] = {}
# Store active agent instances by conversation_id
active_agents: Dict[str, Any] = {}


async def handle_chat_message_agentcore(
    connection_id: str,
    conversation_id: str,
    user_id: str,
    content: str,
    files: Optional[list],
    task_storage: TaskStatusStorage,
) -> None:
    """
    Handle chat message via AgentCore Runtime.

    This function routes the message to AgentCore Runtime instead of
    directly instantiating ZmeadAgent. It maintains all the same
    business logic (DB persistence, Redis task tracking, etc.)
    """
    from app.core.s3 import S3Storage
    from app.core.database import async_session_maker
    from app.services.agentcore_runtime import get_agentcore_runtime

    # Performance tracking
    perf_start = time.perf_counter()

    logger.info(f"[AgentCore] handle_chat_message - connection: {connection_id}, conversation: {conversation_id}")

    task_id = str(uuid4())
    logger.info(f"[AgentCore] Created task_id: {task_id}")

    # Define send callback for broadcasting events
    async def send_callback(event: Dict[str, Any]) -> None:
        await manager.broadcast_to_conversation(conversation_id, event)

    # Create streaming event handler
    streaming_handler = StreamingEventHandler(
        send_callback=send_callback,
        task_id=task_id,
        conversation_id=conversation_id,
    )

    # Mark conversation as having an active task
    active_agents[conversation_id] = {"task_id": task_id, "mode": "agentcore"}

    try:
        # ✅ Optimization 1: Send first response immediately
        await streaming_handler.ensure_first_response()
        perf_first_response = time.perf_counter()
        logger.info(f"[Perf][AgentCore] First response sent: {(perf_first_response - perf_start) * 1000:.1f}ms")

        # ✅ Optimization 2: Parallelize initialization tasks
        async def init_database():
            """Initialize database: update task status and save user message"""
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                
                # Ensure conversation exists before any DB operations
                conversation = await conversation_service.ensure_conversation_exists(
                    conversation_id, user_id
                )
                
                # Check if this is the first message and update title based on user input
                if conversation and conversation.title == "New Conversation":
                    # Generate title from first user message (truncate to 50 chars)
                    new_title = content.strip()[:50]
                    if len(content.strip()) > 50:
                        new_title = new_title.rsplit(' ', 1)[0] + '...'  # Truncate at word boundary
                    if new_title:
                        await conversation_service.update_conversation_title(
                            conversation_id=conversation_id,
                            user_id=user_id,
                            title=new_title,
                        )
                
                await conversation_service.update_task_status(
                    conversation_id=conversation_id,
                    task_status=TaskStatus.RUNNING,
                    task_id=task_id,
                )

                # Save user message to database
                uploaded_files_info = None
                if files:
                    uploaded_files_info = [
                        {
                            "id": f.get("id"),
                            "filename": f.get("filename") or f.get("name"),
                            "content_type": f.get("content_type") or f.get("type"),
                            "size": f.get("size"),
                            "url": f.get("url"),
                        }
                        for f in files
                    ]

                await conversation_service.add_message(
                    conversation_id=conversation_id,
                    role="user",
                    content=content,
                    files=[f.get("id") for f in files] if files else None,
                    uploaded_files=uploaded_files_info,
                )
                await db.commit()

        async def init_redis():
            """Initialize Redis task storage"""
            await task_storage.create(task_id, conversation_id)
            await task_storage.update(
                task_id,
                status="running",
                started_at=datetime.utcnow().isoformat(),
                updated_at=datetime.utcnow().isoformat(),
            )

        async def process_files_task():
            """Process files: prepare file info for AgentCore Runtime"""
            if not files:
                return None

            processed_files = []
            for file_info in files:
                processed_files.append({
                    "name": file_info.get("name", "file"),
                    "type": file_info.get("type", "application/octet-stream"),
                    "size": file_info.get("size", 0),
                    "url": file_info.get("url"),
                })
            return processed_files

        # Execute initialization tasks in parallel
        _, _, processed_files = await asyncio.gather(
            init_database(),
            init_redis(),
            process_files_task(),
        )

        perf_init = time.perf_counter()
        logger.info(f"[Perf][AgentCore] Parallel initialization: {(perf_init - perf_first_response) * 1000:.1f}ms")

        # Create cancel event for this task
        cancel_event = asyncio.Event()
        task_cancel_events[task_id] = cancel_event

        # Get AgentCore Runtime service
        runtime_service = get_agentcore_runtime()

        # Prepare payload for AgentCore Runtime
        payload = {
            "prompt": content,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "files": processed_files,
        }

        # Set up timeout (60 minutes)
        timeout_seconds = 60 * 60
        timeout_triggered = False

        async def on_timeout():
            nonlocal timeout_triggered
            timeout_triggered = True
            cancel_event.set()

            error_response = AgentErrorHandler.create_timeout_error()
            await manager.send_event(connection_id, error_response)

            await task_storage.complete(task_id, "error")
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                await conversation_service.update_task_status(
                    conversation_id=conversation_id,
                    task_status=TaskStatus.ERROR,
                )
                await db.commit()

            logger.warning(f"[AgentCore] Task {task_id} timed out after 60 minutes")

        async def timeout_wrapper():
            await asyncio.sleep(timeout_seconds)
            await on_timeout()

        timeout_task = asyncio.create_task(timeout_wrapper())

        # Process events from AgentCore Runtime
        try:
            first_event_received = False
            async for event in runtime_service.invoke_stream(payload):
                # ✅ Track TTFT (Time to First Token)
                if not first_event_received:
                    first_event_received = True
                    perf_first_token = time.perf_counter()
                    ttft = (perf_first_token - perf_start) * 1000
                    logger.info(f"[Perf][AgentCore] ⏱️  TTFT: {ttft:.1f}ms")

                # Check for cancellation
                if cancel_event.is_set():
                    await streaming_handler.handle_complete(stopped=True)
                    break

                event_type = event.get("type", "")
                event_data = event.get("data", {})

                # Handle complete event: replace empty data with proper duration_ms
                if event_type == "complete":
                    # Use StreamingEventHandler to send complete with duration_ms
                    await streaming_handler.handle_complete(stopped=event_data.get("stopped", False))
                    break
                elif event_type == "error":
                    # Forward error and break
                    await send_callback(event)
                    # Also store error event for persistence
                    streaming_handler.execution_events.append({
                        "type": event_type,
                        "data": event_data,
                        "timestamp": datetime.utcnow().isoformat(),
                    })
                    break
                else:
                    # Forward other events normally
                    await send_callback(event)
                    
                    # ✅ Store event for persistence (exclude large data like screenshots)
                    # This ensures thinking steps are saved to database for history display
                    if event_type not in ["browser_screenshot"]:
                        streaming_handler.execution_events.append({
                            "type": event_type,
                            "data": event_data,
                            "timestamp": datetime.utcnow().isoformat(),
                        })

                # Store partial results in Redis
                event_dict = {
                    "type": event_type,
                    "data": event_data,
                    "timestamp": datetime.utcnow().isoformat(),
                }
                await task_storage.append_partial_result(task_id, event_dict)

                # Track accumulated text
                if event_type == "text" and event_data.get("content"):
                    streaming_handler.accumulated_text.append(event_data["content"])
                    await task_storage.append_text(task_id, event_data["content"])

                # Track files
                if event_type == "file":
                    from app.services.streaming import DeliverableFile
                    file_obj = DeliverableFile(
                        id=event_data.get("id", ""),
                        name=event_data.get("name", ""),
                        type=event_data.get("type", "document"),
                        url=event_data.get("url", ""),
                        preview_url=event_data.get("preview_url"),
                        size=event_data.get("size", 0),
                    )
                    streaming_handler.files_created.append(file_obj)

                # Update task progress
                await task_storage.update(
                    task_id,
                    updated_at=datetime.utcnow().isoformat(),
                )

        finally:
            # Cancel timeout task if still running
            if not timeout_task.done():
                timeout_task.cancel()

        # Save assistant message to database
        accumulated_text = streaming_handler.get_accumulated_text()
        if accumulated_text:
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                # Ensure conversation exists to prevent FK constraint errors
                await conversation_service.ensure_conversation_exists(
                    conversation_id, user_id
                )
                execution_metadata = streaming_handler.get_execution_metadata()
                await conversation_service.add_message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=accumulated_text,
                    execution_data=execution_metadata,
                )

                # Save deliverables to database
                files_created = streaming_handler.get_files_created()
                if files_created:
                    from app.services.deliverable import DeliverableService
                    from app.core.s3 import S3Storage
                    deliverable_service = DeliverableService(db)
                    s3_storage = S3Storage()

                    for file in files_created:
                        try:
                            file_url = file.url
                            s3_key = ""
                            if ".s3." in file_url and ".amazonaws.com/" in file_url:
                                s3_key = file_url.split(".amazonaws.com/", 1)[1]
                                if "?" in s3_key:
                                    s3_key = s3_key.split("?")[0]

                            file_size = file.size
                            if file_size == 0 and s3_key:
                                try:
                                    file_info = await s3_storage.get_file_info(s3_key)
                                    if file_info:
                                        file_size = file_info.get("size", 0)
                                except Exception:
                                    pass

                            ext = file.name.lower().split(".")[-1] if "." in file.name else ""
                            content_type_map = {
                                "md": "text/markdown", "txt": "text/plain", "pdf": "application/pdf",
                                "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                                "mp4": "video/mp4", "html": "text/html",
                            }
                            content_type = content_type_map.get(ext, "application/octet-stream")

                            await deliverable_service.create_deliverable(
                                user_id=user_id,
                                conversation_id=conversation_id,
                                name=file.name,
                                deliverable_type=file.type,
                                s3_key=s3_key,
                                size=file_size,
                                content_type=content_type,
                            )
                            logger.info(f"[AgentCore] Saved deliverable: {file.name}")
                        except Exception as e:
                            logger.error(f"[AgentCore] Failed to save deliverable {file.name}: {e}")

                await db.commit()

        # Mark task as completed
        if not cancel_event.is_set():
            await task_storage.complete(task_id, "completed")
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                await conversation_service.update_task_status(
                    conversation_id=conversation_id,
                    task_status=TaskStatus.COMPLETED,
                )
                await db.commit()

    except asyncio.CancelledError:
        await task_storage.complete(task_id, "stopped")
        error_response = AgentErrorHandler.create_cancellation_error()
        await manager.send_event(connection_id, error_response)
        await streaming_handler.handle_complete(stopped=True)

    except Exception as e:
        logger.error(f"[AgentCore] Error processing message: {e}", exc_info=True)

        try:
            await task_storage.complete(task_id, "error")
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                await conversation_service.update_task_status(
                    conversation_id=conversation_id,
                    task_status=TaskStatus.ERROR,
                )
                await db.commit()
        except Exception as cleanup_error:
            logger.error(f"[AgentCore] Error during cleanup: {cleanup_error}")

        try:
            error_response = AgentErrorHandler.handle_exception(
                exception=e,
                context=f"Processing message via AgentCore for conversation {conversation_id}",
            )
            await manager.send_event(connection_id, error_response)
        except Exception:
            pass

    finally:
        # Clean up
        if task_id in task_cancel_events:
            del task_cancel_events[task_id]
        if conversation_id in active_agents:
            del active_agents[conversation_id]


async def handle_chat_message(
    connection_id: str,
    conversation_id: str,
    user_id: str,
    content: str,
    files: Optional[list],
    task_storage: TaskStatusStorage,
) -> None:
    """Handle incoming chat message and start agent execution."""
    # Performance tracking
    perf_start = time.perf_counter()

    logger.info(f"handle_chat_message called - connection: {connection_id}, conversation: {conversation_id}")
    logger.debug(f"Message content: {content[:100]}..." if len(content) > 100 else f"Message content: {content}")

    # Check if there's already a task running for this conversation
    if conversation_id in active_agents:
        logger.warning(f"Task already running for conversation {conversation_id}, rejecting new message")
        await manager.send_event(connection_id, {
            "type": "error",
            "data": {
                "error": {
                    "code": "TASK_ALREADY_RUNNING",
                    "message": "A task is already running for this conversation. Please wait for it to complete or stop it first.",
                }
            }
        })
        return

    # Check if AgentCore Runtime is enabled
    from app.core.config import get_settings
    settings = get_settings()
    
    if settings.agentcore_runtime_enabled:
        # Use AgentCore Runtime mode
        await handle_chat_message_agentcore(
            connection_id=connection_id,
            conversation_id=conversation_id,
            user_id=user_id,
            content=content,
            files=files,
            task_storage=task_storage,
        )
        return

    # Direct mode: Use ZmeadAgent directly
    from app.agent.zmead_agent import ZmeadAgent
    from app.core.s3 import S3Storage
    from app.core.database import async_session_maker

    task_id = str(uuid4())
    logger.info(f"Created task_id: {task_id} for conversation: {conversation_id}")

    # Define send callback for the streaming handler - broadcast to all connections for this conversation
    async def send_callback(event: Dict[str, Any]) -> None:
        await manager.broadcast_to_conversation(conversation_id, event)

    # Create streaming event handler
    streaming_handler = StreamingEventHandler(
        send_callback=send_callback,
        task_id=task_id,
        conversation_id=conversation_id,
    )

    # Create event processor
    event_processor = AgentEventProcessor(streaming_handler)

    try:
        # ✅ Optimization 1: Send first response immediately (before Agent creation)
        await streaming_handler.ensure_first_response()
        perf_first_response = time.perf_counter()
        logger.info(f"[Perf] First response sent: {(perf_first_response - perf_start) * 1000:.1f}ms")

        # ✅ Optimization 2: Parallelize initialization tasks
        async def init_database():
            """Initialize database: update task status and save user message"""
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                
                # Ensure conversation exists before any DB operations
                conversation = await conversation_service.ensure_conversation_exists(
                    conversation_id, user_id
                )
                
                # Check if this is the first message and update title based on user input
                if conversation and conversation.title == "New Conversation":
                    # Generate title from first user message (truncate to 50 chars)
                    new_title = content.strip()[:50]
                    if len(content.strip()) > 50:
                        new_title = new_title.rsplit(' ', 1)[0] + '...'  # Truncate at word boundary
                    if new_title:
                        await conversation_service.update_conversation_title(
                            conversation_id=conversation_id,
                            user_id=user_id,
                            title=new_title,
                        )
                
                await conversation_service.update_task_status(
                    conversation_id=conversation_id,
                    task_status=TaskStatus.RUNNING,
                    task_id=task_id,
                )

                # Save user message with full uploaded file info
                uploaded_files_info = None
                if files:
                    uploaded_files_info = [
                        {
                            "id": f.get("id"),
                            "filename": f.get("filename") or f.get("name"),
                            "content_type": f.get("content_type") or f.get("type"),
                            "size": f.get("size"),
                            "url": f.get("url"),
                        }
                        for f in files
                    ]

                await conversation_service.add_message(
                    conversation_id=conversation_id,
                    role="user",
                    content=content,
                    files=[f.get("id") for f in files] if files else None,
                    uploaded_files=uploaded_files_info,
                )
                await db.commit()

        async def init_redis():
            """Initialize Redis task storage"""
            await task_storage.create(task_id, conversation_id)
            await task_storage.update(
                task_id,
                status="running",
                started_at=datetime.utcnow().isoformat(),
                updated_at=datetime.utcnow().isoformat(),
            )

        async def process_files_task():
            """Process files: download content from S3 if URL provided"""
            if not files:
                return None

            processed_files = []
            s3_storage = S3Storage()

            for file_info in files:
                file_url = file_info.get("url")
                if file_url:
                    try:
                        # Extract S3 key from URL
                        s3_key = None
                        if ".s3." in file_url and ".amazonaws.com/" in file_url:
                            s3_key = file_url.split(".amazonaws.com/", 1)[1]
                            if "?" in s3_key:
                                s3_key = s3_key.split("?")[0]

                        if s3_key:
                            # Download file content from S3
                            file_data = await s3_storage.download_file(s3_key)
                            processed_files.append({
                                "name": file_info.get("name", "file"),
                                "type": file_info.get("type", "application/octet-stream"),
                                "size": file_info.get("size", len(file_data)),
                                "data": file_data,
                                "url": file_url,
                            })
                            logger.info(f"Downloaded file from S3: {s3_key}, size: {len(file_data)} bytes")
                        else:
                            logger.warning(f"Could not extract S3 key from URL: {file_url}")
                            processed_files.append({
                                "name": file_info.get("name", "file"),
                                "type": file_info.get("type", "application/octet-stream"),
                                "size": file_info.get("size", 0),
                                "url": file_url,
                            })
                    except Exception as e:
                        logger.error(f"Failed to download file from S3: {e}")
                        processed_files.append({
                            "name": file_info.get("name", "file"),
                            "type": file_info.get("type", "application/octet-stream"),
                            "size": file_info.get("size", 0),
                            "url": file_url,
                            "error": str(e),
                        })
                else:
                    # No URL, pass as-is (legacy format)
                    processed_files.append(file_info)

            return processed_files

        # Create cancel event for this task
        cancel_event = asyncio.Event()
        task_cancel_events[task_id] = cancel_event
        
        # Create credential queue for this task
        credential_queue = asyncio.Queue()
        credential_queues[task_id] = credential_queue
        
        # Create browser event callback to route events through streaming handler
        async def browser_event_callback(event: Dict[str, Any]) -> None:
            """Handle browser events and route to streaming handler."""
            event_type = event.get("type", "")
            event_data = event.get("data", {})
            
            if event_type == "browser_session_started":
                await streaming_handler.handle_browser_session_started(
                    session_id=event_data.get("session_id", ""),
                    live_view_url=event_data.get("live_view_url"),
                    dcv_stream_url=event_data.get("dcv_stream_url"),
                    viewer_url=event_data.get("viewer_url"),
                    mode=event_data.get("mode", "agentcore"),
                    message=event_data.get("message"),
                )
            elif event_type == "browser_action":
                await streaming_handler.handle_browser_action(
                    action=event_data.get("action", ""),
                    status=event_data.get("status", ""),
                    url=event_data.get("url"),
                    selector=event_data.get("selector"),
                    title=event_data.get("title"),
                    error=event_data.get("error"),
                )
            elif event_type == "browser_screenshot":
                await streaming_handler.handle_browser_screenshot(
                    screenshot=event_data.get("screenshot", ""),
                    url=event_data.get("url"),
                    title=event_data.get("title"),
                )
            elif event_type == "browser_session_ended":
                await streaming_handler.handle_browser_session_ended(
                    session_id=event_data.get("session_id", ""),
                    reason=event_data.get("reason", "completed"),
                )
            elif event_type == "browser_fallback_mode":
                await streaming_handler.handle_browser_fallback_mode(
                    message=event_data.get("message", "Using fallback browser mode"),
                )
        
        # ✅ Optimization 2: Parallelize initialization (DB, Redis, files, agent)
        from app.agent.zmead_agent import ZmeadAgent
        from app.agent.config import AgentConfig
        from app.services.skill_service import get_user_enabled_skills

        async def init_agent():
            """Create agent for this request."""
            async with async_session_maker() as skill_db:
                enabled_skills = await get_user_enabled_skills(skill_db, user_id)
            from app.agent.skills.loader import SkillLoader
            _skill_loader = SkillLoader()
            _skill_loader.load_metadata(enabled_skills=enabled_skills)
            domain_tool_names = _skill_loader.get_required_domain_tools()
            return ZmeadAgent(
                user_id=user_id,
                conversation_id=conversation_id,
                config=AgentConfig.from_settings(),
                browser_event_callback=browser_event_callback,
                enabled_skills=enabled_skills,
                domain_tool_names=domain_tool_names,
            )

        agent, _, _, processed_files = await asyncio.gather(
            init_agent(),
            init_database(),
            init_redis(),
            process_files_task(),
        )

        perf_init = time.perf_counter()
        logger.info(f"[Perf] Parallel init (agent+DB+Redis+files): {(perf_init - perf_first_response) * 1000:.1f}ms")

        perf_agent = time.perf_counter()
        logger.info(f"[Perf] Agent ready: {(perf_agent - perf_start) * 1000:.1f}ms")

        # Store agent reference for browser session control
        active_agents[conversation_id] = agent
        
        # Set up 60-minute timeout
        timeout_seconds = 60 * 60  # 60 minutes
        timeout_task = None
        timeout_triggered = False
        
        async def on_timeout():
            """Handle task timeout."""
            nonlocal timeout_triggered
            timeout_triggered = True
            cancel_event.set()
            
            # Send timeout error through error handler
            error_response = AgentErrorHandler.create_timeout_error()
            await manager.send_event(connection_id, error_response)
            
            # Update task status
            await task_storage.complete(task_id, "error")
            await conversation_service.update_task_status(
                conversation_id=conversation_id,
                task_status=TaskStatus.ERROR,
            )
            await db.commit()
            
            logger.warning(f"Task {task_id} timed out after 60 minutes")
        
        # Create timeout task
        async def timeout_wrapper():
            await asyncio.sleep(timeout_seconds)
            await on_timeout()
        
        timeout_task = asyncio.create_task(timeout_wrapper())
        
        # Process message and stream events (use processed_files with actual data)
        try:
            first_token_received = False
            async for event in agent.process_message(content, processed_files):
                # ✅ Track TTFT (Time to First Token)
                if not first_token_received:
                    first_token_received = True
                    perf_first_token = time.perf_counter()
                    ttft = (perf_first_token - perf_start) * 1000
                    logger.info(f"[Perf] ⏱️  TTFT: {ttft:.1f}ms")

                # Check for cancellation
                if cancel_event.is_set():
                    await streaming_handler.handle_complete(stopped=True)
                    break

                # Process the agent event through the streaming handler
                await event_processor.process_agent_event(event)
                
                # Store partial results in Redis for reconnection support
                event_dict = {
                    "type": event.type,
                    "data": event.data,
                    "timestamp": datetime.utcnow().isoformat(),
                }
                await task_storage.append_partial_result(task_id, event_dict)
                
                # Store accumulated text separately for easy access
                if event.type == "text" and event.data.get("content"):
                    await task_storage.append_text(task_id, event.data["content"])
                
                # Update task progress
                await task_storage.update(
                    task_id,
                    updated_at=datetime.utcnow().isoformat(),
                )
        finally:
            # Cancel timeout task if still running
            if timeout_task and not timeout_task.done():
                timeout_task.cancel()
        
        # Save assistant message to database with execution metadata
        accumulated_text = streaming_handler.get_accumulated_text()
        if accumulated_text:
            # Create a new database session for saving
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                # Ensure conversation exists to prevent FK constraint errors
                await conversation_service.ensure_conversation_exists(
                    conversation_id, user_id
                )
                execution_metadata = streaming_handler.get_execution_metadata()
                await conversation_service.add_message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=accumulated_text,
                    execution_data=execution_metadata,
                )
                
                # Get files from both streaming handler and agent
                files_created = streaming_handler.get_files_created()
                logger.info(f"📁 Files from streaming handler: {len(files_created)}")
                
                # Also get files detected from tool results
                if hasattr(agent, 'get_created_files'):
                    agent_files = agent.get_created_files()
                    logger.info(f"📁 Files from agent.get_created_files(): {len(agent_files)}")
                    for af in agent_files:
                        logger.info(f"  - Agent file: {af.get('name')} ({af.get('type')}) - {af.get('url', '')[:80]}...")
                        # Convert dict to DeliverableFile-like object
                        from app.services.streaming import DeliverableFile
                        file_obj = DeliverableFile(
                            id=af.get("id", ""),
                            name=af.get("name", ""),
                            type=af.get("type", "document"),
                            url=af.get("url", ""),
                            preview_url=af.get("preview_url"),
                            size=af.get("size", 0),
                        )
                        # Avoid duplicates
                        if not any(f.url == file_obj.url for f in files_created):
                            files_created.append(file_obj)
                            logger.info(f"  ✅ Added to files_created list")
                        else:
                            logger.info(f"  ⏭️ Skipped (duplicate)")
                else:
                    logger.warning("Agent does not have get_created_files method")
                
                logger.info(f"📁 Total files to save as deliverables: {len(files_created)}")
                
                # Save deliverables to database
                if files_created:
                    from app.services.deliverable import DeliverableService
                    from app.core.s3 import S3Storage
                    deliverable_service = DeliverableService(db)
                    s3_storage = S3Storage()
                    
                    for file in files_created:
                        try:
                            # Extract S3 key from URL
                            file_url = file.url
                            s3_key = ""
                            if ".s3." in file_url and ".amazonaws.com/" in file_url:
                                s3_key = file_url.split(".amazonaws.com/", 1)[1]
                                if "?" in s3_key:
                                    s3_key = s3_key.split("?")[0]
                            
                            logger.info(f"📝 Saving deliverable: name={file.name}, type={file.type}, s3_key={s3_key}")
                            
                            # Get actual file size from S3 if not available
                            file_size = file.size
                            if file_size == 0 and s3_key:
                                try:
                                    file_info = await s3_storage.get_file_info(s3_key)
                                    if file_info:
                                        file_size = file_info.get("size", 0)
                                        logger.info(f"📏 Got file size from S3: {file_size} bytes")
                                except Exception as s3_err:
                                    logger.warning(f"Could not get file size from S3: {s3_err}")
                            
                            # Determine content type from filename extension
                            ext = file.name.lower().split(".")[-1] if "." in file.name else ""
                            content_type_by_ext = {
                                # Documents
                                "md": "text/markdown",
                                "txt": "text/plain",
                                "pdf": "application/pdf",
                                "doc": "application/msword",
                                "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                "csv": "text/csv",
                                "json": "application/json",
                                "xml": "application/xml",
                                "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                "xls": "application/vnd.ms-excel",
                                # Images
                                "png": "image/png",
                                "jpg": "image/jpeg",
                                "jpeg": "image/jpeg",
                                "gif": "image/gif",
                                "webp": "image/webp",
                                "svg": "image/svg+xml",
                                # Videos
                                "mp4": "video/mp4",
                                "webm": "video/webm",
                                "mov": "video/quicktime",
                                # Web
                                "html": "text/html",
                                "htm": "text/html",
                                "css": "text/css",
                                "js": "application/javascript",
                            }
                            content_type = content_type_by_ext.get(ext, "application/octet-stream")
                            
                            await deliverable_service.create_deliverable(
                                user_id=user_id,
                                conversation_id=conversation_id,
                                name=file.name,
                                deliverable_type=file.type,
                                s3_key=s3_key,
                                size=file_size,
                                content_type=content_type,
                            )
                            logger.info(f"✅ Saved deliverable to database: {file.name} ({file_size} bytes)")
                        except Exception as e:
                            logger.error(f"❌ Failed to save deliverable {file.name}: {e}", exc_info=True)
                else:
                    logger.info("📁 No files to save as deliverables")
                
                await db.commit()
        
        # Mark task as completed (if not already stopped)
        if not cancel_event.is_set():
            await task_storage.complete(task_id, "completed")
            async with async_session_maker() as db:
                conversation_service = ConversationService(db)
                await conversation_service.update_task_status(
                    conversation_id=conversation_id,
                    task_status=TaskStatus.COMPLETED,
                )
                await db.commit()
    
    except asyncio.CancelledError:
        # Task was cancelled
        await task_storage.complete(task_id, "stopped")
        
        # Send cancellation response through error handler
        error_response = AgentErrorHandler.create_cancellation_error()
        await manager.send_event(connection_id, error_response)
        
        await streaming_handler.handle_complete(stopped=True)
    
    except Exception as e:
        logger.error(f"Error processing message: {e}", exc_info=True)

        # Mark task as error
        try:
            await task_storage.complete(task_id, "error")

            conversation_service = ConversationService(db)
            await conversation_service.update_task_status(
                conversation_id=conversation_id,
                task_status=TaskStatus.ERROR,
            )
            await db.commit()
        except Exception as cleanup_error:
            logger.error(f"Error during cleanup: {cleanup_error}")

        # Send error event through error handler (only if connection is still active)
        try:
            error_response = AgentErrorHandler.handle_exception(
                exception=e,
                context=f"Processing message for conversation {conversation_id}",
            )
            await manager.send_event(connection_id, error_response)
        except Exception as send_error:
            logger.debug(f"Could not send error response (connection may be closed): {send_error}")
    
    finally:
        # Clean up
        if task_id in task_cancel_events:
            del task_cancel_events[task_id]
        if task_id in credential_queues:
            del credential_queues[task_id]
        if task_id in running_tasks:
            del running_tasks[task_id]
        if conversation_id in active_agents:
            del active_agents[conversation_id]


async def handle_stop_task(
    connection_id: str,
    conversation_id: str,
    user_id: str,
    task_storage: TaskStatusStorage,
) -> None:
    """Handle stop task request."""
    from app.core.database import async_session_maker

    # Create a temporary database session
    async with async_session_maker() as db:
        conversation_service = ConversationService(db)
        conversation = await conversation_service.get_conversation(conversation_id, user_id)

        if not conversation or not conversation.task_id:
            await manager.send_event(connection_id, {
                "type": "error",
                "data": {
                    "error": {
                        "code": "NO_RUNNING_TASK",
                        "message": "No running task to stop.",
                    }
                }
            })
            return

        task_id = conversation.task_id

        # Check if task is actually running
        task_status = await task_storage.get(task_id)
        if not task_status or task_status.get("status") != "running":
            await manager.send_event(connection_id, {
                "type": "error",
                "data": {
                    "error": {
                        "code": "TASK_NOT_RUNNING",
                        "message": "Task is not currently running.",
                    }
                }
            })
            return

        # Set cancel event
        if task_id in task_cancel_events:
            task_cancel_events[task_id].set()

        # Get partial results before marking as stopped
        partial_results = await task_storage.get_partial_results(task_id)
        accumulated_text = task_status.get("accumulated_text", "")

        # Update task status
        await task_storage.complete(task_id, "stopped")
        await conversation_service.update_task_status(
            conversation_id=conversation_id,
            task_status=TaskStatus.STOPPED,
        )
        await db.commit()
    
    # Send stop confirmation with partial results
    await manager.send_event(connection_id, {
        "type": "task_stopped",
        "data": {
            "task_id": task_id,
            "partial_results_count": len(partial_results),
            "accumulated_text": accumulated_text,
            "message": "Task has been stopped. Partial results are preserved.",
        }
    })
    
    logger.info(f"Task {task_id} stopped for conversation {conversation_id}")


async def handle_credential_input(
    connection_id: str,
    conversation_id: str,
    credentials: Optional[Dict[str, str]],
) -> None:
    """Handle credential input for browser authentication."""
    if not credentials:
        await manager.send_event(connection_id, {
            "type": "error",
            "data": {
                "error": {
                    "code": "INVALID_CREDENTIALS",
                    "message": "No credentials provided.",
                }
            }
        })
        return
    
    # Find the task for this conversation and put credentials in queue
    for task_id, queue in credential_queues.items():
        # Check if this task belongs to the conversation
        task_storage = await get_task_storage()
        task_status = await task_storage.get(task_id)
        if task_status and task_status.get("conversation_id") == conversation_id:
            await queue.put(credentials)
            logger.info(f"Credentials provided for task {task_id}")
            return
    
    await manager.send_event(connection_id, {
        "type": "error",
        "data": {
            "error": {
                "code": "NO_PENDING_CREDENTIAL_REQUEST",
                "message": "No pending credential request found.",
            }
        }
    })


async def handle_stop_browser_session(
    connection_id: str,
    conversation_id: str,
    user_id: str,
    db: AsyncSession,
) -> None:
    """Handle stop browser session request."""
    # Check if there's an active agent for this conversation
    if conversation_id not in active_agents:
        await manager.send_event(connection_id, {
            "type": "error",
            "data": {
                "error": {
                    "code": "NO_ACTIVE_AGENT",
                    "message": "No active agent found for this conversation.",
                }
            }
        })
        return
    
    agent = active_agents[conversation_id]
    
    try:
        # Stop the browser session
        await agent.stop_browser_session()
        
        # Send success confirmation
        await manager.send_event(connection_id, {
            "type": "browser_session_stopped",
            "data": {
                "message": "Browser session stopped successfully.",
            }
        })
        
        logger.info(f"Browser session stopped for conversation {conversation_id}")
    
    except Exception as e:
        logger.error(f"Error stopping browser session: {e}", exc_info=True)

        # Send error event (only if connection is still active)
        try:
            error_response = AgentErrorHandler.handle_exception(
                exception=e,
                context=f"Stopping browser session for conversation {conversation_id}",
            )
            await manager.send_event(connection_id, error_response)
        except Exception as send_error:
            logger.debug(f"Could not send error response (connection may be closed): {send_error}")


def get_connection_manager() -> ConnectionManager:
    """Get the global connection manager instance."""
    return manager


# REST endpoint for stopping tasks (alternative to WebSocket)
from fastapi import HTTPException
from pydantic import BaseModel


class StopTaskResponse(BaseModel):
    """Response for stop task endpoint."""
    success: bool
    task_id: str
    message: str
    partial_results_count: int = 0


@router.post("/tasks/{conversation_id}/stop", response_model=StopTaskResponse)
async def stop_task_endpoint(
    conversation_id: str,
    token: str = Query(...),
):
    """
    Stop a running task for a conversation.
    
    This REST endpoint provides an alternative to the WebSocket stop message,
    useful when the WebSocket connection is not available.
    
    Args:
        conversation_id: The conversation ID
        token: Authentication token
    
    Returns:
        StopTaskResponse with task status and partial results count
    """
    db = None
    
    try:
        # Create database session
        from app.core.database import async_session_maker
        db = async_session_maker()
        
        # Get Redis storage instances
        session_storage = await get_session_storage()
        task_storage = await get_task_storage()
        
        # Authenticate
        auth_info = await authenticate_websocket(token, db, session_storage)
        if auth_info is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        
        user_id = auth_info["user_id"]
        
        # Get conversation
        conversation_service = ConversationService(db)
        conversation = await conversation_service.get_conversation(conversation_id, user_id)
        
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
        
        if not conversation.task_id:
            raise HTTPException(status_code=400, detail="No task associated with this conversation")
        
        task_id = conversation.task_id
        
        # Check if task is running
        task_status = await task_storage.get(task_id)
        if not task_status:
            raise HTTPException(status_code=404, detail="Task not found")
        
        if task_status.get("status") != "running":
            return StopTaskResponse(
                success=False,
                task_id=task_id,
                message=f"Task is not running (status: {task_status.get('status')})",
                partial_results_count=len(task_status.get("partial_results", [])),
            )
        
        # Set cancel event if exists
        if task_id in task_cancel_events:
            task_cancel_events[task_id].set()
        
        # Get partial results count
        partial_results = task_status.get("partial_results", [])
        
        # Update task status
        await task_storage.complete(task_id, "stopped")
        await conversation_service.update_task_status(
            conversation_id=conversation_id,
            task_status=TaskStatus.STOPPED,
        )
        await db.commit()
        
        # Broadcast stop event to any connected WebSocket clients
        await manager.broadcast_to_conversation(conversation_id, {
            "type": "task_stopped",
            "data": {
                "task_id": task_id,
                "partial_results_count": len(partial_results),
                "message": "Task has been stopped via REST API.",
            }
        })
        
        logger.info(f"Task {task_id} stopped via REST API for conversation {conversation_id}")
        
        return StopTaskResponse(
            success=True,
            task_id=task_id,
            message="Task stopped successfully. Partial results are preserved.",
            partial_results_count=len(partial_results),
        )
    
    finally:
        if db:
            await db.close()


class TaskStatusResponse(BaseModel):
    """Response for task status endpoint."""
    task_id: str
    status: str
    progress: int
    started_at: Optional[str] = None
    updated_at: Optional[str] = None
    partial_results_count: int = 0
    has_accumulated_text: bool = False


@router.get("/tasks/{conversation_id}/status", response_model=TaskStatusResponse)
async def get_task_status_endpoint(
    conversation_id: str,
    token: str = Query(...),
):
    """
    Get the status of a task for a conversation.
    
    Args:
        conversation_id: The conversation ID
        token: Authentication token
    
    Returns:
        TaskStatusResponse with current task status
    """
    db = None
    
    try:
        # Create database session
        from app.core.database import async_session_maker
        db = async_session_maker()
        
        # Get Redis storage instances
        session_storage = await get_session_storage()
        task_storage = await get_task_storage()
        
        # Authenticate
        auth_info = await authenticate_websocket(token, db, session_storage)
        if auth_info is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        
        user_id = auth_info["user_id"]
        
        # Get conversation
        conversation_service = ConversationService(db)
        conversation = await conversation_service.get_conversation(conversation_id, user_id)
        
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
        
        if not conversation.task_id:
            raise HTTPException(status_code=404, detail="No task associated with this conversation")
        
        task_id = conversation.task_id
        
        # Get task status from Redis
        task_status = await task_storage.get(task_id)
        if not task_status:
            raise HTTPException(status_code=404, detail="Task not found")
        
        return TaskStatusResponse(
            task_id=task_id,
            status=task_status.get("status", "unknown"),
            progress=task_status.get("progress", 0),
            started_at=task_status.get("started_at"),
            updated_at=task_status.get("updated_at"),
            partial_results_count=len(task_status.get("partial_results", [])),
            has_accumulated_text=bool(task_status.get("accumulated_text")),
        )
    
    finally:
        if db:
            await db.close()
