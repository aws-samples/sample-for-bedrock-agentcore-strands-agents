"""
Zmead Agent - Main agent implementation using Strands Agents framework.
Deployed on Amazon Bedrock AgentCore Runtime.
"""

import logging
import re
import json
import os
import boto3
from typing import AsyncGenerator, Optional, List, Any, Dict
from dataclasses import dataclass

from botocore.config import Config as BotocoreConfig
from strands import Agent
from strands.models import BedrockModel
from strands.agent.conversation_manager import SlidingWindowConversationManager
from strands.types.exceptions import MaxTokensReachedException

from app.agent.config import AgentConfig, ZMEAD_SYSTEM_PROMPT, ZMEAD_BASE_PROMPT, ZMEAD_INTRO_PROMPT, build_system_prompt
from app.agent.skills.loader import SkillLoader
from app.agent.tools import get_agent_tools

logger = logging.getLogger(__name__)


class NoPrefillBedrockModel(BedrockModel):
    """BedrockModel subclass that strips trailing assistant messages.

    Opus 4.6 via Bedrock Converse API does not support assistant message prefill
    (conversation ending with an assistant message). Strands SDK may leave trailing
    assistant messages during tool-use continuation cycles. This subclass ensures
    the messages list always ends with a user or tool-result message.
    """

    def _format_bedrock_messages(self, messages: Any) -> list[dict[str, Any]]:
        formatted = super()._format_bedrock_messages(messages)
        # Strip trailing assistant messages that cause prefill errors
        while formatted and formatted[-1].get("role") == "assistant":
            logger.debug("Stripping trailing assistant message to avoid prefill error")
            formatted.pop()
        return formatted

# Try to import AgentCore Memory - optional dependency
try:
    from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig, RetrievalConfig
    from bedrock_agentcore.memory.integrations.strands.session_manager import AgentCoreMemorySessionManager
    AGENTCORE_MEMORY_AVAILABLE = True
except ImportError:
    AGENTCORE_MEMORY_AVAILABLE = False
    logger.warning("bedrock-agentcore not installed. Memory features disabled. Install with: pip install 'bedrock-agentcore[strands-agents]'")


class MCPTokenStorage:
    """TokenStorage implementation backed by MCPServerConfig.auth_config JSON.

    Implements the mcp.client.auth.TokenStorage protocol so OAuthClientProvider
    can read/write tokens and client info for automatic token refresh.
    """

    def __init__(self, auth_config: Dict[str, Any]):
        self._auth_config = auth_config

    async def get_tokens(self):
        """Return stored OAuth tokens or None."""
        from mcp.shared.auth import OAuthToken

        access_token = self._auth_config.get("access_token")
        if not access_token:
            return None
        return OAuthToken(
            access_token=access_token,
            refresh_token=self._auth_config.get("refresh_token"),
            expires_in=self._auth_config.get("expires_in"),
            scope=self._auth_config.get("scopes"),
        )

    async def set_tokens(self, tokens) -> None:
        """Store tokens back into auth_config dict."""
        self._auth_config["access_token"] = tokens.access_token
        if tokens.refresh_token:
            self._auth_config["refresh_token"] = tokens.refresh_token
        if tokens.expires_in:
            import time
            self._auth_config["token_expires_at"] = int(time.time()) + tokens.expires_in

    async def get_client_info(self):
        """Return stored client info or None."""
        from mcp.shared.auth import OAuthClientInformationFull

        client_id = self._auth_config.get("client_id")
        if not client_id:
            return None
        return OAuthClientInformationFull(
            client_id=client_id,
            client_secret=self._auth_config.get("client_secret"),
        )

    async def set_client_info(self, client_info) -> None:
        """Store client info back into auth_config dict."""
        if client_info.client_id:
            self._auth_config["client_id"] = client_info.client_id
        if client_info.client_secret:
            self._auth_config["client_secret"] = client_info.client_secret


@dataclass
class AgentEvent:
    """Represents an event from agent execution."""
    type: str  # thinking, step, text, tool_use, tool_result, file, error, complete, credential_request
    data: Dict[str, Any]


