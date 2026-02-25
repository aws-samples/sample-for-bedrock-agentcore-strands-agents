"""
AgentCore Runtime Client Service

Provides integration with Amazon Bedrock AgentCore Runtime for agent execution.
Supports both HTTP SSE streaming and WebSocket bi-directional communication.
"""

import json
import logging
import asyncio
import uuid
from typing import AsyncGenerator, Dict, Any, Optional, Callable
from dataclasses import dataclass

import httpx
import websockets
from websockets.exceptions import ConnectionClosed

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@dataclass
class AgentCoreConfig:
    """Configuration for AgentCore Runtime connection."""
    
    # Runtime endpoint (local or deployed)
    runtime_url: str = "http://localhost:8080"
    
    # For deployed agents
    runtime_arn: Optional[str] = None
    
    # AWS region
    region: str = "us-west-2"
    
    # Connection timeouts
    connect_timeout: float = 30.0
    read_timeout: float = 3600.0  # 1 hour for long-running tasks
    
    # Whether to use local mode (direct HTTP) or deployed mode (SigV4)
    local_mode: bool = True
    
    @classmethod
    def from_settings(cls) -> "AgentCoreConfig":
        """Create config from application settings."""
        return cls(
            runtime_url=getattr(settings, 'agentcore_runtime_url', 'http://localhost:8080'),
            runtime_arn=getattr(settings, 'agentcore_runtime_arn', None),
            region=settings.bedrock_region,
            local_mode=getattr(settings, 'agentcore_local_mode', True),
        )


