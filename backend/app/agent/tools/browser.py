"""
Browser Tool for Zmead AI Agent.
Uses AgentCoreBrowser from strands_tools.browser for browser automation.
Falls back to SimpleBrowser when AgentCore is not available.

Based on official AWS AgentCore Browser documentation:
- Uses AgentCoreBrowser from strands_tools.browser
- Uses browser_session context manager from bedrock_agentcore.tools.browser_client
- Generates DCV Live View URL using generate_live_view_url()
- Emits browser events for frontend visualization
"""

import logging
import asyncio
import os
from typing import Dict, Any, Optional, Literal, Callable
from datetime import datetime
from strands import tool

logger = logging.getLogger(__name__)


class SimpleBrowser:
    """Simple HTTP-based browser fallback when AgentCore is not available."""
    
    def __init__(self):
        self.current_url = None
        self.current_content = None
        self.current_title = None
    
    def browser(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute browser action."""
        import urllib.request
        import urllib.error
        
        action = params.get("action")
        
        if action == "navigate":
            url = params.get("url", "")
            try:
                # Validate URL scheme to prevent file:// access (B310)
                parsed = urllib.parse.urlparse(url)
                if parsed.scheme not in ('http', 'https'):
                    return {"error": f"Unsupported URL scheme: {parsed.scheme}"}
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; ZmeadBot/1.0)"}
                )
                with urllib.request.urlopen(req, timeout=30) as response:  # nosec B310  # nosemgrep: dynamic-urllib-use-detected — URL scheme validated above
                    html = response.read().decode("utf-8", errors="ignore")
                    self.current_url = url
                    self.current_content = self._extract_text(html)
                    self.current_title = self._extract_title(html)
                    return {
                        "title": self.current_title,
                        "content": self.current_content[:2000],
                        "url": url,
                    }
            except urllib.error.HTTPError as e:
                return {
                    "error": f"HTTP {e.code}: {e.reason}",
                    "url": url,
                    "error_type": "http_error",
                }
            except urllib.error.URLError as e:
                return {
                    "error": f"Connection failed: {e.reason}",
                    "url": url,
                    "error_type": "connection_error",
                }
            except TimeoutError:
                return {
                    "error": "Request timed out after 30 seconds",
                    "url": url,
                    "error_type": "timeout",
                }
            except Exception as e:
                return {
                    "error": str(e),
                    "url": url,
                    "error_type": "unknown",
                }
        
        elif action == "get_content":
            return {
                "content": self.current_content or "",
                "url": self.current_url or "",
                "title": self.current_title or "",
            }
        
        elif action == "screenshot":
            return {
                "screenshot": "",
                "content_summary": self._generate_summary(self.current_content or ""),
                "message": "Visual screenshot not available in fallback mode",
            }
        
        elif action in ["click", "fill"]:
            return {
                "status": "simulated",
                "message": f"Action '{action}' simulated in fallback mode",
            }
        
        return {"error": f"Unknown action: {action}"}
    
    def _extract_text(self, html: str) -> str:
        """Extract text content from HTML."""
        import re
        html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<[^>]+>', ' ', html)
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    
    def _extract_title(self, html: str) -> str:
        """Extract title from HTML."""
        import re
        match = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
        return match.group(1).strip() if match else ""

    def _generate_summary(self, content: str) -> str:
        """Generate a summary of page content."""
        if not content:
            return "Empty page"
        summary = content[:500]
        if len(content) > 500:
            summary += "..."
        return summary


class BrowserTool:
    """
    Browser automation tool using AgentCoreBrowser from strands_tools.browser.
    
    Uses the official AgentCore Browser pattern:
    1. AgentCoreBrowser from strands_tools.browser for browser operations
    2. browser_session context manager for session lifecycle
    3. generate_live_view_url() for DCV streaming URL
    4. Event emission for frontend visualization
    
    Falls back to SimpleBrowser when AgentCore is unavailable.
    """
    
    def __init__(
        self,
        region: str = "us-west-2",
        user_id: str = "",
        conversation_id: str = "",
        credential_callback: Optional[Callable] = None,
        event_callback: Optional[Callable] = None,
        use_agentcore: Optional[bool] = None,
    ):
        """
        Initialize the Browser tool.
        
        Args:
            region: AWS region for AgentCore services
            user_id: User identifier for context
            conversation_id: Conversation identifier
            credential_callback: Callback function for credential requests
            event_callback: Async callback for browser events
            use_agentcore: Whether to use AgentCore (None = use env var, default True)
        """
        self.region = region
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.credential_callback = credential_callback
        self.event_callback = event_callback
        
        # AgentCore Browser state
        self._browser_client = None  # BrowserClient for live view URL and CDP connection
        self._playwright = None  # Playwright instance
        self._browser = None  # Playwright browser connected via CDP
        self._context = None  # Browser context
        self._page = None  # Current page
        self._browser_session_name: Optional[str] = None  # Session name for tracking
        self._live_view_url: Optional[str] = None  # DCV presigned URL (wss://)
        self._viewer_url: Optional[str] = None  # Local viewer server URL
        self._console_live_view_url: Optional[str] = None  # AWS Console URL
        self._viewer_server = None  # BrowserViewerServer instance
        self._session_id = None
        self._session_active = False
        self._using_agentcore = False
        
        # Fallback browser
        self._fallback_browser = None
        
        # Current page state
        self._current_url = None
        self._current_title = None
        
        # Credential handling
        self._pending_credential_request = None
        
        # Determine use_agentcore from env var or default to True
        if use_agentcore is None:
            env_value = os.environ.get("USE_AGENTCORE_BROWSER", "true")
            self.use_agentcore = env_value.lower() in ("true", "1", "yes")
        else:
            self.use_agentcore = use_agentcore
        
        logger.info(f"BrowserTool initialized: use_agentcore={self.use_agentcore}, region={region}")
    
    async def _emit_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit a browser event to the callback with timeout protection."""
        logger.info(f"🔔 _emit_event called: type={event_type}, has_callback={self.event_callback is not None}")
        if self.event_callback:
            event = {
                "type": event_type,
                "data": data,
                "timestamp": datetime.utcnow().isoformat(),
            }
            logger.info(f"🔔 Emitting event: {event_type}, data_keys={list(data.keys())}")
            if event_type == "browser_session_started":
                logger.info(f"🔔 Event data: session_id={data.get('session_id')}, dcv_stream_url={data.get('dcv_stream_url')[:80] if data.get('dcv_stream_url') else None}...")
            try:
                if asyncio.iscoroutinefunction(self.event_callback):
                    # Add timeout protection to prevent hanging
                    await asyncio.wait_for(
                        self.event_callback(event),
                        timeout=5.0  # 5 second timeout
                    )
                    logger.info(f"✅ Event emitted successfully: {event_type}")
                else:
                    self.event_callback(event)
                    logger.info(f"✅ Event emitted successfully (sync): {event_type}")
            except asyncio.TimeoutError:
                logger.warning(f"Event callback timed out for event type: {event_type}")
            except Exception as e:
                logger.error(f"Error in event callback for {event_type}: {e}")
        else:
            logger.warning(f"⚠️ No event_callback set, event not emitted: {event_type}")

    async def _ensure_initialized(self) -> None:
        """
        Ensure browser session is initialized (lazy initialization).
        
        This method:
        1. Creates browser_session context manager
        2. Calls generate_live_view_url() to get DCV presigned URL
        3. Initializes AgentCoreBrowser
        4. Emits browser_session_started event with live_view_url
        
        Falls back to SimpleBrowser if AgentCore is unavailable.
        """
        if self._session_active:
            return
        
        # Try AgentCore first if enabled
        if self.use_agentcore:
            success = await self._initialize_agentcore_browser()
            if success:
                return
        
        # Fall back to SimpleBrowser
        await self._initialize_fallback_browser()
    
    async def _initialize_agentcore_browser(self) -> bool:
        """
        Initialize AgentCore Browser using BrowserClient directly with Playwright.
        
        Uses the pattern:
        1. Create BrowserClient directly from bedrock_agentcore
        2. Start a browser session with BrowserClient.start()
        3. Generate live view URL from the same BrowserClient
        4. Connect Playwright to the same session via CDP
        
        This ensures the live view URL corresponds to the SAME session used for browser operations.
        
        Returns:
            True if AgentCore Browser initialized successfully, False otherwise
        """
        try:
            from bedrock_agentcore.tools.browser_client import BrowserClient
            from playwright.async_api import async_playwright
            import uuid
            
            logger.info("Initializing AgentCore Browser with BrowserClient + Playwright...")
            
            # Step 1: Create BrowserClient directly - this gives us control over the session
            self._browser_client = BrowserClient(region=self.region)
            
            # Step 2: Start a browser session
            self._session_id = self._browser_client.start(
                identifier="aws.browser.v1",
                name=f"zmead-{self.user_id or 'anonymous'}-{uuid.uuid4().hex[:8]}",
                session_timeout_seconds=3600,  # 1 hour
            )
            logger.info(f"Browser session started: {self._session_id}")
            
            # Step 3: Generate live view URL from the same BrowserClient (presigned, 5-minute expiry)
            # The URL is already in the correct format for DCV SDK
            self._live_view_url = self._browser_client.generate_live_view_url(expires=300)
            logger.info(f"Got DCV Live View URL: {self._live_view_url[:80] if self._live_view_url else 'None'}...")

            # Log full URL for debugging (careful with sensitive data in production)
            if self._live_view_url:
                from urllib.parse import urlparse, parse_qs
                parsed = urlparse(self._live_view_url)
                query_params = parse_qs(parsed.query)
                logger.info(f"🔍 DCV URL breakdown:")
                logger.info(f"  Scheme: {parsed.scheme}")
                logger.info(f"  Host: {parsed.netloc}")
                logger.info(f"  Path: {parsed.path}")
                logger.info(f"  Query params: {list(query_params.keys())}")
                if 'X-Amz-Date' in query_params:
                    logger.info(f"  X-Amz-Date: {query_params['X-Amz-Date'][0]}")
                if 'X-Amz-Expires' in query_params:
                    logger.info(f"  X-Amz-Expires: {query_params['X-Amz-Expires'][0]} seconds")
            
            # Step 4: Get CDP connection details from the same BrowserClient
            cdp_url, cdp_headers = self._browser_client.generate_ws_headers()
            logger.info(f"CDP URL: {cdp_url}")
            
            # Step 5: Connect Playwright to the AgentCore browser via CDP
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.connect_over_cdp(
                endpoint_url=cdp_url,
                headers=cdp_headers
            )
            logger.info("Playwright connected to AgentCore browser via CDP")
            
            # Step 6: Get the default context and create a page
            if not self._browser.contexts:
                raise RuntimeError("No browser contexts available after CDP connection")
            
            self._context = self._browser.contexts[0]
            self._page = await self._context.new_page()
            logger.info("Browser page created")
            
            # Generate a session name for internal tracking
            short_uuid = str(uuid.uuid4()).replace('-', '')[:20]
            self._browser_session_name = f"zmead-{short_uuid}"
            
            self._session_active = True
            self._using_agentcore = True
            
            # Step 7: Disable BrowserViewerServer - use direct DCV SDK integration instead
            # BrowserViewerServer has caching issues with multiple sessions sharing port 8765
            # Frontend will use DCV SDK directly via dcv_stream_url
            logger.info("BrowserViewerServer disabled - frontend will use DCV SDK directly")
            self._viewer_url = None
            self._viewer_server = None
            
            # Log AWS Console URL for admin reference only (not sent to frontend)
            self._console_live_view_url = (
                f"https://{self.region}.console.aws.amazon.com/bedrock-agentcore/"
                f"browser/aws.browser.v1/session/{self._session_id}"
            )
            logger.info(f"AWS Console Live View URL (admin only): {self._console_live_view_url}")
            logger.info(f"DCV Presigned URL: {self._live_view_url[:80] if self._live_view_url else 'None'}...")
            
            # Emit session started event with viewer URL and DCV presigned URL
            # viewer_url: Local viewer server URL for iframe embedding (dev only)
            # dcv_stream_url: DCV presigned WebSocket URL for direct streaming
            # In production, viewer_url will be None - frontend should show action timeline only
            # or implement direct DCV SDK integration
            live_view_available = self._viewer_url is not None
            await self._emit_event("browser_session_started", {
                "session_id": self._session_id,
                "viewer_url": self._viewer_url,  # Local viewer server URL (for iframe, dev only)
                "dcv_stream_url": self._live_view_url,  # DCV presigned URL (wss://)
                "console_url": self._console_live_view_url,  # AWS Console URL (requires login)
                "live_view_available": live_view_available,
                "mode": "agentcore",
                "message": "AgentCore Browser connected." if live_view_available else "AgentCore Browser connected (live view not available in production - view actions in timeline).",
            })
            
            logger.info(f"✓ AgentCore Browser initialized")
            logger.info(f"  Session ID: {self._session_id}")
            logger.info(f"  Browser Session Name: {self._browser_session_name}")
            logger.info(f"  Live View URL: {self._live_view_url[:80]}...")
            
            return True
            
        except ImportError as e:
            logger.info(f"AgentCore SDK not available: {e}")
            await self._emit_event("browser_initialization_error", {
                "error_type": "import_error",
                "error": str(e),
                "message": "AgentCore SDK not installed. Install with: pip install strands-agents-tools bedrock-agentcore",
                "fallback": "SimpleBrowser",
            })
            return False
        except Exception as e:
            error_msg = str(e)
            error_type = type(e).__name__
            
            # Check for IAM permission errors and provide clear guidance
            if "AccessDeniedException" in error_msg or "not authorized" in error_msg.lower():
                permission_name = None
                if "StartBrowserSession" in error_msg:
                    permission_name = "bedrock-agentcore:StartBrowserSession"
                    logger.error(
                        "IAM Permission Error: Missing 'bedrock-agentcore:StartBrowserSession' permission. "
                        "See backend/app/agent/IAM_PERMISSIONS.md for required IAM policy."
                    )
                elif "ConnectBrowserLiveViewStream" in error_msg:
                    permission_name = "bedrock-agentcore:ConnectBrowserLiveViewStream"
                    logger.error(
                        "IAM Permission Error: Missing 'bedrock-agentcore:ConnectBrowserLiveViewStream' permission. "
                        "This is required for DCV Live View URL generation. "
                        "See backend/app/agent/IAM_PERMISSIONS.md for required IAM policy."
                    )
                else:
                    logger.error(
                        f"IAM Permission Error: {error_msg}. "
                        "Ensure your IAM role/user has the required AgentCore Browser permissions. "
                        "See backend/app/agent/IAM_PERMISSIONS.md for the complete IAM policy."
                    )
                
                # Emit detailed permission error event for frontend awareness
                await self._emit_event("browser_permission_error", {
                    "error_type": "iam_permission",
                    "error": error_msg,
                    "permission": permission_name,
                    "message": "IAM permissions insufficient for AgentCore Browser. Falling back to SimpleBrowser.",
                    "documentation": "See backend/app/agent/IAM_PERMISSIONS.md for required permissions.",
                    "fallback": "SimpleBrowser",
                })
            elif "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                logger.error(f"Connection timeout: {error_msg}")
                await self._emit_event("browser_initialization_error", {
                    "error_type": "timeout",
                    "error": error_msg,
                    "message": "Connection to AgentCore Browser timed out. Check network connectivity and AWS region.",
                    "fallback": "SimpleBrowser",
                })
            elif "region" in error_msg.lower() or "endpoint" in error_msg.lower():
                logger.error(f"Region/endpoint error: {error_msg}")
                await self._emit_event("browser_initialization_error", {
                    "error_type": "region_error",
                    "error": error_msg,
                    "message": f"Invalid AWS region '{self.region}' or AgentCore not available in this region.",
                    "fallback": "SimpleBrowser",
                })
            else:
                logger.warning(f"Failed to initialize AgentCore Browser ({error_type}): {e}")
                await self._emit_event("browser_initialization_error", {
                    "error_type": error_type,
                    "error": error_msg,
                    "message": f"AgentCore Browser initialization failed: {error_msg}",
                    "fallback": "SimpleBrowser",
                })
            
            # Clean up partial initialization
            await self._cleanup_agentcore()
            return False
    
    async def _initialize_fallback_browser(self) -> None:
        """Initialize SimpleBrowser as fallback."""
        if self._fallback_browser is None:
            logger.info("Using SimpleBrowser fallback (no live view available)")
            self._fallback_browser = SimpleBrowser()
            self._session_active = True
            self._using_agentcore = False

            # Emit fallback mode event with detailed information
            await self._emit_event("browser_fallback_mode", {
                "mode": "fallback",
                "message": "Using HTTP-based browser (no live view available).",
                "capabilities": {
                    "navigate": True,
                    "get_content": True,
                    "live_view": False,
                    "screenshots": False,
                    "interactive": False,
                },
            })

    async def _recover_browser_session(self) -> bool:
        """
        Attempt to recover from an unresponsive browser session with timeout protection.

        Returns:
            True if recovery successful, False otherwise
        """
        logger.warning("Attempting to recover unresponsive browser session...")

        try:
            # Emit recovery started event
            await self._emit_event("browser_recovery", {
                "status": "started",
                "message": "Detected unresponsive browser session, attempting recovery..."
            })

            # Clean up current session (with timeouts built into _cleanup_agentcore)
            logger.info("Step 1/4: Cleaning up old browser session...")
            await self._cleanup_agentcore()
            logger.info("✓ Step 1/4: Cleanup completed")

            # Reset session state
            logger.info("Step 2/4: Resetting session state...")
            self._session_active = False
            self._page = None
            self._context = None
            self._browser = None
            self._playwright = None
            self._browser_client = None
            logger.info("✓ Step 2/4: Session state reset")

            # Wait a moment for cleanup to complete
            logger.info("Step 3/4: Waiting for cleanup to settle...")
            await asyncio.sleep(1)
            logger.info("✓ Step 3/4: Wait completed")

            # Try to reinitialize with timeout (60 seconds should be enough)
            logger.info("Step 4/4: Reinitializing browser session...")
            try:
                success = await asyncio.wait_for(
                    self._initialize_agentcore_browser(),
                    timeout=60.0
                )
            except asyncio.TimeoutError:
                logger.error("Browser reinitialization timed out after 60 seconds")
                success = False

            if success:
                logger.info("✓ Step 4/4: Browser session recovered successfully")
                await self._emit_event("browser_recovery", {
                    "status": "success",
                    "message": "Browser session recovered successfully"
                })
                return True
            else:
                logger.error("✗ Step 4/4: Failed to recover browser session, will use fallback")
                await self._emit_event("browser_recovery", {
                    "status": "failed",
                    "message": "Failed to recover browser session, falling back to SimpleBrowser"
                })
                await self._initialize_fallback_browser()
                return False

        except Exception as e:
            logger.error(f"Error during browser recovery: {e}", exc_info=True)
            await self._emit_event("browser_recovery", {
                "status": "error",
                "error": str(e),
                "message": f"Recovery failed: {e}"
            })
            # Try fallback as last resort
            try:
                logger.info("Attempting to initialize fallback browser...")
                await self._initialize_fallback_browser()
                logger.info("✓ Fallback browser initialized")
            except Exception as fallback_error:
                logger.error(f"Failed to initialize fallback browser: {fallback_error}")
            return False


    async def _cleanup_agentcore(self) -> None:
        """Clean up AgentCore Browser and Playwright resources with timeout protection."""
        try:
            logger.info("Starting AgentCore cleanup...")

            # Stop viewer server first (non-async, should be fast)
            if self._viewer_server:
                try:
                    logger.debug("Stopping viewer server...")
                    self._viewer_server.stop()
                    logger.info("✓ Stopped viewer server")
                except Exception as e:
                    logger.warning(f"Error stopping viewer server: {e}")
                self._viewer_server = None

            # Close Playwright page with timeout
            if self._page:
                try:
                    logger.debug("Closing Playwright page with 3s timeout...")
                    await asyncio.wait_for(self._page.close(), timeout=3.0)
                    logger.info("✓ Closed Playwright page")
                except asyncio.TimeoutError:
                    logger.warning("Timeout closing Playwright page (3s) - forcing cleanup")
                except Exception as e:
                    logger.warning(f"Error closing Playwright page: {e}")
                self._page = None

            # Close Playwright context with timeout
            if self._context:
                try:
                    logger.debug("Closing Playwright context with 3s timeout...")
                    await asyncio.wait_for(self._context.close(), timeout=3.0)
                    logger.info("✓ Closed Playwright context")
                except asyncio.TimeoutError:
                    logger.warning("Timeout closing Playwright context (3s) - forcing cleanup")
                except Exception as e:
                    logger.warning(f"Error closing Playwright context: {e}")
                self._context = None

            # Close Playwright browser with timeout
            if self._browser:
                try:
                    logger.debug("Closing Playwright browser with 3s timeout...")
                    await asyncio.wait_for(self._browser.close(), timeout=3.0)
                    logger.info("✓ Closed Playwright browser")
                except asyncio.TimeoutError:
                    logger.warning("Timeout closing Playwright browser (3s) - forcing cleanup")
                except Exception as e:
                    logger.warning(f"Error closing Playwright browser: {e}")
                self._browser = None

            # Stop Playwright with timeout
            if self._playwright:
                try:
                    logger.debug("Stopping Playwright with 3s timeout...")
                    await asyncio.wait_for(self._playwright.stop(), timeout=3.0)
                    logger.info("✓ Stopped Playwright")
                except asyncio.TimeoutError:
                    logger.warning("Timeout stopping Playwright (3s) - forcing cleanup")
                except Exception as e:
                    logger.warning(f"Error stopping Playwright: {e}")
                self._playwright = None

            # Stop BrowserClient session (should be fast, but add timeout just in case)
            if self._browser_client:
                try:
                    logger.debug("Stopping BrowserClient session with 5s timeout...")
                    # BrowserClient.stop() is synchronous, so we run it in executor
                    loop = asyncio.get_event_loop()
                    await asyncio.wait_for(
                        loop.run_in_executor(None, self._browser_client.stop),
                        timeout=5.0
                    )
                    logger.info(f"✓ Stopped BrowserClient session: {self._session_id}")
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout stopping BrowserClient session (5s) - forcing cleanup")
                except Exception as e:
                    logger.warning(f"Error stopping BrowserClient: {e}")
                self._browser_client = None

            self._browser_session_name = None
            self._using_agentcore = False

            logger.info("✓ AgentCore cleanup completed")

        except Exception as e:
            logger.error(f"Error during AgentCore cleanup: {e}", exc_info=True)

    @tool
    async def navigate(self, url: str) -> str:
        """
        Navigate to a URL in the browser.
        
        Use this tool to open a web page. The browser will load the page
        and you can then interact with it using other browser tools.
        
        Args:
            url: The URL to navigate to (must start with http:// or https://)
        
        Returns:
            A string describing the navigation result with page title and content preview.
        """
        # Ensure URL has protocol
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        
        try:
            # Run async navigation directly (Strands supports async tools)
            result = await asyncio.wait_for(
                self._navigate_impl(url),
                timeout=120.0  # 2 min timeout for navigation
            )
            return result
        except asyncio.TimeoutError:
            logger.error(f"Navigate operation timed out after 120 seconds for URL: {url}")
            return f"Error: Navigate operation timed out after 120 seconds for URL '{url}'"
        except Exception as e:
            logger.error(f"Navigation error: {e}", exc_info=True)
            # Emit error event
            try:
                await self._emit_event("browser_action", {
                    "action": "navigate",
                    "target": url,
                    "status": "error",
                    "error": str(e),
                })
            except Exception:
                pass
            return f"Error navigating to {url}: {str(e)}"
    
    async def _navigate_impl(self, url: str) -> str:
        """Async implementation of navigate."""
        # Ensure browser is initialized
        await self._ensure_initialized()
        
        # Emit action started event
        await self._emit_event("browser_action", {
            "action": "navigate",
            "target": url,
            "status": "started",
        })
        
        if self._using_agentcore and self._page:
            # Use Playwright page directly for navigation
            try:
                # First, verify browser connection is still responsive
                try:
                    logger.debug("Checking browser connection health before navigation...")
                    await asyncio.wait_for(
                        self._page.evaluate("() => document.readyState"),
                        timeout=2.0
                    )
                    logger.debug("Browser connection is responsive")
                except Exception as health_error:
                    logger.warning(f"Browser connection health check failed before navigation: {health_error}")

                    # Attempt to recover the browser session
                    logger.warning("Browser appears unresponsive before navigation, attempting recovery...")
                    recovery_success = await self._recover_browser_session()

                    if not recovery_success:
                        raise Exception(f"Browser connection unresponsive and recovery failed: {health_error}")

                    # If recovery successful, continue with navigation
                    logger.info("Browser recovered, continuing with navigation")
                    if not self._page:
                        raise Exception("Browser recovered but no page available")

                # Navigate and wait for DOM content loaded (faster than full load)
                # Amazon and other heavy sites may timeout waiting for all resources
                logger.info(f"Navigating to {url} with 60s timeout")
                response = await asyncio.wait_for(
                    self._page.goto(url, wait_until="domcontentloaded", timeout=60000),
                    timeout=65.0  # Extra buffer beyond Playwright timeout
                )
                
                # Wait a bit for any JavaScript redirects to complete
                await asyncio.sleep(1)
                
                # Get page info with error handling for navigation context changes
                title = ""
                content = ""
                final_url = url
                
                # Try to get the final URL after any redirects
                try:
                    final_url = self._page.url
                except Exception:
                    pass
                
                # Try to get title with retries
                for attempt in range(3):
                    try:
                        title = await self._page.title()
                        break
                    except Exception as e:
                        if attempt < 2:
                            await asyncio.sleep(0.5)
                        else:
                            logger.warning(f"Could not get page title after 3 attempts: {e}")
                
                # Try to get content
                try:
                    content = await self._page.inner_text("body")
                except Exception as e:
                    logger.warning(f"Could not get page content: {e}")
                    content = ""
                
                self._current_url = final_url
                self._current_title = title
                
                # Emit action completed event
                await self._emit_event("browser_action", {
                    "action": "navigate",
                    "target": url,
                    "status": "completed",
                    "title": title,
                    "final_url": final_url,
                })
                
                # Truncate content for response
                content_preview = content[:500] if content else ""
                return f"Successfully navigated to {final_url}\nTitle: {title}\nContent preview: {content_preview}"
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Playwright navigation error: {e}", exc_info=True)
                await self._emit_event("browser_action", {
                    "action": "navigate",
                    "target": url,
                    "status": "error",
                    "error": error_msg,
                })
                return f"Error navigating to {url}: {error_msg}"
        else:
            # Use fallback browser
            try:
                result = self._fallback_browser.browser({
                    "action": "navigate",
                    "url": url,
                })
                
                # Check for errors in result
                if "error" in result:
                    error_msg = result.get("error", "Unknown error")
                    error_type = result.get("error_type", "unknown")
                    await self._emit_event("browser_action", {
                        "action": "navigate",
                        "target": url,
                        "status": "error",
                        "error": error_msg,
                        "error_type": error_type,
                    })
                    return f"Error navigating to {url}: {error_msg}"
                
                title = str(result.get("title", "") or "")
                content_preview = str(result.get("content", "") or "")[:500]
                self._current_url = url
                self._current_title = title
                
                # Emit action completed event
                await self._emit_event("browser_action", {
                    "action": "navigate",
                    "target": url,
                    "status": "completed",
                    "title": title,
                })
                
                return f"Successfully navigated to {url}\nTitle: {title}\nContent preview: {content_preview}"
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Fallback browser navigation error: {e}", exc_info=True)
                await self._emit_event("browser_action", {
                    "action": "navigate",
                    "target": url,
                    "status": "error",
                    "error": error_msg,
                })
                return f"Error navigating to {url}: {error_msg}"
    
    def _extract_text_from_html(self, html: str) -> str:
        """Extract text content from HTML."""
        import re
        html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<[^>]+>', ' ', html)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    @tool
    async def click(self, selector: str) -> str:
        """
        Click an element on the page.
        
        Use this tool to click buttons, links, or other interactive elements.
        Provide a CSS selector or text content to identify the element.
        
        Args:
            selector: CSS selector or text content of the element to click
        
        Returns:
            A string describing the click result.
        """
        try:
            result = await asyncio.wait_for(
                self._click_impl(selector),
                timeout=30.0
            )
            return result
        except asyncio.TimeoutError:
            logger.error(f"Click operation timed out after 30 seconds for selector: {selector}")
            return f"Error: Click operation timed out after 30 seconds for selector '{selector}'"
        except Exception as e:
            logger.error(f"Click error: {e}", exc_info=True)
            try:
                await self._emit_event("browser_action", {
                    "action": "click",
                    "target": selector,
                    "status": "error",
                    "error": str(e),
                })
            except Exception:
                pass
            return f"Error clicking element '{selector}': {str(e)}"
    
    async def _click_impl(self, selector: str) -> str:
        """Async implementation of click."""
        # Ensure browser is initialized
        await self._ensure_initialized()

        # Emit action started event
        await self._emit_event("browser_action", {
            "action": "click",
            "target": selector,
            "status": "started",
        })

        if self._using_agentcore and self._page:
            # Use Playwright page directly for click
            try:
                # Check browser health before clicking
                try:
                    logger.debug("Checking browser connection health before click...")
                    await asyncio.wait_for(
                        self._page.evaluate("() => document.readyState"),
                        timeout=2.0
                    )
                    logger.debug("Browser connection is responsive")
                except Exception as health_error:
                    logger.warning(f"Browser connection health check failed before click: {health_error}")

                    # Attempt to recover the browser session
                    logger.warning("Browser appears unresponsive before click, attempting recovery...")
                    recovery_success = await self._recover_browser_session()

                    if not recovery_success:
                        raise Exception(f"Browser connection unresponsive and recovery failed: {health_error}")

                    # If recovery successful, continue with click
                    logger.info("Browser recovered, continuing with click")
                    if not self._page:
                        raise Exception("Browser recovered but no page available")

                logger.info(f"Executing click for selector: {selector}")

                # Strategy 1: Try force click first (most reliable for hidden/covered elements)
                try:
                    logger.debug(f"Strategy 1: Force click for {selector}")
                    await asyncio.wait_for(
                        self._page.click(selector, timeout=5000, force=True),
                        timeout=6.0
                    )
                    logger.info(f"✓ Click completed successfully (force) for: {selector}")

                    await self._emit_event("browser_action", {
                        "action": "click",
                        "target": selector,
                        "status": "completed",
                    })
                    return f"Successfully clicked element: {selector}"

                except Exception as force_error:
                    logger.warning(f"Strategy 1 (force) failed: {str(force_error)[:100]}")

                    # Strategy 2: JavaScript click (last resort)
                    try:
                        logger.debug(f"Strategy 2: JavaScript click for {selector}")
                        js_click = """
                            (selector) => {
                                const element = document.querySelector(selector);
                                if (!element) {
                                    throw new Error('Element not found: ' + selector);
                                }
                                element.click();
                                return 'JS click success';
                            }
                        """
                        await asyncio.wait_for(
                            self._page.evaluate(js_click, selector),
                            timeout=3.0
                        )
                        logger.info(f"✓ Click completed successfully (JavaScript) for: {selector}")

                        await self._emit_event("browser_action", {
                            "action": "click",
                            "target": selector,
                            "status": "completed",
                            "method": "javascript",
                        })
                        return f"Successfully clicked element: {selector}"

                    except Exception as js_error:
                        logger.warning(f"All click strategies failed for {selector}")
                        logger.warning(f"  - Force: {str(force_error)[:80]}")
                        logger.warning(f"  - JavaScript: {str(js_error)[:80]}")
                        raise Exception(
                            f"Click failed for '{selector}'. Element may not exist. "
                            f"Error: {str(js_error)}"
                        )
            except asyncio.TimeoutError:
                error_msg = f"Click operation timed out (asyncio) for selector: {selector}"
                logger.error(error_msg)
                await self._emit_event("browser_action", {
                    "action": "click",
                    "target": selector,
                    "status": "failed",
                    "error": error_msg,
                })
                return f"Error: {error_msg}"
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Playwright click error: {e}", exc_info=True)
                await self._emit_event("browser_action", {
                    "action": "click",
                    "target": selector,
                    "status": "error",
                    "error": error_msg,
                })
                return f"Error clicking element '{selector}': {error_msg}"
        else:
            # Use fallback browser
            self._fallback_browser.browser({
                "action": "click",
                "selector": selector,
            })
            
            # Emit action completed event
            await self._emit_event("browser_action", {
                "action": "click",
                "target": selector,
                "status": "completed",
            })
            
            return f"Successfully clicked element: {selector} (simulated in fallback mode)"
    
    @tool
    async def fill(self, selector: str, value: str) -> str:
        """
        Fill a form field with text.
        
        Use this tool to enter text into input fields, textareas, or
        other form elements. Provide a CSS selector to identify the field.
        
        Args:
            selector: CSS selector of the input field
            value: The text to enter into the field
        
        Returns:
            A string describing the fill result.
        """
        try:
            result = await asyncio.wait_for(
                self._fill_impl(selector, value),
                timeout=30.0
            )
            return result
        except asyncio.TimeoutError:
            logger.error(f"Fill operation timed out after 30 seconds for selector: {selector}")
            return f"Error: Fill operation timed out after 30 seconds for selector '{selector}'"
        except Exception as e:
            logger.error(f"Fill error: {e}", exc_info=True)
            try:
                await self._emit_event("browser_action", {
                    "action": "fill",
                    "target": selector,
                    "status": "error",
                    "error": str(e),
                })
            except Exception:
                pass
            return f"Error filling field '{selector}': {str(e)}"
    
    async def _fill_impl(self, selector: str, value: str) -> str:
        """Async implementation of fill."""
        logger.info(f"Starting fill operation for selector: {selector}")

        # Ensure browser is initialized
        try:
            logger.debug("Ensuring browser is initialized...")
            await self._ensure_initialized()
            logger.debug("Browser initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize browser: {e}", exc_info=True)
            return f"Error initializing browser: {str(e)}"

        # Mask sensitive value for event (don't expose actual input)
        masked_value = "***" if value else ""

        # Emit action started event
        logger.debug("Emitting fill started event...")
        await self._emit_event("browser_action", {
            "action": "fill",
            "target": selector,
            "value": masked_value,
            "status": "started",
        })
        logger.debug("Fill started event emitted")

        if self._using_agentcore and self._page:
            # Use Playwright page directly for fill
            try:
                logger.info(f"Executing Playwright fill for selector: {selector}")

                # First, verify the browser connection is still responsive
                try:
                    logger.debug("Checking browser connection health...")
                    await asyncio.wait_for(
                        self._page.evaluate("() => document.readyState"),
                        timeout=2.0
                    )
                    logger.debug("Browser connection is responsive")
                except Exception as health_error:
                    logger.warning(f"Browser connection health check failed: {health_error}")

                    # Attempt to recover the browser session
                    logger.warning("Browser appears unresponsive, attempting recovery...")
                    recovery_success = await self._recover_browser_session()

                    if not recovery_success:
                        raise Exception(f"Browser connection unresponsive and recovery failed: {health_error}")

                    # If recovery successful, continue with the operation
                    logger.info("Browser recovered, continuing with fill operation")
                    if not self._page:
                        raise Exception("Browser recovered but no page available")

                # For AgentCore Browser, try JavaScript-based fill first
                try:
                    # Method 1: Try JavaScript-based fill with smart selector fallback
                    logger.debug("Attempting JavaScript-based fill with smart selector fallback")
                    js_code = """
                        (args) => {
                            const selector = args[0];
                            const value = args[1];
                            
                            // Try the exact selector first
                            let element = document.querySelector(selector);
                            let usedFallback = false;
                            
                            // If not found, try smart fallback for any selector
                            if (!element) {
                                // Try finding any visible text-like input as fallback
                                const fallbackSelectors = [
                                    'input[type="search"]',
                                    'input[type="text"]',
                                    'input[name*="search"]',
                                    'input[name*="query"]',
                                    'input[id*="search"]',
                                    'input[placeholder*="search" i]',
                                    'input[placeholder*="Search" i]',
                                    'input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="checkbox"]):not([type="radio"]):not([type="file"])',
                                    'textarea',
                                    '[contenteditable="true"]'
                                ];
                                
                                for (const fallback of fallbackSelectors) {
                                    try {
                                        const candidates = document.querySelectorAll(fallback);
                                        for (const candidate of candidates) {
                                            // Check if element is visible and interactable
                                            const rect = candidate.getBoundingClientRect();
                                            const style = window.getComputedStyle(candidate);
                                            if (rect.width > 0 && rect.height > 0 && 
                                                style.display !== 'none' && 
                                                style.visibility !== 'hidden' &&
                                                !candidate.disabled &&
                                                !candidate.readOnly) {
                                                element = candidate;
                                                usedFallback = true;
                                                break;
                                            }
                                        }
                                    } catch (e) {
                                        // Invalid selector, skip
                                    }
                                    if (element) break;
                                }
                            }
                            
                            if (!element) {
                                // Provide helpful error with available inputs
                                const inputs = document.querySelectorAll('input, textarea, [contenteditable]');
                                const inputInfo = Array.from(inputs).slice(0, 5).map(el => {
                                    const type = el.getAttribute('type') || el.tagName.toLowerCase();
                                    const name = el.getAttribute('name') || '';
                                    const id = el.getAttribute('id') || '';
                                    const placeholder = el.getAttribute('placeholder') || '';
                                    return `${el.tagName}[type=${type}${name ? ',name=' + name : ''}${id ? ',id=' + id : ''}${placeholder ? ',placeholder=' + placeholder : ''}]`;
                                });
                                throw new Error('Element not found: ' + selector + '. Available inputs: ' + (inputInfo.length ? inputInfo.join(', ') : 'none visible'));
                            }
                            
                            // Handle contenteditable elements differently
                            if (element.getAttribute('contenteditable') === 'true') {
                                element.textContent = value;
                            } else {
                                element.value = value;
                            }
                            element.dispatchEvent(new Event('input', { bubbles: true }));
                            element.dispatchEvent(new Event('change', { bubbles: true }));
                            return usedFallback ? 'JS fill success (used fallback selector)' : 'JS fill success';
                        }
                    """

                    result = await asyncio.wait_for(
                        self._page.evaluate(js_code, [selector, value]),
                        timeout=3.0
                    )
                    logger.info(f"JavaScript fill completed successfully: {result}")
                except asyncio.TimeoutError:
                    error_msg = "JavaScript fill timed out after 3 seconds"
                    logger.warning(f"{error_msg}, falling back to Playwright fill")
                    try:
                        logger.debug(f"Attempting Playwright fill with force=True, timeout=5000ms")
                        await asyncio.wait_for(
                            self._page.fill(selector, value, timeout=5000, force=True),
                            timeout=8.0
                        )
                        logger.info(f"Playwright fill completed successfully for: {selector}")
                    except asyncio.TimeoutError:
                        logger.warning(f"Playwright fill timed out (asyncio) after 8 seconds for selector: {selector}")
                        raise Exception(f"Fill operation timed out after 8 seconds for selector: {selector}")
                    except Exception as pw_error:
                        logger.warning(f"Playwright fill failed: {type(pw_error).__name__}: {pw_error}")
                        raise Exception(f"Playwright fill failed: {pw_error}")
                except Exception as js_error:
                    error_type = type(js_error).__name__
                    error_msg = str(js_error) or "(empty error message)"
                    
                    # If JS already tried fallback and still couldn't find element, don't bother with Playwright
                    if "Element not found" in error_msg and "Available inputs:" in error_msg:
                        logger.warning(f"No matching input element found: {error_msg}")
                        raise Exception(error_msg)
                    
                    # Other JS errors, fallback to Playwright
                    logger.warning(f"JavaScript fill failed ({error_type}: {error_msg}), falling back to Playwright")
                    try:
                        logger.debug(f"Attempting Playwright fill with force=True, timeout=5000ms")
                        await asyncio.wait_for(
                            self._page.fill(selector, value, timeout=5000, force=True),
                            timeout=8.0
                        )
                        logger.info(f"Playwright fill completed successfully for: {selector}")
                    except asyncio.TimeoutError:
                        logger.warning(f"Playwright fill timed out (asyncio) after 8 seconds for selector: {selector}")
                        raise Exception(f"Fill operation timed out after 8 seconds for selector: {selector}")
                    except Exception as pw_error:
                        logger.warning(f"Playwright fill failed: {type(pw_error).__name__}: {pw_error}")
                        raise Exception(f"Playwright fill failed: {pw_error}")

                # Emit action completed event
                logger.debug("Emitting fill completed event...")
                await self._emit_event("browser_action", {
                    "action": "fill",
                    "target": selector,
                    "status": "completed",
                })
                logger.debug("Fill completed event emitted")

                return f"Successfully filled field '{selector}' with value"
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Playwright fill error for {selector}: {e}", exc_info=True)
                await self._emit_event("browser_action", {
                    "action": "fill",
                    "target": selector,
                    "status": "error",
                    "error": error_msg,
                })
                return f"Error filling field '{selector}': {error_msg}"
        else:
            # Use fallback browser
            logger.info(f"Using fallback browser for fill: {selector}")
            self._fallback_browser.browser({
                "action": "fill",
                "selector": selector,
                "value": value,
            })

            # Emit action completed event
            await self._emit_event("browser_action", {
                "action": "fill",
                "target": selector,
                "status": "completed",
            })

            return f"Successfully filled field '{selector}' (simulated in fallback mode)"

    @tool
    async def screenshot(self) -> str:
        """
        Take a screenshot of the current page.
        
        Use this tool to capture the current state of the browser.
        The screenshot will be returned as base64-encoded image data.
        
        Returns:
            A string with base64-encoded screenshot or error message.
        """
        try:
            result = await asyncio.wait_for(
                self._screenshot_impl(),
                timeout=30.0
            )
            return result
        except asyncio.TimeoutError:
            logger.error("Screenshot operation timed out after 30 seconds")
            return "Error: Screenshot operation timed out after 30 seconds"
        except Exception as e:
            logger.error(f"Screenshot error: {e}", exc_info=True)
            return f"Error taking screenshot: {str(e)}"
    
    async def _screenshot_impl(self) -> str:
        """Async implementation of screenshot."""
        # Ensure browser is initialized
        await self._ensure_initialized()

        if self._using_agentcore and self._page:
            # Use Playwright page directly for screenshot
            try:
                import base64

                # Check browser health before taking screenshot
                try:
                    logger.debug("Checking browser connection health before screenshot...")
                    await asyncio.wait_for(
                        self._page.evaluate("() => document.readyState"),
                        timeout=2.0
                    )
                    logger.debug("Browser connection is responsive")
                except Exception as health_error:
                    logger.warning(f"Browser connection health check failed before screenshot: {health_error}")

                    # Attempt to recover the browser session
                    logger.warning("Browser appears unresponsive before screenshot, attempting recovery...")
                    recovery_success = await self._recover_browser_session()

                    if not recovery_success:
                        raise Exception(f"Browser connection unresponsive and recovery failed: {health_error}")

                    # If recovery successful, continue with screenshot
                    logger.info("Browser recovered, continuing with screenshot")
                    if not self._page:
                        raise Exception("Browser recovered but no page available")

                logger.info(f"Taking screenshot with 8-second timeout")

                # Wrap screenshot with timeout protection
                screenshot_bytes = await asyncio.wait_for(
                    self._page.screenshot(type="png"),
                    timeout=8.0
                )

                screenshot_b64 = base64.b64encode(screenshot_bytes).decode("utf-8")

                # Emit screenshot event
                await self._emit_event("browser_screenshot", {
                    "screenshot": screenshot_b64,
                    "url": self._current_url,
                    "title": self._current_title,
                })

                logger.info(f"Screenshot captured successfully ({len(screenshot_b64)} chars)")
                return f"Screenshot captured successfully (base64 PNG, {len(screenshot_b64)} chars)"
            except asyncio.TimeoutError:
                error_msg = "Screenshot operation timed out (asyncio) after 8 seconds"
                logger.error(error_msg)
                return f"Error: {error_msg}"
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Playwright screenshot error: {e}", exc_info=True)
                return f"Error taking screenshot: {error_msg}"
        else:
            # Fallback mode - no real screenshots
            result = self._fallback_browser.browser({"action": "screenshot"})
            summary = result.get("content_summary", "")
            return f"Screenshot not available in fallback mode. Page summary: {summary}"
    
    @tool
    async def get_content(self) -> str:
        """
        Get the text content of the current page.
        
        Use this tool to extract the visible text content from the page.
        This is useful for reading articles, extracting data, or
        understanding the page structure.
        
        Returns:
            A string containing the page content with URL and title information.
        """
        try:
            result = await asyncio.wait_for(
                self._get_content_impl(),
                timeout=60.0
            )
            return result
        except asyncio.TimeoutError:
            logger.error("Get content operation timed out after 60 seconds")
            return "Error: Get content operation timed out after 60 seconds"
        except Exception as e:
            logger.error(f"Get content error: {e}", exc_info=True)
            return f"Error getting page content: {str(e)}"
    
    async def _get_content_impl(self) -> str:
        """Async implementation of get_content."""
        # Ensure browser is initialized
        await self._ensure_initialized()
        
        if self._using_agentcore and self._page:
            # Use Playwright page directly to get content
            try:
                content = await self._page.inner_text("body")
                url = self._page.url
                title = await self._page.title()
                
                # Truncate content if too long
                max_content_length = 20000
                if len(content) > max_content_length:
                    content = content[:max_content_length] + "\n\n[Content truncated due to length...]"
                
                return f"URL: {url}\nTitle: {title}\n\nContent:\n{content}"
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Playwright get_content error: {e}", exc_info=True)
                return f"Error getting page content: {error_msg}"
        else:
            # Use fallback browser
            result = self._fallback_browser.browser({"action": "get_content"})
            content = str(result.get("content", "") or "")
            url = str(result.get("url", "") or "")
            title = str(result.get("title", "") or "")
            
            max_content_length = 20000
            if len(content) > max_content_length:
                content = content[:max_content_length] + "\n\n[Content truncated due to length...]"
            
            return f"URL: {url}\nTitle: {title}\n\nContent:\n{content}"

    def request_credentials(
        self,
        credential_type: Literal["password", "verification_code"],
        prompt: str,
    ) -> Dict[str, Any]:
        """
        Request credentials from the user for website authentication.
        
        This method pauses execution and requests the user to provide
        credentials (password or verification code) for authentication.
        
        Args:
            credential_type: Type of credential needed
            prompt: Message to display to the user
            
        Returns:
            Dictionary containing the credential request status
        """
        self._pending_credential_request = {
            "type": credential_type,
            "prompt": prompt,
            "status": "pending",
        }
        
        return {
            "status": "credential_request",
            "credential_type": credential_type,
            "prompt": prompt,
        }
    
    def provide_credentials(self, value: str) -> None:
        """
        Provide credentials in response to a credential request.
        
        Args:
            value: The credential value (password or verification code)
        """
        if self._pending_credential_request:
            self._pending_credential_request["value"] = value
            self._pending_credential_request["status"] = "provided"
    
    def stop_session(self) -> None:
        """Stop the current browser session and cleanup resources."""
        if not self._session_active:
            return
        
        try:
            # Run async cleanup
            self._stop_session_async()
        except Exception as e:
            logger.error(f"Error stopping browser session: {e}")
    
    def _stop_session_async(self) -> None:
        """Execute session stop (handles async internally using thread pool)."""
        import concurrent.futures

        def run_in_thread():
            # Create a new event loop for this thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(self._stop_session_impl())
            finally:
                loop.close()

        # Always use ThreadPoolExecutor with timeout for safety
        try:
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(run_in_thread)
                future.result(timeout=30)
        except concurrent.futures.TimeoutError:
            logger.error("Stop session operation timed out after 30 seconds")
        except Exception as e:
            logger.error(f"Stop session operation failed: {e}", exc_info=True)
    
    async def _stop_session_impl(self) -> None:
        """Async implementation of stop_session."""
        session_id = self._session_id or "unknown"
        
        # Clean up AgentCore resources
        if self._using_agentcore:
            await self._cleanup_agentcore()
        
        # Emit session ended event
        await self._emit_event("browser_session_ended", {
            "session_id": session_id,
            "reason": "stopped",
        })
        
        # Reset state
        self._session_active = False
        self._session_id = None
        self._browser_session_name = None
        self._live_view_url = None
        self._current_url = None
        self._current_title = None
        self._fallback_browser = None
        
        logger.info(f"Browser session stopped: {session_id}")
    
    def __del__(self):
        """Cleanup on destruction."""
        try:
            self.stop_session()
        except Exception:
            pass