class ZmeadAgent:
    """
    Zmead AI Agent built with Strands Agents framework.
    
    This agent is designed to produce tangible deliverables including:
    - Images, videos, documents, reports, and web pages
    - Code execution results
    - Web browsing and search results
    """
    
    def __init__(
        self,
        user_id: str,
        conversation_id: str,
        config: Optional[AgentConfig] = None,
        browser_event_callback: Optional[callable] = None,
        enabled_skills: Optional[List[str]] = None,
        domain_tool_names: Optional[List[str]] = None,
    ):
        """
        Initialize the Zmead Agent.

        Args:
            user_id: The user's unique identifier
            conversation_id: The conversation's unique identifier
            config: Optional agent configuration
            browser_event_callback: Optional callback for browser events
            enabled_skills: Optional list of skill names the user has enabled.
                If None, all installed skills are loaded.
            domain_tool_names: Optional list of domain tool identifiers to load.
                Derived from the ``tools`` field in enabled SKILL.md files.
                When None, the loader will compute them from enabled_skills.
        """
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.config = config or AgentConfig.from_settings()

        # Load skills and inject into system prompt
        skill_loader = SkillLoader()
        skill_metadata = skill_loader.load_metadata(enabled_skills=enabled_skills)

        # Compute domain tools from skills if not explicitly provided
        if domain_tool_names is None:
            domain_tool_names = skill_loader.get_required_domain_tools()

        self.config.system_prompt = build_system_prompt(
            base_prompt=ZMEAD_BASE_PROMPT,
            skill_metadata=skill_metadata,
            intro_prompt=ZMEAD_INTRO_PROMPT,
        )
        self._last_text_content = ""  # Track last text to avoid duplicates
        self._created_files = []  # Track files created during execution
        self.browser_event_callback = browser_event_callback

        # Initialize Bedrock client for direct API calls (S3 URI support)
        self.boto_config = BotocoreConfig(
            read_timeout=300,  # 5 minutes read timeout
            connect_timeout=60,  # 1 minute connect timeout
            retries={"max_attempts": 3, "mode": "adaptive"},
        )
        self.bedrock_client = boto3.client(
            "bedrock-runtime",
            region_name=self.config.aws_region,
            config=self.boto_config,
        )

        # Initialize the conversational model
        # Note: boto_client_config requires strands-agents >= 1.1.0
        # If timeout issues persist, they are likely network-level (VPN, firewall, region latency)
        try:
            self.model = NoPrefillBedrockModel(
                model_id=self.config.conversational_model_id,
                region_name=self.config.aws_region,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                boto_client_config=self.boto_config,
                additional_request_fields={
                    "anthropic_beta": ["context-1m-2025-08-07"]
                },
            )

            # Initialize multimodal model for document understanding (Amazon Nova)
            if self.config.use_multimodal_for_documents:
                self.multimodal_model = BedrockModel(
                    model_id=self.config.multimodal_model_id,
                    region_name=self.config.aws_region,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                    boto_client_config=self.boto_config,
                )
                logger.info(f"Multimodal model initialized: {self.config.multimodal_model_id}")
            else:
                self.multimodal_model = None

        except TypeError:
            # Fallback for older SDK versions that don't support boto_client_config
            logger.warning("boto_client_config not supported, using default timeout settings")
            self.model = NoPrefillBedrockModel(
                model_id=self.config.conversational_model_id,
                region_name=self.config.aws_region,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                additional_request_fields={
                    "anthropic_beta": ["context-1m-2025-08-07"]
                },
            )

            if self.config.use_multimodal_for_documents:
                self.multimodal_model = BedrockModel(
                    model_id=self.config.multimodal_model_id,
                    region_name=self.config.aws_region,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
            else:
                self.multimodal_model = None
        
        # Initialize tools and store browser tool reference
        self.tools, self.browser_tool = get_agent_tools(
            user_id=user_id,
            conversation_id=conversation_id,
            config=self.config,
            browser_event_callback=browser_event_callback,
            domain_tool_names=domain_tool_names,
        )
        
        # Initialize session manager for conversation memory
        self.session_manager = None
        
        # Debug: Log memory configuration
        logger.info(f"Memory config check: AGENTCORE_MEMORY_AVAILABLE={AGENTCORE_MEMORY_AVAILABLE}")
        logger.info(f"Memory config check: agentcore_memory_id='{self.config.agentcore_memory_id}'")
        logger.info(f"Memory config check: agentcore_memory_region='{self.config.agentcore_memory_region}'")
        print(f"🔍 Memory config: available={AGENTCORE_MEMORY_AVAILABLE}, id='{self.config.agentcore_memory_id}', region='{self.config.agentcore_memory_region}'")
        
        if AGENTCORE_MEMORY_AVAILABLE and self.config.agentcore_memory_id:
            try:
                # Configure AgentCore Memory with retrieval settings
                # Note: Each namespace in retrieval_config adds a network call
                # before every agent invocation. Keep minimal for low latency.
                memory_config = AgentCoreMemoryConfig(
                    memory_id=self.config.agentcore_memory_id,
                    session_id=conversation_id,  # Use conversation_id as session
                    actor_id=user_id,  # Use user_id as actor
                    retrieval_config={
                        # Single namespace: preferences + facts combined
                        # Reduces retrieval calls from 2 to 1 per message
                        "/preferences/{actorId}": RetrievalConfig(
                            top_k=5,
                            relevance_score=0.7
                        ),
                    }
                )
                
                self.session_manager = AgentCoreMemorySessionManager(
                    agentcore_memory_config=memory_config,
                    region_name=self.config.agentcore_memory_region,
                )
                logger.info(f"AgentCore Memory session manager initialized for user={user_id}, conversation={conversation_id}")
                print(f"✅ AgentCore Memory ENABLED for user={user_id}")  # Visible in console
            except Exception as e:
                logger.warning(f"Failed to initialize AgentCore Memory: {e}. Continuing without memory.")
                print(f"⚠️ AgentCore Memory FAILED: {e}")  # Visible in console
                self.session_manager = None
        else:
            if not AGENTCORE_MEMORY_AVAILABLE:
                logger.info("AgentCore Memory not available (package not installed)")
                print("❌ AgentCore Memory: package not installed")
            elif not self.config.agentcore_memory_id:
                logger.info("AgentCore Memory disabled (AGENTCORE_MEMORY_ID not configured)")
                print("❌ AgentCore Memory: AGENTCORE_MEMORY_ID not configured")
        
        # Create the Strands Agent with session manager if available
        # Use SlidingWindowConversationManager to handle token limits gracefully
        # - window_size: Keep last N messages in context
        # - should_truncate_results: Truncate large tool results instead of removing messages
        conversation_manager = SlidingWindowConversationManager(
            window_size=self.config.conversation_window_size,  # Default: 35 messages
            should_truncate_results=True,  # Truncate large tool results
            per_turn=True,  # Proactively manage context before each model call to prevent MaxTokensReachedException
        )
        
        agent_kwargs = {
            "model": self.model,
            "tools": self.tools,
            "system_prompt": self.config.system_prompt,
            "conversation_manager": conversation_manager,
        }
        if self.session_manager:
            agent_kwargs["session_manager"] = self.session_manager
        
        self.agent = Agent(**agent_kwargs)
        
        # MCP lazy async initialization
        self._mcp_initialized = False
        self._mcp_tools: List[Any] = []
        self._mcp_clients: List[Any] = []  # Track MCPClient instances for cleanup
        
        logger.info(
            f"Initialized ZmeadAgent for user={user_id}, conversation={conversation_id}, "
            f"memory_enabled={self.session_manager is not None}, "
            f"conversation_window_size={self.config.conversation_window_size}"
        )
    
    async def _initialize_mcp(self) -> None:
        """Lazy async MCP initialization. Called on first process_message.

        Connects to AgentCore Gateway for each active MCP server config,
        discovers tools via Strands MCPClient, and appends them to the agent.
        Refreshes OAuth tokens that are about to expire.
        """
        if self._mcp_initialized:
            return

        self._mcp_initialized = True

        try:
            import time
            from app.core.database import get_session_maker
            from app.services.mcp_service import MCPService
            from app.core.config import get_settings
            from app.models.mcp_server_config import MCPAuthType

            settings = get_settings()

            # Get active MCP configs from database
            session_maker = get_session_maker()
            async with session_maker() as db:
                mcp_service = MCPService(db)
                active_configs = await mcp_service.get_active_configs(self.user_id)

                if not active_configs:
                    logger.info(f"No active MCP configs for user={self.user_id}")
                    return

                logger.info(
                    f"Found {len(active_configs)} active MCP config(s) for user={self.user_id}"
                )

                # Refresh OAuth tokens that expire within 5 minutes
                for config in active_configs:
                    if config.auth_type == MCPAuthType.OAUTH:
                        auth_config = config.auth_config or {}
                        token_expires_at = auth_config.get("token_expires_at", 0)
                        if token_expires_at and token_expires_at < time.time() + 300:
                            logger.info(
                                f"Refreshing expiring OAuth token for MCP server '{config.name}'"
                            )
                            try:
                                await mcp_service.refresh_oauth_token(config.id, self.user_id)
                                # Reload config to get updated token
                                await db.refresh(config)
                            except Exception as e:
                                logger.warning(
                                    f"Failed to refresh OAuth token for '{config.name}': {e}"
                                )

                await db.commit()

            for config in active_configs:
                endpoint = config.gateway_endpoint or settings.agentcore_gateway_endpoint
                if not endpoint:
                    logger.warning(
                        f"MCP server '{config.name}' has no gateway endpoint, skipping"
                    )
                    continue

                try:
                    mcp_client = self._create_mcp_client(config, endpoint, settings)
                    # Store the client so we can clean up later
                    self._mcp_clients.append(mcp_client)
                    # Append the MCPClient as a ToolProvider to the agent's tools.
                    # Strands Agent handles lifecycle automatically when MCPClient
                    # is passed as a tool provider.
                    self.agent.tool_registry.process_tools([mcp_client])
                    logger.info(
                        f"Connected MCP server '{config.name}' via {endpoint}"
                    )
                except Exception as e:
                    logger.warning(
                        f"Failed to connect MCP server '{config.name}': {e}. "
                        "Skipping this server."
                    )

            connected = len(self._mcp_clients)
            logger.info(
                f"MCP initialization complete for user={self.user_id}: "
                f"{connected}/{len(active_configs)} server(s) connected"
            )

        except ImportError as e:
            logger.warning(f"MCP dependencies not available: {e}. Skipping MCP init.")
        except Exception as e:
            logger.error(f"MCP initialization failed: {e}", exc_info=True)

    def _create_mcp_client(self, config, endpoint: str, settings):
        """Create a Strands MCPClient for the given MCP server config.

        Uses Streamable HTTP transport with optional API key or OAuth Bearer auth.
        For OAuth servers, uses OAuthClientProvider with MCPTokenStorage so the
        MCP SDK handles automatic token refresh on 401.
        """
        from strands.tools.mcp import MCPClient
        from mcp.client.streamable_http import streamablehttp_client
        from app.models.mcp_server_config import MCPAuthType

        auth_config = config.auth_config or {}

        if config.auth_type == MCPAuthType.OAUTH and auth_config.get("access_token"):
            # Use OAuthClientProvider for automatic token refresh
            try:
                from mcp.client.auth import OAuthClientProvider
                from mcp.shared.auth import (
                    OAuthClientMetadata,
                    OAuthToken,
                    OAuthClientInformationFull,
                )

                storage = MCPTokenStorage(auth_config)
                oauth_provider = OAuthClientProvider(
                    server_url=endpoint,
                    client_metadata=OAuthClientMetadata(
                        redirect_uris=["http://localhost:5173/mcp/oauth/callback"],
                    ),
                    storage=storage,
                )
                return MCPClient(
                    lambda ep=endpoint, auth=oauth_provider: streamablehttp_client(
                        url=ep, auth=auth
                    ),
                    startup_timeout=10,
                )
            except ImportError:
                logger.warning(
                    "mcp.client.auth not available, falling back to static Bearer token"
                )
                # Fall through to static Bearer token below

            # Fallback: static Bearer token
            headers = {}
            access_token = auth_config.get("access_token")
            if access_token:
                headers["Authorization"] = f"Bearer {access_token}"
            return MCPClient(
                lambda ep=endpoint, h=headers: streamablehttp_client(
                    url=ep, headers=h
                ),
                startup_timeout=10,
            )

        # API key or no auth
        headers = {}
        if config.auth_type == MCPAuthType.OAUTH:
            access_token = auth_config.get("access_token")
            if access_token:
                headers["Authorization"] = f"Bearer {access_token}"
        else:
            api_key = auth_config.get("api_key")
            if api_key:
                header_name = auth_config.get("auth_header", "Authorization")
                if header_name.lower() == "authorization":
                    headers["Authorization"] = f"Bearer {api_key}"
                else:
                    headers[header_name] = api_key

        if headers:
            return MCPClient(
                lambda ep=endpoint, h=headers: streamablehttp_client(
                    url=ep, headers=h
                ),
                startup_timeout=10,
            )
        else:
            return MCPClient(
                lambda ep=endpoint: streamablehttp_client(url=ep),
                startup_timeout=10,
            )
    
    async def process_message(
        self,
        message: str,
        files: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncGenerator[AgentEvent, None]:
        """
        Process a user message and stream agent response events.

        Args:
            message: The user's message text
            files: Optional list of file attachments

        Yields:
            AgentEvent objects representing the agent's response stream
        """
        try:
            # Lazy MCP initialization on first message
            await self._initialize_mcp()
            
            # Performance tracking
            import time
            process_start = time.perf_counter()

            # Reset duplicate tracking for new message
            self._last_text_content = ""
            self._accumulated_text_length = 0
            if hasattr(self, '_seen_tool_use_ids'):
                self._seen_tool_use_ids.clear()

            # Check if this is a multimodal request (has files)
            is_multimodal = files and len(files) > 0
            
            if is_multimodal:
                # Multimodal path: 
                # 1. Use Nova Lite via boto3 to understand the content (supports S3 URI)
                # 2. Pass the understanding to main agent (Claude) for task execution
                logger.info("Multimodal content detected, using Nova Lite for understanding")
                
                # Prepare content with S3 URIs for Nova
                nova_content = self._prepare_input_with_s3_urls(message, files)
                
                # Check if we have valid S3 content
                if not self._content_has_s3_uris(nova_content) and isinstance(nova_content, list):
                    logger.warning("No valid S3 URIs found in multimodal content")
                    yield AgentEvent(
                        type="error",
                        data={"message": "Failed to process uploaded files. Please try again."}
                    )
                    return
                
                # Notify user that we're processing the files
                yield AgentEvent(
                    type="thinking",
                    data={"content": "Analyzing uploaded content..."}
                )
                
                # Step 1: Use Nova Lite to understand the multimodal content
                try:
                    understanding = await self._understand_multimodal_with_nova(nova_content, message)
                    logger.info(f"Nova understanding complete: {len(understanding)} chars")
                except Exception as e:
                    logger.error(f"Nova understanding failed: {e}", exc_info=True)
                    yield AgentEvent(
                        type="error",
                        data={"message": f"Failed to analyze content: {str(e)}"}
                    )
                    return
                
                # Step 2: Create enhanced prompt for main agent with the understanding
                # Include S3 URLs for reference
                file_refs = self._create_file_references(files)
                enhanced_message = f"""User uploaded files and asked: "{message}"

**File Analysis (by Nova):**
{understanding}

**File References:**
{file_refs}

Based on the above analysis, please help the user with their request. You can use your tools if needed."""

                # Step 3: Clean agent history to remove problematic multimodal content
                # The agent may have old messages with incomplete image/video/document sources
                if hasattr(self.agent, 'messages') and self.agent.messages:
                    clean_messages = []
                    for msg in self.agent.messages:
                        content = msg.get('content', [])
                        if isinstance(content, str):
                            # Pure text message, keep it
                            clean_messages.append(msg)
                        elif isinstance(content, list):
                            # Check for problematic multimodal content
                            clean_content = []
                            for item in content:
                                if isinstance(item, dict):
                                    # Skip image/video/document blocks (they cause issues)
                                    if any(k in item for k in ['image', 'video', 'document']):
                                        continue
                                    clean_content.append(item)
                                else:
                                    clean_content.append(item)
                            
                            if clean_content:
                                clean_messages.append({
                                    'role': msg.get('role'),
                                    'content': clean_content
                                })
                    
                    old_count = len(self.agent.messages)
                    self.agent.messages = clean_messages
                    logger.info(f"Cleaned agent history: {old_count} -> {len(clean_messages)} messages")

                # Step 4: Pass to main agent (Claude) for task execution
                prep_elapsed = (time.perf_counter() - process_start) * 1000
                logger.info(f"[ZmeadAgent Perf] 📝 Multimodal prep: {prep_elapsed:.1f}ms")
                logger.info("Passing understanding to main agent for task execution")

                stream_start = time.perf_counter()
                event_count = 0
                first_event_logged = False

                async for event in self.agent.stream_async(enhanced_message):
                    event_count += 1

                    # Log first event timing
                    if not first_event_logged:
                        first_event_logged = True
                        first_event_elapsed = (time.perf_counter() - stream_start) * 1000
                        total_to_first = (time.perf_counter() - process_start) * 1000
                        logger.info(f"[ZmeadAgent Perf] ⚡ Strands Agent to first event: {first_event_elapsed:.1f}ms")
                        logger.info(f"[ZmeadAgent Perf] ⏱️  Total in process_message: {total_to_first:.1f}ms")

                    if event_count <= 10:
                        logger.info(f"Agent event #{event_count}: {list(event.keys()) if event else 'None'}")

                    agent_event = self._convert_event(event)
                    if agent_event:
                        yield agent_event

                logger.info(f"Main agent processed {event_count} events")
                
                # Final pass for multimodal: Extract files from accumulated text
                if self._last_text_content:
                    logger.info(f"🔍 Final pass (multimodal): checking accumulated text for S3 URLs")
                    self._extract_and_emit_file_events(self._last_text_content)
            else:
                # Text-only path: Use Claude directly
                prep_elapsed = (time.perf_counter() - process_start) * 1000
                logger.info(f"[ZmeadAgent Perf] 📝 Text-only prep: {prep_elapsed:.1f}ms")
                logger.info("Text-only message, using Claude agent")

                stream_start = time.perf_counter()
                event_count = 0
                first_event_logged = False

                async for event in self.agent.stream_async(message):
                    event_count += 1

                    # Log first event timing
                    if not first_event_logged:
                        first_event_logged = True
                        first_event_elapsed = (time.perf_counter() - stream_start) * 1000
                        total_to_first = (time.perf_counter() - process_start) * 1000
                        logger.info(f"[ZmeadAgent Perf] ⚡ Strands Agent to first event: {first_event_elapsed:.1f}ms")
                        logger.info(f"[ZmeadAgent Perf] ⏱️  Total in process_message: {total_to_first:.1f}ms")

                    if event_count <= 10:
                        logger.info(f"Claude event #{event_count}: {list(event.keys()) if event else 'None'}")

                    agent_event = self._convert_event(event)
                    if agent_event:
                        yield agent_event

                logger.info(f"Claude processed {event_count} events")

            # Final pass: Extract files from accumulated text content
            # This catches any URLs that might have been missed in tool_result events
            if self._last_text_content:
                logger.info(f"🔍 Final pass: checking accumulated text for S3 URLs")
                self._extract_and_emit_file_events(self._last_text_content)
            
            # Log final file count before completion
            logger.info(f"📦 Final file count before completion: {len(self._created_files)}")

            # Yield file events for all detected files (for AgentCore Runtime mode)
            for file_info in self._created_files:
                logger.info(f"📤 Yielding file event: {file_info.get('name')}")
                yield AgentEvent(
                    type="file",
                    data=file_info,
                )

            # Yield completion event
            yield AgentEvent(type="complete", data={})

        except MaxTokensReachedException as e:
            # MaxTokensReachedException: agent hit output token limit during deep tool call chains
            # Recovery: truncate conversation history and retry once with a continuation prompt
            logger.warning(f"MaxTokensReachedException caught, attempting recovery: {e}")
            
            try:
                # Proactively reduce context
                self.agent.conversation_manager.reduce_context(self.agent)
                logger.info("Context reduced after MaxTokensReachedException, retrying with continuation prompt")
                
                yield AgentEvent(
                    type="thinking",
                    data={"content": "Context limit reached, continuing..."}
                )
                
                # Retry with a continuation prompt
                continuation_msg = "The previous response was cut off due to length limits. Please continue and complete the task concisely. Summarize any previous work briefly, then finish the remaining steps."
                async for event in self.agent.stream_async(continuation_msg):
                    agent_event = self._convert_event(event)
                    if agent_event:
                        yield agent_event
                
                # Yield file events and completion
                for file_info in self._created_files:
                    yield AgentEvent(type="file", data=file_info)
                yield AgentEvent(type="complete", data={})
                
            except Exception as retry_error:
                logger.error(f"Recovery after MaxTokensReachedException failed: {retry_error}", exc_info=True)
                yield AgentEvent(
                    type="error",
                    data={
                        "message": "The conversation has become too long. Please start a new conversation to continue.",
                        "error_type": "MaxTokensReached",
                    }
                )

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error processing message: {e}", exc_info=True)
            
            # Handle MaxTokensReachedException that may be wrapped in another exception
            if "MaxTokensReachedException" in error_msg or "max_tokens" in error_msg.lower():
                yield AgentEvent(
                    type="error",
                    data={
                        "message": "The conversation has become too long. Please start a new conversation to continue.",
                        "error_type": "MaxTokensReached",
                    }
                )
            else:
                yield AgentEvent(
                    type="error",
                    data={
                        "message": str(e),
                        "error_type": type(e).__name__,
                    }
                )
    
    async def _understand_multimodal_with_nova(
        self,
        content: List[Dict[str, Any]],
        user_message: str,
    ) -> str:
        """
        Use Nova Lite via boto3 to understand multimodal content.
        
        Nova supports S3 URIs directly, so we can pass S3 locations without downloading.
        
        Args:
            content: Content list with S3 URIs
            user_message: The user's original message
            
        Returns:
            Text description/understanding of the content
        """
        import asyncio
        
        # Build the understanding prompt
        understanding_prompt = f"""Please analyze the uploaded content and provide a detailed description.

User's question/request: "{user_message}"

Provide:
1. A detailed description of what you see in the uploaded content
2. Key information, text, or data extracted from the content
3. Any relevant observations that might help answer the user's question

Be thorough but concise."""

        # Ensure text is first in content (required format)
        if isinstance(content, list):
            # Check if text is already first
            has_text_first = content and isinstance(content[0], dict) and "text" in content[0]
            if not has_text_first:
                content = [{"text": understanding_prompt}] + content
            else:
                # Replace the text with our understanding prompt
                content[0] = {"text": understanding_prompt}
        
        # Prepare the request for Nova
        request = {
            "modelId": self.config.multimodal_model_id,
            "messages": [
                {
                    "role": "user",
                    "content": content,
                }
            ],
            "inferenceConfig": {
                "temperature": 0.3,  # Lower temperature for more factual analysis
                "maxTokens": 4096,
            },
            "system": [{"text": "You are an expert at analyzing images, documents, and videos. Provide detailed, accurate descriptions."}],
        }
        
        logger.info(f"Calling Nova Lite for multimodal understanding: {self.config.multimodal_model_id}")
        
        # Call Bedrock API directly (supports S3 URIs)
        def _call_nova():
            response = self.bedrock_client.converse(**request)
            return response
        
        response = await asyncio.to_thread(_call_nova)
        
        # Extract the text response
        output = response.get("output", {})
        message = output.get("message", {})
        content_blocks = message.get("content", [])
        
        understanding = ""
        for block in content_blocks:
            if "text" in block:
                understanding += block["text"]
        
        if not understanding:
            understanding = "Unable to analyze the content. Please try again or describe what you'd like to know."
        
        return understanding
    
    def _create_file_references(self, files: List[Dict[str, Any]]) -> str:
        """Create a text list of file references with S3 URLs."""
        refs = []
        for file_info in files:
            name = file_info.get("name", "unknown")
            file_type = file_info.get("type", "unknown")
            url = file_info.get("url", "")
            refs.append(f"- {name} ({file_type}): {url}")
        return "\n".join(refs) if refs else "No files"
    
    def _prepare_input_with_s3_urls(
        self,
        message: str,
        files: Optional[List[Dict[str, Any]]] = None,
    ) -> Any:
        """
        Prepare input content using S3 URLs only (no bytes).
        
        This format is:
        1. Compatible with AgentCore Memory (JSON serializable)
        2. Supported by Nova models (s3Location)
        
        Args:
            message: User's text message
            files: List of file attachments with 'url' field
            
        Returns:
            Content list with text and S3 references
        """
        if not files:
            return message
        
        content = []
        
        for file_info in files:
            file_type = file_info.get("type", "document")
            file_url = file_info.get("url")  # S3 URL
            file_name = file_info.get("name", "unknown")
            
            if not file_url:
                logger.warning(f"Skipping file without URL: {file_name}")
                continue
            
            # Extract S3 URI from URL
            s3_uri = self._extract_s3_uri(file_url)
            if not s3_uri:
                logger.warning(f"Could not extract S3 URI from: {file_url}")
                continue
            
            # Build s3Location
            s3_location = {"uri": s3_uri}
            bucket_owner = os.getenv("S3_BUCKET_OWNER")
            if bucket_owner:
                s3_location["bucketOwner"] = bucket_owner
            
            logger.info(f"Adding file to content: {file_name} -> {s3_uri}")
            
            if file_type in ["image/jpeg", "image/png", "image/gif", "image/webp"]:
                format_map = {
                    "image/jpeg": "jpeg",
                    "image/png": "png", 
                    "image/gif": "gif",
                    "image/webp": "webp",
                }
                content.append({
                    "image": {
                        "format": format_map.get(file_type, "jpeg"),
                        "source": {"s3Location": s3_location}
                    }
                })
            elif file_type in ["video/mp4", "video/webm", "video/quicktime", "video/x-msvideo"]:
                format_map = {
                    "video/mp4": "mp4",
                    "video/webm": "webm",
                    "video/quicktime": "mov",
                    "video/x-msvideo": "avi",
                }
                content.append({
                    "video": {
                        "format": format_map.get(file_type, "mp4"),
                        "source": {"s3Location": s3_location}
                    }
                })
            else:
                # Document types
                format_map = {
                    "application/pdf": "pdf",
                    "text/plain": "txt",
                    "text/csv": "csv",
                    "text/html": "html",
                    "application/json": "json",
                    "text/markdown": "md",
                    "application/msword": "doc",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
                    "application/vnd.ms-excel": "xls",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
                }
                doc_format = format_map.get(file_type, "txt")
                
                # Clean document name for Nova
                clean_name = self._clean_document_name(file_name)
                
                content.append({
                    "document": {
                        "format": doc_format,
                        "name": clean_name,
                        "source": {"s3Location": s3_location}
                    }
                })
        
        # Add text message at the beginning (required by AgentCore Memory SDK)
        content.insert(0, {"text": message})
        
        # If no files were processed, return just the message
        if len(content) == 1:
            return message
        
        return content
    
    def _clean_document_name(self, doc_name: str) -> str:
        """Clean document name to comply with Nova requirements."""
        import hashlib
        import time
        
        # Remove extension
        clean_name = doc_name.rsplit(".", 1)[0] if "." in doc_name else doc_name
        
        # Replace non-alphanumeric with underscore
        clean_name = re.sub(r'[^a-zA-Z0-9]', '_', clean_name)
        clean_name = re.sub(r'_+', '_', clean_name)
        clean_name = clean_name.strip('_')[:100]
        
        # Ensure starts with letter
        if clean_name and clean_name[0].isdigit():
            clean_name = f"doc_{clean_name}"
        
        # Generate unique name if empty
        if not clean_name or len(clean_name) < 3:
            file_hash = hashlib.md5(doc_name.encode('utf-8'), usedforsecurity=False).hexdigest()[:8]
            timestamp = str(int(time.time() * 1000))[-6:]
            clean_name = f"document_{file_hash}_{timestamp}"
        
        return clean_name
    
    def process_message_sync(
        self,
        message: str,
        files: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Process a user message synchronously.
        
        Args:
            message: The user's message text
            files: Optional list of file attachments
            
        Returns:
            The agent's response
        """
        try:
            input_content = self._prepare_input(message, files)
            response = self.agent(input_content)
            
            return {
                "success": True,
                "message": response.message,
                "stop_reason": response.stop_reason,
            }
            
        except Exception as e:
            logger.error(f"Error processing message: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__,
            }
    
    def _prepare_input(
        self,
        message: str,
        files: Optional[List[Dict[str, Any]]] = None,
    ) -> Any:
        """Prepare input content for the agent."""
        if not files:
            return message
        
        # Note: When files are present, AgentCore Memory may fail to serialize
        # the message due to bytes content. This is a known limitation.
        # The memory will still work for text-only messages.
        
        # Build multimodal content with files
        content = []
        
        for file_info in files:
            file_type = file_info.get("type", "document")
            file_data = file_info.get("data")
            file_url = file_info.get("url")  # S3 URL
            file_name = file_info.get("name", "unknown")

            # Log file processing for debugging
            logger.info(f"Processing file: name='{file_name}', type='{file_type}', has_url={file_url is not None}, has_data={file_data is not None}")

            # Skip files without data or URL
            if not file_data and not file_url:
                logger.warning(f"Skipping file without data or URL: {file_name}")
                continue
            
            if file_type in ["image/jpeg", "image/png", "image/gif", "image/webp"]:
                # Determine format from MIME type
                format_map = {
                    "image/jpeg": "jpeg",
                    "image/png": "png",
                    "image/gif": "gif",
                    "image/webp": "webp",
                }
                img_format = format_map.get(file_type, "jpeg")

                # Prefer S3 URL over bytes for better performance and no context window issues
                if file_url:
                    # Extract S3 URI from URL (https://bucket.s3.region.amazonaws.com/key -> s3://bucket/key)
                    s3_uri = self._extract_s3_uri(file_url)
                    if s3_uri:
                        logger.info(f"Using S3 URI for image: {s3_uri}")

                        # Build s3Location with optional bucketOwner
                        s3_location = {"uri": s3_uri}
                        bucket_owner = os.getenv("S3_BUCKET_OWNER")
                        if bucket_owner:
                            s3_location["bucketOwner"] = bucket_owner

                        content.append({
                            "image": {
                                "format": img_format,
                                "source": {
                                    "s3Location": s3_location
                                }
                            }
                        })
                    else:
                        logger.warning(f"Could not extract S3 URI from URL: {file_url}, falling back to bytes")
                        if file_data:
                            content.append({
                                "image": {
                                    "format": img_format,
                                    "source": {"bytes": file_data}
                                }
                            })
                elif file_data:
                    # Fallback to bytes if no URL
                    content.append({
                        "image": {
                            "format": img_format,
                            "source": {"bytes": file_data}
                        }
                    })
            elif file_type in ["video/mp4", "video/webm", "video/quicktime", "video/x-msvideo"]:
                # Amazon Nova supports video understanding
                # Determine format from MIME type
                format_map = {
                    "video/mp4": "mp4",
                    "video/webm": "webm",
                    "video/quicktime": "mov",
                    "video/x-msvideo": "avi",
                }
                video_format = format_map.get(file_type, "mp4")

                # Prefer S3 URL over bytes for better performance
                if file_url:
                    s3_uri = self._extract_s3_uri(file_url)
                    if s3_uri:
                        logger.info(f"Using S3 URI for video: {s3_uri}")

                        # Build s3Location with optional bucketOwner
                        s3_location = {"uri": s3_uri}
                        bucket_owner = os.getenv("S3_BUCKET_OWNER")
                        if bucket_owner:
                            s3_location["bucketOwner"] = bucket_owner

                        content.append({
                            "video": {
                                "format": video_format,
                                "source": {
                                    "s3Location": s3_location
                                }
                            }
                        })
                    else:
                        logger.warning(f"Could not extract S3 URI from URL: {file_url}, falling back to bytes")
                        if file_data:
                            content.append({
                                "video": {
                                    "format": video_format,
                                    "source": {"bytes": file_data}
                                }
                            })
                elif file_data:
                    # Fallback to bytes if no URL
                    content.append({
                        "video": {
                            "format": video_format,
                            "source": {"bytes": file_data}
                        }
                    })
            else:
                # Treat as document
                # Determine format from MIME type or filename
                format_map = {
                    "application/pdf": "pdf",
                    "text/plain": "txt",
                    "text/csv": "csv",
                    "text/html": "html",
                    "application/json": "json",
                    "text/markdown": "md",
                    "application/msword": "doc",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
                    "application/vnd.ms-excel": "xls",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
                }
                doc_format = format_map.get(file_type, "txt")
                doc_name = file_info.get("name", "document")

                # Clean the document name to comply with Bedrock/Nova requirements
                # Nova is stricter - use only alphanumeric and underscores, no spaces
                # Remove file extension first
                clean_name = doc_name.rsplit(".", 1)[0] if "." in doc_name else doc_name

                # Replace all non-alphanumeric characters with underscore
                clean_name = re.sub(r'[^a-zA-Z0-9]', '_', clean_name)

                # Replace multiple consecutive underscores with single underscore
                clean_name = re.sub(r'_+', '_', clean_name)

                # Remove leading/trailing underscores and limit length
                clean_name = clean_name.strip('_')[:100]

                # Ensure name starts with a letter (Nova requirement)
                if clean_name and clean_name[0].isdigit():
                    clean_name = f"doc_{clean_name}"

                # If cleaned name is empty or too short (e.g., all Chinese characters removed)
                # Generate a unique identifier to maintain file distinction
                if not clean_name or len(clean_name) < 3:
                    import hashlib
                    import time

                    # Create a short hash from original filename for uniqueness
                    file_hash = hashlib.md5(doc_name.encode('utf-8'), usedforsecurity=False).hexdigest()[:8]
                    timestamp = str(int(time.time() * 1000))[-6:]  # Last 6 digits of timestamp

                    # Use format: document_{hash}_{timestamp}
                    clean_name = f"document_{file_hash}_{timestamp}"
                    logger.info(f"Generated unique document name: '{doc_name}' -> '{clean_name}' (original name had no valid characters)")
                else:
                    logger.info(f"Document filename cleaned: '{doc_name}' -> '{clean_name}'")

                # Prefer S3 URL over bytes to avoid context window overflow
                if file_url:
                    s3_uri = self._extract_s3_uri(file_url)
                    if s3_uri:
                        logger.info(f"Using S3 URI for document: {s3_uri}")

                        # Build s3Location with optional bucketOwner
                        s3_location = {"uri": s3_uri}

                        # Add bucketOwner if specified in environment
                        bucket_owner = os.getenv("S3_BUCKET_OWNER")
                        if bucket_owner:
                            s3_location["bucketOwner"] = bucket_owner
                            logger.debug(f"Added bucketOwner: {bucket_owner}")

                        content.append({
                            "document": {
                                "format": doc_format,
                                "name": clean_name,
                                "source": {
                                    "s3Location": s3_location
                                }
                            }
                        })
                    else:
                        logger.warning(f"Could not extract S3 URI from URL: {file_url}, falling back to bytes")
                        if file_data:
                            content.append({
                                "document": {
                                    "format": doc_format,
                                    "name": clean_name,
                                    "source": {"bytes": file_data}
                                }
                            })
                elif file_data:
                    # Fallback to bytes if no URL (backwards compatibility)
                    content.append({
                        "document": {
                            "format": doc_format,
                            "name": clean_name,
                            "source": {"bytes": file_data}
                        }
                    })
        
        # Add the text message at the beginning
        # IMPORTANT: Text MUST be first in the content array because
        # AgentCore Memory SDK expects content[0]["text"] to exist
        content.insert(0, {"text": message})
        
        # If no files were successfully processed, just return the message
        if len(content) == 1:
            return message
        
        return content

    def _prepare_input_with_metadata(
        self,
        message: str,
        files: Optional[List[Dict[str, Any]]] = None,
    ) -> tuple[Any, bool]:
        """
        Prepare input content for the agent and return whether documents are present.

        Returns:
            Tuple of (input_content, has_documents)
        """
        if not files:
            return message, False

        # Track whether we have actual documents (PDF, DOCX, etc.)
        has_documents = False

        # Build multimodal content with files
        content = []

        for file_info in files:
            file_type = file_info.get("type", "document")
            file_data = file_info.get("data")

            # Skip files without data
            if not file_data:
                logger.warning(f"Skipping file without data: {file_info.get('name', 'unknown')}")
                continue

            # Check if this is a document type (not image/video)
            if file_type not in ["image/jpeg", "image/png", "image/gif", "image/webp",
                                 "video/mp4", "video/webm", "video/quicktime", "video/x-msvideo"]:
                has_documents = True
                logger.info(f"Detected document type: '{file_type}' for file: '{file_info.get('name', 'unknown')}'")

        # Log document detection result
        logger.info(f"Document detection complete: has_documents={has_documents}, total_files={len(files)}")

        # Use the original _prepare_input logic
        input_content = self._prepare_input(message, files)

        return input_content, has_documents

    async def _convert_s3_to_bytes(self, content: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Convert S3 URIs in content to bytes by downloading from S3.

        This is needed for models that don't support S3 URIs (like Claude).

        Args:
            content: Content list that may contain S3 URIs

        Returns:
            Content list with S3 URIs replaced by bytes
        """
        import boto3
        import asyncio

        s3_client = boto3.client("s3", region_name=self.config.aws_region)

        async def download_from_s3(s3_uri: str) -> bytes:
            """Download file from S3 URI."""
            # Parse s3://bucket/key
            if not s3_uri.startswith("s3://"):
                raise ValueError(f"Invalid S3 URI: {s3_uri}")

            parts = s3_uri[5:].split("/", 1)
            if len(parts) != 2:
                raise ValueError(f"Invalid S3 URI format: {s3_uri}")

            bucket, key = parts

            # Download from S3 (in thread to avoid blocking)
            def _download():
                response = s3_client.get_object(Bucket=bucket, Key=key)
                return response["Body"].read()

            return await asyncio.to_thread(_download)

        # Process each content block
        converted_content = []
        for item in content:
            if "document" in item:
                doc = item["document"]
                source = doc.get("source", {})

                if "s3Location" in source:
                    s3_uri = source["s3Location"]["uri"]
                    logger.info(f"Downloading document from S3: {s3_uri}")

                    try:
                        file_bytes = await download_from_s3(s3_uri)
                        logger.info(f"Downloaded {len(file_bytes)} bytes from S3")

                        converted_content.append({
                            "document": {
                                "format": doc.get("format"),
                                "name": doc.get("name"),
                                "source": {"bytes": file_bytes}
                            }
                        })
                    except Exception as e:
                        logger.error(f"Failed to download from S3: {e}")
                        continue
                else:
                    converted_content.append(item)

            elif "image" in item:
                img = item["image"]
                source = img.get("source", {})

                if "s3Location" in source:
                    s3_uri = source["s3Location"]["uri"]
                    logger.info(f"Downloading image from S3: {s3_uri}")

                    try:
                        file_bytes = await download_from_s3(s3_uri)
                        logger.info(f"Downloaded {len(file_bytes)} bytes from S3")

                        converted_content.append({
                            "image": {
                                "format": img.get("format"),
                                "source": {"bytes": file_bytes}
                            }
                        })
                    except Exception as e:
                        logger.error(f"Failed to download image from S3: {e}")
                        continue
                else:
                    converted_content.append(item)

            elif "video" in item:
                vid = item["video"]
                source = vid.get("source", {})

                if "s3Location" in source:
                    s3_uri = source["s3Location"]["uri"]
                    logger.info(f"Downloading video from S3: {s3_uri}")

                    try:
                        file_bytes = await download_from_s3(s3_uri)
                        logger.info(f"Downloaded {len(file_bytes)} bytes from S3")

                        converted_content.append({
                            "video": {
                                "format": vid.get("format"),
                                "source": {"bytes": file_bytes}
                            }
                        })
                    except Exception as e:
                        logger.error(f"Failed to download video from S3: {e}")
                        continue
                else:
                    converted_content.append(item)

            else:
                # Text or other content, keep as is
                converted_content.append(item)

        return converted_content

    def _extract_s3_uri(self, url: str) -> Optional[str]:
        """
        Extract S3 URI from S3 URL.

        Args:
            url: S3 URL (e.g., https://bucket.s3.region.amazonaws.com/key)

        Returns:
            S3 URI (e.g., s3://bucket/key) or None if invalid
        """
        try:
            import urllib.parse

            parsed = urllib.parse.urlparse(url)

            # Handle different S3 URL formats
            if ".s3." in parsed.netloc and ".amazonaws.com" in parsed.netloc:
                # Format: https://bucket.s3.region.amazonaws.com/key
                bucket = parsed.netloc.split(".s3.")[0]
                key = parsed.path.lstrip("/")
                # Remove query parameters if present
                if "?" in key:
                    key = key.split("?")[0]
                return f"s3://{bucket}/{key}"
            elif parsed.netloc.startswith("s3.") and ".amazonaws.com" in parsed.netloc:
                # Format: https://s3.region.amazonaws.com/bucket/key
                path_parts = parsed.path.lstrip("/").split("/", 1)
                if len(path_parts) == 2:
                    bucket, key = path_parts
                    # Remove query parameters if present
                    if "?" in key:
                        key = key.split("?")[0]
                    return f"s3://{bucket}/{key}"

            logger.warning(f"Unsupported S3 URL format: {url}")
            return None
        except Exception as e:
            logger.error(f"Failed to extract S3 URI from URL {url}: {e}")
            return None

    def _content_has_s3_uris(self, content: Any) -> bool:
        """
        Check if content contains S3 URIs.

        Args:
            content: Content to check (can be string or list)

        Returns:
            True if content contains S3 URIs
        """
        if isinstance(content, str):
            return False

        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict):
                    # Check for s3Location in image, video, or document
                    for media_type in ["image", "video", "document"]:
                        if media_type in item:
                            source = item[media_type].get("source", {})
                            if "s3Location" in source:
                                return True
        return False

    async def _check_media_limits(
        self,
        content: List[Dict[str, Any]],
    ) -> tuple[bool, int, str]:
        """
        Check if media content exceeds Nova processing limits.

        Based on AWS official limits (S3 URI method):

        Documents (PDF/DOCX):
        - Max 5 documents
        - Total size ≤ 2 GB
        - Context window: 1M tokens (conservative: 800K for input)
        - Token estimation: ~2,560 tokens per 8.5×11" PDF page

        Images (PNG/JPEG/GIF/WebP):
        - Max 1000 images
        - Total size ≤ 2 GB

        Videos (MP4/MOV/MKV/WebM/FLV/MPEG/MPG/WMV/3GP):
        - Max 1 video
        - Size ≤ 1 GB

        Args:
            content: Message content to check

        Returns:
            Tuple of (is_too_large, estimated_tokens, strategy)
            - is_too_large: True if content exceeds safe threshold
            - estimated_tokens: Estimated input tokens
            - strategy: Recommended handling strategy
        """
        import boto3

        # AWS official limits (S3 URI)
        MAX_DOCUMENTS = 5
        MAX_IMAGES = 1000
        MAX_VIDEOS = 1

        MAX_DOCUMENT_SIZE_GB = 2    # All documents total
        MAX_IMAGE_SIZE_GB = 2       # All images total
        MAX_VIDEO_SIZE_GB = 1       # Per video

        MAX_CONTEXT_TOKENS = 1_000_000  # 1M tokens
        TOKENS_PER_PAGE = 2560

        # Conservative thresholds
        SAFE_MAX_TOKENS = 800_000  # Leave 200K for response

        # Counters
        total_estimated_tokens = 0
        doc_count = 0
        image_count = 0
        video_count = 0
        doc_size_mb = 0
        image_size_mb = 0
        video_size_mb = 0

        s3_client = boto3.client("s3", region_name=self.config.aws_region)

        for item in content:
            # Check documents
            if "document" in item:
                doc_count += 1
                doc = item["document"]
                source = doc.get("source", {})

                if "s3Location" in source:
                    s3_uri = source["s3Location"]["uri"]
                    doc_format = doc.get("format", "").lower()

                    try:
                        parts = s3_uri[5:].split("/", 1)
                        if len(parts) == 2:
                            bucket, key = parts
                            response = s3_client.head_object(Bucket=bucket, Key=key)
                            file_size_mb = response["ContentLength"] / (1024 * 1024)
                            doc_size_mb += file_size_mb

                            # Estimate tokens for PDF/DOCX
                            if doc_format in ["pdf", "docx"]:
                                estimated_pages = int(file_size_mb * 10)

                                # Get exact page count for smaller PDFs
                                if doc_format == "pdf" and file_size_mb < 50:
                                    try:
                                        import PyPDF2
                                        import io
                                        import asyncio

                                        def get_pdf_pages():
                                            obj = s3_client.get_object(Bucket=bucket, Key=key)
                                            pdf_bytes = obj["Body"].read()
                                            reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
                                            return len(reader.pages)

                                        estimated_pages = await asyncio.to_thread(get_pdf_pages)
                                    except:
                                        pass

                                estimated_tokens = estimated_pages * TOKENS_PER_PAGE
                                total_estimated_tokens += estimated_tokens

                                logger.info(
                                    f"Document: {doc_format.upper()}, "
                                    f"{file_size_mb:.1f} MB, {estimated_pages} pages, "
                                    f"~{estimated_tokens:,} tokens"
                                )

                    except Exception as e:
                        logger.error(f"Failed to check document: {e}")

            # Check images
            elif "image" in item:
                image_count += 1
                img = item["image"]
                source = img.get("source", {})

                if "s3Location" in source:
                    s3_uri = source["s3Location"]["uri"]

                    try:
                        parts = s3_uri[5:].split("/", 1)
                        if len(parts) == 2:
                            bucket, key = parts
                            response = s3_client.head_object(Bucket=bucket, Key=key)
                            file_size_mb = response["ContentLength"] / (1024 * 1024)
                            image_size_mb += file_size_mb

                            logger.info(f"Image: {file_size_mb:.1f} MB")

                    except Exception as e:
                        logger.error(f"Failed to check image: {e}")

            # Check videos
            elif "video" in item:
                video_count += 1
                video = item["video"]
                source = video.get("source", {})

                if "s3Location" in source:
                    s3_uri = source["s3Location"]["uri"]

                    try:
                        parts = s3_uri[5:].split("/", 1)
                        if len(parts) == 2:
                            bucket, key = parts
                            response = s3_client.head_object(Bucket=bucket, Key=key)
                            file_size_mb = response["ContentLength"] / (1024 * 1024)
                            video_size_mb += file_size_mb

                            logger.info(f"Video: {file_size_mb:.1f} MB")

                    except Exception as e:
                        logger.error(f"Failed to check video: {e}")

        # Summary log
        logger.info(
            f"Media summary: {doc_count} docs ({doc_size_mb:.1f} MB), "
            f"{image_count} images ({image_size_mb:.1f} MB), "
            f"{video_count} videos ({video_size_mb:.1f} MB), "
            f"~{total_estimated_tokens:,} tokens"
        )

        # Check limits - Documents
        if doc_count > MAX_DOCUMENTS:
            return True, total_estimated_tokens, f"Document count exceeded ({doc_count}/{MAX_DOCUMENTS})"

        if doc_size_mb > (MAX_DOCUMENT_SIZE_GB * 1024):
            return True, total_estimated_tokens, f"Total document size exceeded ({doc_size_mb/1024:.1f}GB/{MAX_DOCUMENT_SIZE_GB}GB)"

        # Check limits - Images
        if image_count > MAX_IMAGES:
            return True, total_estimated_tokens, f"Image count exceeded ({image_count}/{MAX_IMAGES})"

        if image_size_mb > (MAX_IMAGE_SIZE_GB * 1024):
            return True, total_estimated_tokens, f"Total image size exceeded ({image_size_mb/1024:.1f}GB/{MAX_IMAGE_SIZE_GB}GB)"

        # Check limits - Videos
        if video_count > MAX_VIDEOS:
            return True, total_estimated_tokens, f"Video count exceeded ({video_count}/{MAX_VIDEOS}, max 1)"

        if video_size_mb > (MAX_VIDEO_SIZE_GB * 1024):
            return True, total_estimated_tokens, f"Video size exceeded ({video_size_mb/1024:.1f}GB/{MAX_VIDEO_SIZE_GB}GB)"

        # Check token limit (conservative: 800K for input)
        if total_estimated_tokens > SAFE_MAX_TOKENS:
            return True, total_estimated_tokens, "Extract first 30 pages of text for processing"

        # All checks passed
        return False, total_estimated_tokens, "direct"

    async def _check_pdf_compatibility(
        self,
        content: List[Dict[str, Any]],
    ) -> tuple[bool, str, List[str]]:
        """
        Check if PDF documents are compatible with Nova's requirements.

        Nova does NOT support:
        - PDFs with CMYK color profile images
        - PDFs with SVG images

        Args:
            content: Message content with documents

        Returns:
            Tuple of (has_issues, issue_description, issue_details)
        """
        import boto3
        import asyncio

        issues = []
        has_cmyk = False
        has_svg = False

        s3_client = boto3.client("s3", region_name=self.config.aws_region)

        for item in content:
            if "document" not in item:
                continue

            doc = item["document"]
            source = doc.get("source", {})
            doc_format = doc.get("format", "").lower()

            # Only check PDFs
            if doc_format != "pdf":
                continue

            if "s3Location" not in source:
                continue

            s3_uri = source["s3Location"]["uri"]

            try:
                parts = s3_uri[5:].split("/", 1)
                if len(parts) != 2:
                    continue

                bucket, key = parts

                def check_pdf_content():
                    """Download and analyze PDF for unsupported content."""
                    nonlocal has_cmyk, has_svg

                    obj = s3_client.get_object(Bucket=bucket, Key=key)
                    pdf_bytes = obj["Body"].read()

                    # Method 1: Quick scan of raw PDF bytes for indicators
                    pdf_text = pdf_bytes[:100000].decode('latin-1', errors='ignore')

                    # Check for CMYK color space indicators
                    cmyk_indicators = ['/DeviceCMYK', '/ICCBased', 'CMYK']
                    for indicator in cmyk_indicators:
                        if indicator in pdf_text:
                            has_cmyk = True
                            issues.append(f"Detected CMYK color mode ({indicator})")
                            break

                    # Check for SVG indicators
                    svg_indicators = ['<svg', '/Subtype /Image', 'SVG']
                    # Note: SVG in PDF is rare, but check anyway
                    if '<svg' in pdf_text.lower():
                        has_svg = True
                        issues.append("Detected SVG image")

                    # Method 2: Use PyPDF2 for deeper analysis (if available)
                    try:
                        import PyPDF2
                        import io

                        reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))

                        # Check first few pages for image color spaces
                        for page_num, page in enumerate(reader.pages[:5]):
                            if '/Resources' in page:
                                resources = page['/Resources']
                                if '/XObject' in resources:
                                    xobjects = resources['/XObject']
                                    if hasattr(xobjects, 'get_object'):
                                        xobjects = xobjects.get_object()
                                    for obj_name in xobjects:
                                        try:
                                            xobj = xobjects[obj_name]
                                            if hasattr(xobj, 'get_object'):
                                                xobj = xobj.get_object()
                                            if '/ColorSpace' in xobj:
                                                cs = str(xobj['/ColorSpace'])
                                                if 'CMYK' in cs.upper():
                                                    has_cmyk = True
                                                    if f"Page {page_num+1} contains CMYK image" not in issues:
                                                        issues.append(f"Page {page_num+1} contains CMYK image")
                                        except:
                                            pass
                    except Exception as e:
                        logger.debug(f"PyPDF2 deep analysis failed: {e}")

                    return has_cmyk, has_svg, issues

                await asyncio.to_thread(check_pdf_content)

            except Exception as e:
                logger.error(f"Failed to check PDF compatibility: {e}")

        # Determine result
        if has_cmyk or has_svg:
            issue_desc = "PDF contains content unsupported by Nova"
            if has_cmyk:
                issue_desc += " (CMYK color mode)"
            if has_svg:
                issue_desc += " (SVG image)"
            return True, issue_desc, issues

        return False, "", []

    async def _extract_text_from_large_doc(
        self,
        content: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Extract text from large documents for processing with Claude.

        Args:
            content: Message content with document

        Returns:
            Modified content with text instead of document
        """
        import boto3
        import asyncio

        converted_content = []

        for item in content:
            if "document" in item:
                doc = item["document"]
                source = doc.get("source", {})
                doc_name = doc.get("name", "document")

                if "s3Location" in source:
                    s3_uri = source["s3Location"]["uri"]
                    doc_format = doc.get("format", "").lower()

                    try:
                        # Download from S3
                        parts = s3_uri[5:].split("/", 1)
                        if len(parts) == 2:
                            bucket, key = parts

                            s3_client = boto3.client("s3", region_name=self.config.aws_region)

                            def download_and_extract():
                                obj = s3_client.get_object(Bucket=bucket, Key=key)
                                pdf_bytes = obj["Body"].read()

                                # Extract text using PyPDF2
                                import PyPDF2
                                import io

                                reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
                                text = ""

                                # Extract from first 30 pages (balance between content and tokens)
                                max_pages = min(30, len(reader.pages))

                                for i, page in enumerate(reader.pages[:max_pages]):
                                    text += f"\n\n--- Page {i+1} ---\n\n"
                                    text += page.extract_text()

                                if len(reader.pages) > max_pages:
                                    text += f"\n\n... (remaining {len(reader.pages) - max_pages} pages omitted)"

                                return text, len(reader.pages)

                            extracted_text, total_pages = await asyncio.to_thread(download_and_extract)

                            logger.info(f"Extracted text from PDF: {total_pages} total pages, used first 30")

                            # Replace document with text
                            converted_content.append({
                                "text": f"[Document: {doc_name}, {total_pages} pages]\n\n{extracted_text}"
                            })

                    except Exception as e:
                        logger.error(f"Failed to extract text from document: {e}")
                        converted_content.append({
                            "text": f"⚠️ Failed to extract document content: {doc_name}"
                        })
                else:
                    # No S3 location, keep as is
                    converted_content.append(item)
            else:
                # Not a document, keep as is
                converted_content.append(item)

        return converted_content

    async def _call_bedrock_direct(
        self,
        content: List[Dict[str, Any]],
        model_id: str,
    ) -> AsyncGenerator[AgentEvent, None]:
        """
        Call Bedrock Converse API directly with S3 URIs.

        This bypasses the Strands framework to support S3 locations,
        which the framework doesn't yet support.

        Args:
            content: Message content with S3 URIs
            model_id: Bedrock model ID to use

        Yields:
            AgentEvent objects representing the response stream
        """
        try:
            logger.info(f"Calling Bedrock directly with S3 URIs using model: {model_id}")

            # Prepare the request
            request = {
                "modelId": model_id,
                "messages": [
                    {
                        "role": "user",
                        "content": content,
                    }
                ],
                "inferenceConfig": {
                    "temperature": self.config.temperature,
                    "maxTokens": min(self.config.max_tokens, 4096),  # Nova has lower limit
                },
            }

            # Add system prompt (use simplified version for Nova)
            if "nova" in model_id.lower():
                # Nova has stricter limits on system prompts
                simplified_prompt = "You are Zmead, an AI assistant that helps users with tasks and creates deliverables."
                request["system"] = [{"text": simplified_prompt}]
                logger.debug("Using simplified system prompt for Nova model")
            else:
                request["system"] = [{"text": self.config.system_prompt}]
                logger.debug("Using full system prompt for non-Nova model")

            # Debug: Log the full request structure (with data masking)
            debug_request = {
                "modelId": model_id,
                "messages": [],
                "system": [{"text": self.config.system_prompt[:200] + "..." if len(self.config.system_prompt) > 200 else self.config.system_prompt}],
                "inferenceConfig": request["inferenceConfig"],
            }

            # Debug content blocks
            debug_messages_content = []
            for item in content:
                if "document" in item:
                    doc = item["document"]
                    debug_item = {
                        "document": {
                            "format": doc.get("format"),
                            "name": doc.get("name"),
                            "source": {}
                        }
                    }
                    if "s3Location" in doc.get("source", {}):
                        debug_item["document"]["source"] = {
                            "s3Location": doc["source"]["s3Location"]
                        }
                    elif "bytes" in doc.get("source", {}):
                        debug_item["document"]["source"] = {
                            "bytes": f"<{len(doc['source']['bytes'])} bytes>"
                        }
                    debug_messages_content.append(debug_item)
                elif "image" in item:
                    debug_messages_content.append({"image": {"format": item["image"].get("format"), "source": "..."}})
                elif "video" in item:
                    debug_messages_content.append({"video": {"format": item["video"].get("format"), "source": "..."}})
                elif "text" in item:
                    text = item["text"]
                    debug_messages_content.append({"text": text[:100] + "..." if len(text) > 100 else text})

            debug_request["messages"] = [{"role": "user", "content": debug_messages_content}]

            logger.info(f"Bedrock request structure:")
            logger.info(json.dumps(debug_request, indent=2, ensure_ascii=False))

            # Validate S3 buckets (Bedrock needs access)
            allowed_buckets = [settings.S3_BUCKET_NAME]  # Add your buckets here
            for item in content:
                if "document" in item or "image" in item or "video" in item:
                    media_type = "document" if "document" in item else ("image" if "image" in item else "video")
                    source = item[media_type].get("source", {})
                    if "s3Location" in source:
                        s3_uri = source["s3Location"]["uri"]
                        bucket = s3_uri.split("/")[2] if s3_uri.startswith("s3://") else None
                        if bucket and bucket not in allowed_buckets:
                            logger.warning(
                                f"S3 bucket '{bucket}' may not be accessible by Bedrock. "
                                f"Allowed buckets: {allowed_buckets}. "
                                f"Add IAM permissions for Bedrock to access this bucket."
                            )

                        # Log the full S3 details for debugging
                        logger.info(f"S3 document details: bucket={bucket}, uri={s3_uri}")

                        # Verify the document name format for Nova
                        if media_type == "document":
                            doc_name = item["document"].get("name", "")
                            doc_format = item["document"].get("format", "")
                            logger.info(f"Document: name='{doc_name}', format='{doc_format}'")

            # Call Bedrock Converse Stream API
            response = self.bedrock_client.converse_stream(**request)

            # Stream events
            stream = response.get("stream")
            if not stream:
                logger.error("No stream in Bedrock response")
                return

            for event in stream:
                # Handle content block delta (text chunks)
                if "contentBlockDelta" in event:
                    delta = event["contentBlockDelta"]["delta"]
                    if "text" in delta:
                        text_content = delta["text"]
                        if text_content:
                            yield AgentEvent(
                                type="text",
                                data={"content": text_content}
                            )

                # Handle metadata (completion reason, usage, etc.)
                elif "metadata" in event:
                    metadata = event["metadata"]
                    logger.debug(f"Bedrock metadata: {metadata}")

                # Handle errors
                elif "internalServerException" in event or "validationException" in event:
                    error_type = "internalServerException" if "internalServerException" in event else "validationException"
                    error_msg = event[error_type].get("message", "Unknown error")
                    logger.error(f"Bedrock error: {error_msg}")
                    yield AgentEvent(
                        type="error",
                        data={
                            "message": error_msg,
                            "error_type": error_type,
                        }
                    )

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error calling Bedrock directly: {e}", exc_info=True)

            # Provide more helpful error messages for common issues
            user_message = error_msg
            if "validationException" in error_msg.lower() or "invalid input" in error_msg.lower():
                user_message = (
                    f"Document processing failed: {error_msg}\n\n"
                    "Possible causes:\n"
                    "1. PDF contains unsupported content (CMYK colors or SVG images)\n"
                    "2. S3 bucket permission issue — Bedrock cannot access the file\n"
                    "3. Invalid document format\n\n"
                    "Suggestion: Try re-uploading the file, or use a different document format."
                )

            yield AgentEvent(
                type="error",
                data={
                    "message": user_message,
                    "error_type": type(e).__name__,
                }
            )

    def _convert_event(self, event: Dict[str, Any]) -> Optional[AgentEvent]:
        """Convert a Strands event to an AgentEvent."""
        if not event:
            return None
        
        # Log event for debugging (only log keys to avoid huge logs)
        logger.debug(f"Strands event keys: {list(event.keys())}")
        
        # Handle different event types from Strands
        
        # Reasoning/thinking events
        if "reasoning" in event:
            return AgentEvent(
                type="thinking",
                data={"content": event.get("reasoning", "")}
            )
        
        # Event loop lifecycle events - useful for tracking progress
        if event.get("init_event_loop"):
            return AgentEvent(
                type="thinking",
                data={"content": "Initializing..."}
            )
        
        if event.get("start_event_loop"):
            return AgentEvent(
                type="step",
                data={"step_name": "Processing", "content": "Starting new processing cycle"}
            )
        
        # Tool use events - Strands uses "current_tool_use" for active tool
        # Only emit once per tool (track by toolUseId)
        if "current_tool_use" in event:
            tool_use = event["current_tool_use"]
            tool_name = tool_use.get("name", "")
            tool_use_id = tool_use.get("toolUseId", "")
            
            # Skip if no tool name or if we've already seen this tool_use_id
            if not tool_name:
                return None
            
            # Track seen tool_use_ids to avoid duplicates
            if not hasattr(self, '_seen_tool_use_ids'):
                self._seen_tool_use_ids = set()
            
            if tool_use_id and tool_use_id in self._seen_tool_use_ids:
                return None  # Skip duplicate
            
            if tool_use_id:
                self._seen_tool_use_ids.add(tool_use_id)
            
            return AgentEvent(
                type="tool_use",
                data={
                    "tool_name": tool_name,
                    "tool_input": tool_use.get("input", {}),
                    "tool_use_id": tool_use_id,
                }
            )
        
        # Also handle "tool_use" key for backwards compatibility
        if "tool_use" in event:
            tool_use = event["tool_use"]
            tool_use_id = tool_use.get("toolUseId", "")
            
            # Track seen tool_use_ids to avoid duplicates
            if not hasattr(self, '_seen_tool_use_ids'):
                self._seen_tool_use_ids = set()
            
            if tool_use_id and tool_use_id in self._seen_tool_use_ids:
                return None  # Skip duplicate
            
            if tool_use_id:
                self._seen_tool_use_ids.add(tool_use_id)
            
            return AgentEvent(
                type="tool_use",
                data={
                    "tool_name": tool_use.get("name", ""),
                    "tool_input": tool_use.get("input", {}),
                    "tool_use_id": tool_use_id,
                }
            )
        
        # Tool result events
        if "tool_result" in event:
            tool_result = event["tool_result"]
            tool_use_id = tool_result.get("toolUseId", "")
            
            # Clear from seen set so the tool can be used again
            if hasattr(self, '_seen_tool_use_ids') and tool_use_id:
                self._seen_tool_use_ids.discard(tool_use_id)
            
            # Check if tool result contains file information and emit file event
            content = tool_result.get("content", [])
            
            # Log the raw content for debugging
            logger.info(f"🔍 Tool result received - tool_use_id: {tool_use_id}")
            logger.info(f"🔍 Tool result content type: {type(content)}")
            if isinstance(content, list) and content:
                logger.info(f"🔍 Tool result content[0] type: {type(content[0])}")
                if isinstance(content[0], dict):
                    logger.info(f"🔍 Tool result content[0] keys: {list(content[0].keys())}")
            logger.info(f"🔍 Tool result content preview: {str(content)[:500]}...")
            
            self._extract_and_emit_file_events(content)
            
            return AgentEvent(
                type="tool_result",
                data={
                    "tool_use_id": tool_use_id,
                    "status": tool_result.get("status", "success"),
                    "content": content,
                }
            )
        
        # Tool stream events (for tools that stream output)
        if "tool_stream_event" in event:
            stream_event = event["tool_stream_event"]
            return AgentEvent(
                type="step",
                data={
                    "step_name": stream_event.get("tool_use", {}).get("name", ""),
                    "content": stream_event.get("data", ""),
                }
            )
        
        # Text content events
        if "data" in event:
            text_content = event.get("data", "")
            # Skip empty content
            if not text_content:
                return None
            # Skip if this is duplicate content (Strands may send same text multiple times)
            # Use a more robust check: track accumulated text length
            if not hasattr(self, '_accumulated_text_length'):
                self._accumulated_text_length = 0
            
            # If we receive the same text chunk that would result in duplicate content, skip it
            if text_content == self._last_text_content:
                logger.debug(f"Skipping duplicate text chunk: {text_content[:50]}...")
                return None
            
            self._last_text_content = text_content
            self._accumulated_text_length += len(text_content)
            return AgentEvent(
                type="text",
                data={"content": text_content}
            )
        
        # Completion event
        if event.get("complete"):
            # Clear tracking state
            if hasattr(self, '_seen_tool_use_ids'):
                self._seen_tool_use_ids.clear()
            return AgentEvent(
                type="complete",
                data={"stopped": False}
            )
        
        # Force stop event
        if event.get("force_stop"):
            # Clear tracking state
            if hasattr(self, '_seen_tool_use_ids'):
                self._seen_tool_use_ids.clear()
            return AgentEvent(
                type="complete",
                data={
                    "stopped": True,
                    "reason": event.get("force_stop_reason", "unknown")
                }
            )
        
        # Skip 'message' events as they duplicate 'data' events
        # The 'message' event contains the full accumulated text which we already have
        # from streaming 'data' events
        # BUT we should still check for tool results in the message content
        if "message" in event:
            message = event["message"]
            message_content = message.get("content", [])
            
            # Log message event for debugging
            logger.info(f"🔍 Message event received")
            logger.info(f"🔍 Message content type: {type(message_content)}")
            
            # Check if message contains tool_result blocks
            if isinstance(message_content, list):
                for item in message_content:
                    if isinstance(item, dict):
                        # Check for toolResult in message content
                        if "toolResult" in item:
                            tool_result = item["toolResult"]
                            result_content = tool_result.get("content", [])
                            logger.info(f"🔍 Found toolResult in message: {str(result_content)[:300]}...")
                            self._extract_and_emit_file_events(result_content)
                        # Also check for text that might contain URLs
                        elif "text" in item:
                            text = item["text"]
                            logger.info(f"🔍 Found text in message: {text[:200]}...")
                            self._extract_and_emit_file_events(text)
            
            return None
        
        return None
    
    def _extract_and_emit_file_events(self, content: Any) -> None:
        """
        Extract file information from tool result content and store for later emission.
        
        Parses tool results to detect created files (images, videos, documents, webpages)
        and stores them for the streaming handler to pick up.
        """
        logger.info(f"_extract_and_emit_file_events called with content type: {type(content)}")
        logger.info(f"_extract_and_emit_file_events content preview: {str(content)[:500]}...")
        
        if not content:
            logger.debug("Content is empty, skipping file extraction")
            return
        
        # Initialize file storage if not exists
        if not hasattr(self, '_created_files'):
            self._created_files = []
            logger.info("Initialized _created_files list")
        
        # Convert content to string for parsing
        content_str = ""
        if isinstance(content, str):
            content_str = content
            logger.info(f"Content is string, length: {len(content)}")
        elif isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and "text" in item:
                    content_str += item["text"] + "\n"
                elif isinstance(item, str):
                    content_str += item + "\n"
            logger.debug(f"Content converted from list: {content_str[:200]}..." if len(content_str) > 200 else f"Content converted from list: {content_str}")
        elif isinstance(content, dict) and "text" in content:
            content_str = content["text"]
            logger.debug(f"Content is dict with text: {content_str[:200]}..." if len(content_str) > 200 else f"Content is dict with text: {content_str}")
        
        if not content_str:
            logger.debug("No content string to parse")
            return
        
        logger.info(f"Parsing content for S3 URLs, content length: {len(content_str)}")
        
        # Parse for S3 URLs and file information
        # Pattern to match S3 URLs - support both path-style and virtual-hosted-style URLs
        s3_url_patterns = [
            # Virtual-hosted style: https://bucket.s3.region.amazonaws.com/key
            r'https://[a-zA-Z0-9.-]+\.s3\.[a-zA-Z0-9-]+\.amazonaws\.com/[^\s\)\"\'\<\>]+',
            # Path style: https://s3.region.amazonaws.com/bucket/key
            r'https://s3\.[a-zA-Z0-9-]+\.amazonaws\.com/[a-zA-Z0-9.-]+/[^\s\)\"\'\<\>]+',
        ]
        
        urls = []
        for pattern in s3_url_patterns:
            found_urls = re.findall(pattern, content_str)
            urls.extend(found_urls)
            if found_urls:
                logger.info(f"Found {len(found_urls)} URLs with pattern: {pattern[:50]}...")
        
        # Remove duplicates while preserving order
        urls = list(dict.fromkeys(urls))
        
        logger.info(f"Found {len(urls)} unique S3 URLs in content")
        
        for url in urls:
            # Clean URL - remove trailing punctuation that might have been captured
            url = url.rstrip('.,;:')
            
            # Determine file type from URL or content context
            file_type = "document"
            filename = url.split("/")[-1].split("?")[0]  # Remove query params
            
            # Detect type from extension
            ext = filename.lower().split(".")[-1] if "." in filename else ""
            if ext in ["png", "jpg", "jpeg", "gif", "webp"]:
                file_type = "image"
            elif ext in ["mp4", "webm", "mov", "avi"]:
                file_type = "video"
            elif ext in ["html", "htm"]:
                file_type = "webpage"
            elif ext in ["pdf", "doc", "docx", "txt", "md", "csv", "xlsx", "xls"]:
                file_type = "document"
            
            # Check if we already have this file
            if any(f.get("url") == url for f in self._created_files):
                logger.debug(f"Skipping duplicate URL: {url}")
                continue
            
            # Store file info
            file_info = {
                "id": filename.split(".")[0] if "." in filename else filename,
                "name": filename,
                "type": file_type,
                "url": url,
                "preview_url": url if file_type == "image" else None,
                "size": 0,  # Size unknown from URL
            }
            self._created_files.append(file_info)
            logger.info(f"✅ Detected file from tool result: {filename} ({file_type}) - URL: {url[:80]}...")
        
        logger.info(f"Total files detected so far: {len(self._created_files)}")
    
    def get_created_files(self) -> List[Dict[str, Any]]:
        """Get list of files created during this agent execution."""
        files = getattr(self, '_created_files', [])
        logger.info(f"📦 get_created_files() called - returning {len(files)} files")
        for f in files:
            logger.info(f"  - {f.get('name')} ({f.get('type')}): {f.get('url', '')[:80]}...")
        return files
    
    async def stop(self) -> None:
        """Stop the current agent execution and clean up MCP connections."""
        logger.info(f"Stopping agent for conversation={self.conversation_id}")

        # Clean up MCP client connections
        for client in self._mcp_clients:
            try:
                if hasattr(client, '__exit__'):
                    client.__exit__(None, None, None)
            except Exception as e:
                logger.debug(f"Error closing MCP client: {e}")
        self._mcp_clients.clear()
    
    async def stop_browser_session(self) -> None:
        """Stop the browser session if active."""
        if self.browser_tool and hasattr(self.browser_tool, 'stop_session'):
            try:
                self.browser_tool.stop_session()
                logger.info(f"Browser session stopped for conversation={self.conversation_id}")
            except Exception as e:
                logger.warning(f"Error stopping browser session: {e}", exc_info=True)
                raise
    
    def get_conversation_history(self) -> List[Dict[str, Any]]:
        """Get the conversation history from the agent."""
        return self.agent.messages if hasattr(self.agent, 'messages') else []
    
    def clear_conversation(self) -> None:
        """Clear the conversation history."""
        if hasattr(self.agent, 'messages'):
            self.agent.messages.clear()