class AgentCoreRuntimeService:
    """
    Service for communicating with AgentCore Runtime.

    Supports two modes:
    1. Local mode: Direct HTTP/WebSocket to localhost:8080
    2. Deployed mode: SigV4 signed requests to AgentCore Runtime

    Performance optimizations:
    - Pre-creates HTTP client with connection pooling
    - Warmup method for startup health check
    """

    def __init__(self, config: Optional[AgentCoreConfig] = None):
        self.config = config or AgentCoreConfig.from_settings()

        # ✅ Optimization: Create HTTP client immediately (no lazy loading)
        self._http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                connect=self.config.connect_timeout,
                read=self.config.read_timeout,
                write=30.0,
                pool=30.0,
            ),
            limits=httpx.Limits(
                max_connections=10,           # Max concurrent connections
                max_keepalive_connections=5,  # Keep-alive connection pool
            ),
        )
        logger.info("AgentCore Runtime HTTP client initialized with connection pooling")

    async def _get_http_client(self) -> httpx.AsyncClient:
        """
        Get HTTP client.

        Note: Client is now created in __init__, so this just returns it
        (with recreation fallback for exceptional cases).
        """
        if self._http_client.is_closed:
            # Exceptional case: recreate if closed unexpectedly
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(
                    connect=self.config.connect_timeout,
                    read=self.config.read_timeout,
                    write=30.0,
                    pool=30.0,
                ),
                limits=httpx.Limits(
                    max_connections=10,
                    max_keepalive_connections=5,
                ),
            )
            logger.warning("AgentCore Runtime HTTP client recreated (unexpected closure)")
        return self._http_client

    async def warmup(self) -> bool:
        """
        Warm up Runtime Service.

        Called during application startup to ensure connections are ready.
        Performs a health check to verify the runtime is accessible.

        Returns:
            bool: True if warmup successful, False otherwise
        """
        logger.info("Warming up AgentCore Runtime...")
        try:
            is_healthy = await self.health_check()
            if is_healthy:
                logger.info("✅ AgentCore Runtime warmup successful")
            else:
                logger.warning("⚠️  AgentCore Runtime health check failed during warmup")
            return is_healthy
        except Exception as e:
            logger.error(f"AgentCore Runtime warmup failed: {e}")
            return False

    async def close(self):
        """Close HTTP client."""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
            logger.info("AgentCore Runtime HTTP client closed")
    
    async def invoke_stream(
        self,
        payload: Dict[str, Any],
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Invoke agent via HTTP SSE streaming.
        
        Args:
            payload: Request payload (prompt, user_id, conversation_id, files)
            on_event: Optional callback for each event
            
        Yields:
            Event dictionaries from the agent
        """
        if self.config.local_mode:
            async for event in self._invoke_local_stream(payload, on_event):
                yield event
        else:
            async for event in self._invoke_deployed_stream(payload, on_event):
                yield event
    
    async def _invoke_local_stream(
        self,
        payload: Dict[str, Any],
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Invoke local AgentCore Runtime via HTTP SSE."""
        url = f"{self.config.runtime_url}/invocations"
        
        client = await self._get_http_client()
        
        try:
            async with client.stream(
                "POST",
                url,
                json=payload,
                headers={"Accept": "text/event-stream"},
            ) as response:
                response.raise_for_status()
                
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    
                    # Parse SSE format: data: {...}
                    if line.startswith("data: "):
                        data_str = line[6:]
                        try:
                            event = json.loads(data_str)
                            if on_event:
                                on_event(event)
                            yield event
                        except json.JSONDecodeError:
                            logger.warning(f"Failed to parse SSE data: {data_str}")
                    elif line.startswith("{"):
                        # Direct JSON (non-SSE format)
                        try:
                            event = json.loads(line)
                            if on_event:
                                on_event(event)
                            yield event
                        except json.JSONDecodeError:
                            logger.warning(f"Failed to parse JSON: {line}")
                            
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error from AgentCore Runtime: {e}")
            yield {
                "type": "error",
                "data": {
                    "message": f"AgentCore Runtime error: {e.response.status_code}",
                    "error_type": "HTTPError",
                }
            }
        except httpx.RequestError as e:
            logger.error(f"Request error to AgentCore Runtime: {e}")
            yield {
                "type": "error",
                "data": {
                    "message": f"Failed to connect to AgentCore Runtime: {str(e)}",
                    "error_type": "ConnectionError",
                }
            }
    
    async def _invoke_deployed_stream(
        self,
        payload: Dict[str, Any],
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Invoke deployed AgentCore Runtime via HTTP SSE streaming.
        
        Uses SigV4 signed requests to the AgentCore data plane endpoint.
        The /invocations endpoint returns Server-Sent Events (SSE) for streaming.
        """
        try:
            from urllib.parse import quote
            import boto3
            from botocore.auth import SigV4Auth
            from botocore.awsrequest import AWSRequest
            import datetime
            
            # Get data plane endpoint for the region
            def get_data_plane_endpoint(region: str) -> str:
                return f"https://bedrock-agentcore.{region}.amazonaws.com"
            
            # Build the invocations URL
            host = get_data_plane_endpoint(self.config.region).replace("https://", "")
            encoded_arn = quote(self.config.runtime_arn, safe="")
            path = f"/runtimes/{encoded_arn}/invocations"
            url = f"https://{host}{path}"
            
            # Add qualifier parameter
            session_id = payload.get("conversation_id", str(uuid.uuid4()))
            url_with_params = f"{url}?qualifier=DEFAULT"
            
            # Get AWS credentials and sign the request
            session = boto3.Session()
            credentials = session.get_credentials()
            if not credentials:
                raise RuntimeError("No AWS credentials found")
            
            frozen_credentials = credentials.get_frozen_credentials()
            
            # Prepare request body
            request_body = json.dumps(payload)
            
            # Create the request to sign
            aws_request = AWSRequest(
                method="POST",
                url=url_with_params,
                headers={
                    "Host": host,
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": session_id,
                    "x-amz-date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
                },
                data=request_body,
            )
            
            # Sign the request with SigV4
            auth = SigV4Auth(frozen_credentials, "bedrock-agentcore", self.config.region)
            auth.add_auth(aws_request)
            
            # Build headers for httpx
            headers = dict(aws_request.headers)
            
            # Add security token if present (for temporary credentials)
            if frozen_credentials.token:
                headers["X-Amz-Security-Token"] = frozen_credentials.token
            
            logger.info(f"Invoking deployed AgentCore Runtime: {url_with_params}")
            
            # Use httpx to stream SSE response
            client = await self._get_http_client()
            
            # Buffer for handling incomplete UTF-8 sequences
            buffer = ""
            
            async with client.stream(
                "POST",
                url_with_params,
                headers=headers,
                content=request_body,
            ) as response:
                if response.status_code != 200:
                    error_body = await response.aread()
                    logger.error(f"AgentCore Runtime error: {response.status_code} - {error_body.decode('utf-8', errors='replace')}")
                    yield {
                        "type": "error",
                        "data": {
                            "message": f"AgentCore Runtime error: {response.status_code}",
                            "error_type": "HTTPError",
                            "details": error_body.decode('utf-8', errors='replace')[:500],
                        }
                    }
                    return
                
                # Stream SSE events using aiter_bytes for proper UTF-8 handling
                event_count = 0
                async for chunk in response.aiter_bytes():
                    # Decode with error handling for incomplete sequences
                    try:
                        text = chunk.decode('utf-8')
                    except UnicodeDecodeError:
                        # Buffer incomplete bytes and continue
                        buffer += chunk.decode('utf-8', errors='replace')
                        continue
                    
                    buffer += text
                    
                    if event_count < 3:
                        logger.info(f"[AgentCore SSE] Raw chunk #{event_count}: {text[:300]!r}")
                    
                    # Process complete lines from buffer
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        line = line.strip()
                        
                        if not line:
                            continue
                        
                        # Parse SSE format: data: {...}
                        if line.startswith("data: "):
                            data_str = line[6:]
                            try:
                                event = json.loads(data_str)
                                event_count += 1
                                if event_count <= 5:
                                    logger.info(f"[AgentCore SSE] Parsed event #{event_count}: type={event.get('type', 'N/A')}")
                                if on_event:
                                    on_event(event)
                                yield event
                            except json.JSONDecodeError:
                                logger.warning(f"Failed to parse SSE data: {data_str[:200]}")
                        elif line.startswith("{"):
                            # Direct JSON (non-SSE format)
                            try:
                                event = json.loads(line)
                                event_count += 1
                                if event_count <= 5:
                                    logger.info(f"[AgentCore SSE] Parsed JSON event #{event_count}: type={event.get('type', 'N/A')}")
                                if on_event:
                                    on_event(event)
                                yield event
                            except json.JSONDecodeError:
                                logger.warning(f"Failed to parse JSON: {line[:200]}")
                        else:
                            logger.info(f"[AgentCore SSE] Skipped line: {line[:200]!r}")
                
                logger.info(f"[AgentCore SSE] Stream ended. Total events: {event_count}, remaining buffer: {buffer[:200]!r}")
                            
        except ImportError as e:
            logger.error(f"Missing dependency for deployed mode: {e}")
            yield {
                "type": "error",
                "data": {
                    "message": f"Missing dependency: {str(e)}",
                    "error_type": "ImportError",
                }
            }
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error from AgentCore Runtime: {e}")
            yield {
                "type": "error",
                "data": {
                    "message": f"AgentCore Runtime error: {e.response.status_code}",
                    "error_type": "HTTPError",
                }
            }
        except httpx.RequestError as e:
            logger.error(f"Request error to AgentCore Runtime: {e}")
            yield {
                "type": "error",
                "data": {
                    "message": f"Failed to connect to AgentCore Runtime: {str(e)}",
                    "error_type": "ConnectionError",
                }
            }
        except Exception as e:
            logger.error(f"Error invoking deployed AgentCore Runtime: {e}")
            yield {
                "type": "error",
                "data": {
                    "message": f"AgentCore Runtime error: {str(e)}",
                    "error_type": type(e).__name__,
                }
            }
    
    async def invoke_websocket(
        self,
        payload: Dict[str, Any],
        on_event: Callable[[Dict[str, Any]], Any],
        cancel_event: Optional[asyncio.Event] = None,
    ) -> None:
        """
        Invoke agent via WebSocket for bi-directional communication.
        
        Args:
            payload: Initial message payload
            on_event: Async callback for each event
            cancel_event: Optional event to signal cancellation
        """
        if self.config.local_mode:
            await self._invoke_local_websocket(payload, on_event, cancel_event)
        else:
            await self._invoke_deployed_websocket(payload, on_event, cancel_event)
    
    async def _invoke_local_websocket(
        self,
        payload: Dict[str, Any],
        on_event: Callable[[Dict[str, Any]], Any],
        cancel_event: Optional[asyncio.Event] = None,
    ) -> None:
        """Connect to local AgentCore Runtime via WebSocket."""
        # Build WebSocket URL from runtime HTTP URL
        # nosemgrep: detect-insecure-websocket — ws:// is used only for local development (localhost)
        runtime_url = self.config.runtime_url
        if runtime_url.startswith("https://"):
            ws_url = "wss://" + runtime_url[len("https://"):]
        elif runtime_url.startswith("http://"):
            scheme = "wss://" if not self.config.local_mode else "ws://"  # nosemgrep: detect-insecure-websocket
            ws_url = scheme + runtime_url[len("http://"):]
        else:
            ws_url = runtime_url
        ws_url = f"{ws_url}/ws"
        
        try:
            async with websockets.connect(ws_url) as ws:  # nosemgrep: detect-insecure-websocket
                # Send initial message
                await ws.send(json.dumps({
                    "action": "message",
                    **payload,
                }))
                
                # Receive events
                while True:
                    # Check for cancellation
                    if cancel_event and cancel_event.is_set():
                        await ws.send(json.dumps({"action": "stop"}))
                        break
                    
                    try:
                        # Use wait_for to allow checking cancel_event periodically
                        message = await asyncio.wait_for(ws.recv(), timeout=1.0)
                        event = json.loads(message)
                        
                        # Call the event handler
                        result = on_event(event)
                        if asyncio.iscoroutine(result):
                            await result
                        
                        # Check for completion
                        if event.get("type") == "complete":
                            break
                        if event.get("type") == "error":
                            break
                            
                    except asyncio.TimeoutError:
                        # No message received, continue loop to check cancel_event
                        continue
                        
        except ConnectionClosed as e:
            logger.warning(f"WebSocket connection closed: {e}")
            await on_event({
                "type": "error",
                "data": {
                    "message": f"WebSocket connection closed: {e.reason}",
                    "error_type": "ConnectionClosed",
                }
            })
        except Exception as e:
            logger.error(f"WebSocket error: {e}")
            await on_event({
                "type": "error",
                "data": {
                    "message": str(e),
                    "error_type": type(e).__name__,
                }
            })
    
    async def _invoke_deployed_websocket(
        self,
        payload: Dict[str, Any],
        on_event: Callable[[Dict[str, Any]], Any],
        cancel_event: Optional[asyncio.Event] = None,
    ) -> None:
        """Connect to deployed AgentCore Runtime via WebSocket with SigV4."""
        try:
            from bedrock_agentcore.runtime import AgentCoreRuntimeClient
            
            client = AgentCoreRuntimeClient(region=self.config.region)
            
            # Generate WebSocket connection with SigV4 authentication
            ws_url, headers = client.generate_ws_connection(
                runtime_arn=self.config.runtime_arn,
            )
            
            async with websockets.connect(ws_url, extra_headers=headers) as ws:
                # Send initial message
                await ws.send(json.dumps({
                    "action": "message",
                    **payload,
                }))
                
                # Receive events
                while True:
                    if cancel_event and cancel_event.is_set():
                        await ws.send(json.dumps({"action": "stop"}))
                        break
                    
                    try:
                        message = await asyncio.wait_for(ws.recv(), timeout=1.0)
                        event = json.loads(message)
                        
                        result = on_event(event)
                        if asyncio.iscoroutine(result):
                            await result
                        
                        if event.get("type") in ["complete", "error"]:
                            break
                            
                    except asyncio.TimeoutError:
                        continue
                        
        except ImportError:
            logger.error("bedrock-agentcore SDK not installed")
            await on_event({
                "type": "error",
                "data": {
                    "message": "AgentCore SDK not available",
                    "error_type": "ImportError",
                }
            })
        except Exception as e:
            logger.error(f"Deployed WebSocket error: {e}")
            await on_event({
                "type": "error",
                "data": {
                    "message": str(e),
                    "error_type": type(e).__name__,
                }
            })
    
    async def health_check(self) -> bool:
        """Check if AgentCore Runtime is healthy."""
        if self.config.local_mode:
            try:
                client = await self._get_http_client()
                response = await client.get(f"{self.config.runtime_url}/ping")
                return response.status_code == 200
            except Exception as e:
                logger.warning(f"AgentCore Runtime health check failed: {e}")
                return False
        else:
            # For deployed mode, check if runtime ARN is configured
            # and optionally ping the data plane endpoint
            if not self.config.runtime_arn:
                return False
            
            try:
                from urllib.parse import quote
                import boto3
                from botocore.auth import SigV4Auth
                from botocore.awsrequest import AWSRequest
                import datetime
                
                # Build the ping URL
                host = f"bedrock-agentcore.{self.config.region}.amazonaws.com"
                encoded_arn = quote(self.config.runtime_arn, safe="")
                url = f"https://{host}/runtimes/{encoded_arn}/ping"
                
                # Get AWS credentials
                session = boto3.Session()
                credentials = session.get_credentials()
                if not credentials:
                    logger.warning("No AWS credentials found for health check")
                    return True  # Assume healthy if can't check
                
                frozen_credentials = credentials.get_frozen_credentials()
                
                # Create signed request
                aws_request = AWSRequest(
                    method="GET",
                    url=url,
                    headers={
                        "Host": host,
                        "x-amz-date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
                    },
                )
                
                auth = SigV4Auth(frozen_credentials, "bedrock-agentcore", self.config.region)
                auth.add_auth(aws_request)
                
                headers = dict(aws_request.headers)
                if frozen_credentials.token:
                    headers["X-Amz-Security-Token"] = frozen_credentials.token
                
                client = await self._get_http_client()
                response = await client.get(url, headers=headers)
                return response.status_code == 200
                
            except Exception as e:
                logger.warning(f"Deployed AgentCore Runtime health check failed: {e}")
                # Return True to not block startup - actual errors will surface during invocation
                return True


# Singleton instance
_runtime_service: Optional[AgentCoreRuntimeService] = None


def get_agentcore_runtime() -> AgentCoreRuntimeService:
    """Get the AgentCore Runtime service singleton."""
    global _runtime_service
    if _runtime_service is None:
        _runtime_service = AgentCoreRuntimeService()
    return _runtime_service
