"""
Zmead Agent - AgentCore Runtime Entry Point

This module wraps the ZmeadAgent for deployment on Amazon Bedrock AgentCore Runtime.
Supports both HTTP streaming and WebSocket bi-directional communication.
"""

import json
import logging
import asyncio
import sys
import os
from typing import Optional

# Prevent Python from writing .pyc files (AgentCore Runtime /app is read-only)
sys.dont_write_bytecode = True

# Add parent directory to path for local imports when running via AgentCore
# This handles both local development and AgentCore Runtime deployment
current_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.dirname(os.path.dirname(current_dir))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from bedrock_agentcore import BedrockAgentCoreApp
from bedrock_agentcore.runtime.context import RequestContext

from app.agent.zmead_agent import ZmeadAgent, AgentEvent
from app.agent.config import AgentConfig

logger = logging.getLogger(__name__)

# Initialize AgentCore App
app = BedrockAgentCoreApp(debug=True)


@app.entrypoint
async def invoke(payload: dict, context: RequestContext):
    """
    HTTP Streaming entrypoint for AgentCore Runtime.

    Supports Server-Sent Events (SSE) for real-time streaming responses.

    Payload format:
    {
        "prompt": "User message",
        "user_id": "optional-user-id",
        "conversation_id": "optional-conversation-id",
        "files": [{"name": "...", "type": "...", "url": "..."}]  # optional
    }
    """
    user_message = payload.get("prompt", "")
    user_id = payload.get("user_id", context.session_id or "anonymous")
    conversation_id = payload.get("conversation_id", context.session_id or "default")
    files = payload.get("files")

    logger.info(f"HTTP invoke: user={user_id}, conversation={conversation_id}, message_len={len(user_message)}")

    # ✅ Use Agent cache in AgentCore Runtime
    import time
    request_start = time.perf_counter()

    # Queue for browser events (to be yielded in SSE stream)
    browser_event_queue: asyncio.Queue = asyncio.Queue()

    async def browser_event_callback(event: dict):
        """Queue browser events for SSE streaming."""
        await browser_event_queue.put({"type": "browser_event", "data": event})

    # 1. Agent retrieval phase
    cache_start = time.perf_counter()
    from app.services.agent_cache import get_agent_cache_manager
    agent_cache = get_agent_cache_manager()
    agent = await agent_cache.get_or_create_agent(
        conversation_id=conversation_id,
        user_id=user_id,
        config=AgentConfig.from_settings(),
        browser_event_callback=browser_event_callback,
    )
    cache_elapsed = (time.perf_counter() - cache_start) * 1000
    logger.info(f"[AgentCore Perf] 1️⃣ Agent retrieval: {cache_elapsed:.1f}ms")

    # 2. Message processing phase
    message_start = time.perf_counter()
    first_event = True
    event_count = 0

    async for event in agent.process_message(user_message, files):
        # Drain browser events first
        while not browser_event_queue.empty():
            browser_event = await browser_event_queue.get()
            yield browser_event
            event_count += 1

        event_count += 1

        if first_event:
            first_event = False
            first_event_elapsed = (time.perf_counter() - message_start) * 1000
            total_elapsed = (time.perf_counter() - request_start) * 1000
            logger.info(f"[AgentCore Perf] 2️⃣ Agent.process_message() to first event: {first_event_elapsed:.1f}ms")
            logger.info(f"[AgentCore Perf] ⏱️  Total TTFT in AgentCore: {total_elapsed:.1f}ms")
            logger.info(f"[AgentCore Perf] Breakdown: Agent={cache_elapsed:.0f}ms + Processing={first_event_elapsed:.0f}ms")

        yield _format_event(event)

    # Drain any remaining browser events
    while not browser_event_queue.empty():
        browser_event = await browser_event_queue.get()
        yield browser_event
        event_count += 1

    total_time = (time.perf_counter() - request_start) * 1000
    logger.info(f"[AgentCore Perf] 3️⃣ Complete: {event_count} events, total {total_time:.1f}ms")

    logger.info(f"HTTP invoke complete: conversation={conversation_id}")


@app.websocket
async def websocket_handler(websocket, context: RequestContext):
    """
    WebSocket bi-directional streaming handler.
    
    Enables real-time communication with the agent, including:
    - Streaming thinking/reasoning events
    - Tool use notifications
    - Browser preview events
    - File creation events
    
    Message format (client -> server):
    {
        "action": "message",
        "prompt": "User message",
        "user_id": "optional-user-id",
        "conversation_id": "optional-conversation-id",
        "files": [...]
    }
    
    Or control messages:
    {
        "action": "ping"
    }
    {
        "action": "close"
    }
    """
    await websocket.accept()
    
    session_id = context.session_id
    logger.info(f"WebSocket connected: session={session_id}")
    
    # Track active agent for this connection
    active_agent: Optional[ZmeadAgent] = None
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            action = data.get("action", "message")
            
            if action == "ping":
                await websocket.send_json({"type": "pong", "session_id": session_id})
                continue
            
            if action == "close":
                logger.info(f"WebSocket close requested: session={session_id}")
                break
            
            if action == "stop":
                # TODO: Implement agent cancellation
                await websocket.send_json({"type": "stopped", "session_id": session_id})
                continue
            
            if action == "message":
                user_message = data.get("prompt", "")
                user_id = data.get("user_id", session_id or "anonymous")
                conversation_id = data.get("conversation_id", session_id or "default")
                files = data.get("files")
                
                logger.info(f"WebSocket message: user={user_id}, conversation={conversation_id}")
                
                # Create browser event callback for real-time browser preview
                async def browser_event_callback(event: dict):
                    """Forward browser events to WebSocket client."""
                    try:
                        await websocket.send_json({
                            "type": "browser_event",
                            "data": event,
                        })
                    except Exception as e:
                        logger.warning(f"Failed to send browser event: {e}")
                
                # ✅ Use Agent cache in AgentCore Runtime (WebSocket mode)
                from app.services.agent_cache import get_agent_cache_manager
                agent_cache = get_agent_cache_manager()
                active_agent = await agent_cache.get_or_create_agent(
                    conversation_id=conversation_id,
                    user_id=user_id,
                    config=AgentConfig.from_settings(),
                    browser_event_callback=browser_event_callback,
                )
                
                # Stream agent events to WebSocket
                try:
                    async for event in active_agent.process_message(user_message, files):
                        await websocket.send_json(_format_event(event))
                except Exception as e:
                    logger.error(f"Agent error: {e}", exc_info=True)
                    await websocket.send_json({
                        "type": "error",
                        "data": {"message": str(e), "error_type": type(e).__name__}
                    })
                
                logger.info(f"WebSocket message complete: conversation={conversation_id}")
    
    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
    
    finally:
        logger.info(f"WebSocket disconnected: session={session_id}")
        await websocket.close()


def _format_event(event: AgentEvent) -> dict:
    """Format AgentEvent for transmission."""
    return {
        "type": event.type,
        "data": event.data,
    }


# Health check - use default (no custom handler needed)
# The SDK automatically handles ping/health checks


if __name__ == "__main__":
    app.run()
