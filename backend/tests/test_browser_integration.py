"""
Test Browser Integration for AgentCore Browser with Playwright.

This test module verifies:
1. browser_session connects successfully
2. Playwright CDP connection works
3. DCV Live View URL is generated
4. Screenshot capture works
5. Fallback mode works when AgentCore is unavailable
"""

import pytest
import asyncio
import base64
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from app.agent.tools.browser import BrowserTool, SimpleBrowser


class TestSimpleBrowser:
    """Test SimpleBrowser fallback functionality."""
    
    def test_simple_browser_init(self):
        """Test SimpleBrowser initialization."""
        browser = SimpleBrowser()
        assert browser.current_url is None
        assert browser.current_content is None
        assert browser.current_title is None
    
    def test_simple_browser_navigate_success(self):
        """Test SimpleBrowser navigation with mocked HTTP."""
        browser = SimpleBrowser()
        
        # Mock urllib.request
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.read.return_value = b"<html><title>Test Page</title><body>Hello World</body></html>"
            mock_response.__enter__ = MagicMock(return_value=mock_response)
            mock_response.__exit__ = MagicMock(return_value=False)
            mock_urlopen.return_value = mock_response
            
            result = browser.browser({"action": "navigate", "url": "https://example.com"})
            
            assert "title" in result
            assert result["title"] == "Test Page"
            assert browser.current_url == "https://example.com"
    
    def test_simple_browser_get_content(self):
        """Test SimpleBrowser get_content action."""
        browser = SimpleBrowser()
        browser.current_url = "https://example.com"
        browser.current_content = "Test content"
        browser.current_title = "Test Title"
        
        result = browser.browser({"action": "get_content"})
        
        assert result["url"] == "https://example.com"
        assert result["content"] == "Test content"
        assert result["title"] == "Test Title"
    
    def test_simple_browser_screenshot_fallback(self):
        """Test SimpleBrowser screenshot returns fallback message."""
        browser = SimpleBrowser()
        browser.current_content = "Some page content"
        
        result = browser.browser({"action": "screenshot"})
        
        assert "message" in result
        assert "not available" in result["message"].lower()
    
    def test_simple_browser_click_simulated(self):
        """Test SimpleBrowser click action is simulated."""
        browser = SimpleBrowser()
        
        result = browser.browser({"action": "click", "selector": "#button"})
        
        assert result["status"] == "simulated"
    
    def test_simple_browser_fill_simulated(self):
        """Test SimpleBrowser fill action is simulated."""
        browser = SimpleBrowser()
        
        result = browser.browser({"action": "fill", "selector": "#input", "value": "test"})
        
        assert result["status"] == "simulated"


class TestBrowserToolInit:
    """Test BrowserTool initialization."""
    
    def test_browser_tool_default_init(self):
        """Test BrowserTool initializes with defaults."""
        tool = BrowserTool(use_agentcore=False)
        
        assert tool.region == "us-west-2"
        assert tool.use_agentcore is False
        assert tool._session_active is False
        assert tool._using_agentcore is False
    
    def test_browser_tool_with_region(self):
        """Test BrowserTool with custom region."""
        tool = BrowserTool(region="us-east-1", use_agentcore=False)
        
        assert tool.region == "us-east-1"
    
    def test_browser_tool_env_var_true(self):
        """Test BrowserTool reads USE_AGENTCORE_BROWSER env var."""
        with patch.dict('os.environ', {'USE_AGENTCORE_BROWSER': 'true'}):
            tool = BrowserTool()
            assert tool.use_agentcore is True
    
    def test_browser_tool_env_var_false(self):
        """Test BrowserTool reads USE_AGENTCORE_BROWSER env var as false."""
        with patch.dict('os.environ', {'USE_AGENTCORE_BROWSER': 'false'}):
            tool = BrowserTool()
            assert tool.use_agentcore is False
    
    def test_browser_tool_explicit_override(self):
        """Test BrowserTool explicit use_agentcore overrides env var."""
        with patch.dict('os.environ', {'USE_AGENTCORE_BROWSER': 'true'}):
            tool = BrowserTool(use_agentcore=False)
            assert tool.use_agentcore is False


class TestBrowserToolEvents:
    """Test BrowserTool event emission."""
    
    @pytest.mark.asyncio
    async def test_event_callback_called(self):
        """Test that event callback is called when events are emitted."""
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        
        # Emit a test event using the async method
        await tool._emit_event("test_event", {"key": "value"})
        
        # Give async task time to complete
        await asyncio.sleep(0.1)
        
        assert len(events_received) >= 1
        assert events_received[0]["type"] == "test_event"
        assert events_received[0]["data"]["key"] == "value"
    
    @pytest.mark.asyncio
    async def test_fallback_mode_event(self):
        """Test that fallback mode event is emitted when AgentCore unavailable."""
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        
        # Initialize fallback browser (async method)
        await tool._initialize_fallback_browser()
        
        # Give async task time to complete
        await asyncio.sleep(0.1)
        
        # Check fallback event was emitted
        fallback_events = [e for e in events_received if e["type"] == "browser_fallback_mode"]
        assert len(fallback_events) >= 1
        assert fallback_events[0]["data"]["mode"] == "fallback"


class TestBrowserToolFallback:
    """Test BrowserTool fallback mode."""
    
    @pytest.mark.asyncio
    async def test_fallback_browser_initialized(self):
        """Test fallback browser is initialized when AgentCore disabled."""
        tool = BrowserTool(use_agentcore=False)
        await tool._initialize_fallback_browser()
        
        assert tool._fallback_browser is not None
        assert tool._session_active is True
        assert tool._using_agentcore is False
    
    @pytest.mark.asyncio
    async def test_navigate_fallback_mode(self):
        """Test navigate works in fallback mode."""
        tool = BrowserTool(use_agentcore=False)
        
        # Mock the fallback browser
        tool._fallback_browser = MagicMock()
        tool._fallback_browser.browser.return_value = {
            "title": "Test Page",
            "content": "Test content",
            "url": "https://example.com",
        }
        tool._session_active = True
        tool._using_agentcore = False
        
        # Call navigate implementation directly
        result = await tool._navigate_impl("https://example.com")
        
        assert "Successfully navigated" in result
        assert "Test Page" in result


class TestBrowserToolAgentCore:
    """Test BrowserTool AgentCore integration (mocked)."""
    
    @pytest.mark.asyncio
    async def test_agentcore_initialization_success(self):
        """Test AgentCore Browser initialization with BrowserClient + Playwright (mocked)."""
        import sys
        
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=True,
            event_callback=event_callback,
        )
        
        # Mock the BrowserClient
        mock_browser_client_instance = MagicMock()
        mock_browser_client_instance.start = MagicMock(return_value="test-session-123")
        mock_browser_client_instance.stop = MagicMock()
        mock_browser_client_instance.generate_live_view_url = MagicMock(
            return_value="https://dcv-live-view.example.com/session123"
        )
        mock_browser_client_instance.generate_ws_headers = MagicMock(
            return_value=(
                "wss://bedrock-agentcore.us-west-2.amazonaws.com/browser-streams/aws.browser.v1/sessions/test-session-123/automation",
                {"Authorization": "AWS4-HMAC-SHA256 ..."}
            )
        )
        mock_browser_client_instance.session_id = "test-session-123"
        
        mock_browser_client_class = MagicMock(return_value=mock_browser_client_instance)
        
        # Mock Playwright
        mock_page = AsyncMock()
        mock_context = MagicMock()
        mock_context.new_page = AsyncMock(return_value=mock_page)
        
        mock_browser = MagicMock()
        mock_browser.contexts = [mock_context]
        
        mock_chromium = MagicMock()
        mock_chromium.connect_over_cdp = AsyncMock(return_value=mock_browser)
        
        mock_playwright_instance = MagicMock()
        mock_playwright_instance.chromium = mock_chromium
        
        mock_async_playwright_cm = MagicMock()
        mock_async_playwright_cm.start = AsyncMock(return_value=mock_playwright_instance)
        
        # Create mock modules
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        mock_playwright_async_api = MagicMock()
        mock_playwright_async_api.async_playwright = MagicMock(return_value=mock_async_playwright_cm)
        
        # Install mock modules
        sys.modules['bedrock_agentcore'] = MagicMock()
        sys.modules['bedrock_agentcore.tools'] = MagicMock()
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        sys.modules['playwright'] = MagicMock()
        sys.modules['playwright.async_api'] = mock_playwright_async_api
        
        try:
            # Try to initialize
            success = await tool._initialize_agentcore_browser()
            
            # Verify initialization succeeded
            assert success is True
            assert tool._using_agentcore is True
            assert tool._session_active is True
            assert tool._live_view_url == "https://dcv-live-view.example.com/session123"
            
            # Give async task time to complete
            await asyncio.sleep(0.1)
            
            # Check session started event was emitted
            session_events = [e for e in events_received if e["type"] == "browser_session_started"]
            assert len(session_events) >= 1
            assert session_events[0]["data"]["mode"] == "agentcore"
            # New event structure uses dcv_stream_url instead of live_view_url
            assert "dcv_stream_url" in session_events[0]["data"]
            assert session_events[0]["data"]["dcv_stream_url"] == "https://dcv-live-view.example.com/session123"
            
        finally:
            # Clean up mocked modules
            for mod in ['bedrock_agentcore', 'bedrock_agentcore.tools', 
                       'bedrock_agentcore.tools.browser_client', 
                       'playwright', 'playwright.async_api']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_agentcore_fallback_on_import_error(self):
        """Test that BrowserTool falls back when AgentCore SDK not available."""
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=True,
            event_callback=event_callback,
        )
        
        # Ensure browser_session import fails
        with patch.dict('sys.modules', {'bedrock_agentcore': None, 'bedrock_agentcore.tools': None, 'bedrock_agentcore.tools.browser_client': None}):
            success = await tool._initialize_agentcore_browser()
        
        # Should return False when SDK not available
        assert success is False


class TestBrowserToolScreenshot:
    """Test BrowserTool screenshot functionality."""
    
    @pytest.mark.asyncio
    async def test_screenshot_capture_with_agentcore(self):
        """Test screenshot capture when using AgentCore Browser with Playwright."""
        tool = BrowserTool(use_agentcore=False)
        
        # Mock Playwright page
        mock_page = AsyncMock()
        mock_page.screenshot = AsyncMock(return_value=b"fake-png-data")
        
        tool._page = mock_page
        tool._using_agentcore = True
        tool._session_active = True
        
        result = await tool._screenshot_impl()
        
        assert "Screenshot captured successfully" in result
    
    @pytest.mark.asyncio
    async def test_screenshot_returns_fallback_message(self):
        """Test screenshot returns fallback message in fallback mode."""
        tool = BrowserTool(use_agentcore=False)
        tool._using_agentcore = False
        tool._session_active = True
        tool._fallback_browser = SimpleBrowser()
        tool._fallback_browser.current_content = "Test content"
        
        result = await tool._screenshot_impl()
        
        assert "not available in fallback mode" in result


class TestBrowserToolSessionManagement:
    """Test BrowserTool session lifecycle."""
    
    @pytest.mark.asyncio
    async def test_stop_session_clears_state(self):
        """Test stop_session clears all state."""
        tool = BrowserTool(use_agentcore=False)
        tool._session_active = True
        tool._session_id = "test-session"
        tool._live_view_url = "https://example.com"
        tool._current_url = "https://test.com"
        tool._current_title = "Test"
        tool._fallback_browser = SimpleBrowser()
        
        # Stop session using async impl
        await tool._stop_session_impl()
        
        # Verify state is cleared
        assert tool._session_active is False
        assert tool._session_id is None
        assert tool._live_view_url is None
    
    @pytest.mark.asyncio
    async def test_stop_session_emits_event(self):
        """Test stop_session emits browser_session_ended event."""
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        tool._session_active = True
        tool._session_id = "test-session"
        tool._using_agentcore = False
        
        # Stop session
        await tool._stop_session_impl()
        
        # Give async task time to complete
        await asyncio.sleep(0.1)
        
        # Check session ended event was emitted
        ended_events = [e for e in events_received if e["type"] == "browser_session_ended"]
        assert len(ended_events) >= 1
        assert ended_events[0]["data"]["session_id"] == "test-session"


class TestBrowserToolActions:
    """Test BrowserTool browser actions."""
    
    @pytest.mark.asyncio
    async def test_navigate_emits_action_events(self):
        """Test navigate emits browser_action events."""
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        
        # Setup fallback browser
        tool._fallback_browser = MagicMock()
        tool._fallback_browser.browser.return_value = {
            "title": "Test Page",
            "content": "Test content",
            "url": "https://example.com",
        }
        tool._session_active = True
        tool._using_agentcore = False
        
        # Navigate
        await tool._navigate_impl("https://example.com")
        
        # Give async task time to complete
        await asyncio.sleep(0.1)
        
        # Check action events
        action_events = [e for e in events_received if e["type"] == "browser_action"]
        assert len(action_events) >= 1
        
        # Should have completed event
        completed_events = [e for e in action_events if e["data"].get("status") == "completed"]
        assert len(completed_events) >= 1
    
    @pytest.mark.asyncio
    async def test_click_emits_action_events(self):
        """Test click emits browser_action events."""
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        
        # Setup fallback browser
        tool._fallback_browser = MagicMock()
        tool._fallback_browser.browser.return_value = {"status": "simulated"}
        tool._session_active = True
        tool._using_agentcore = False
        
        # Click
        await tool._click_impl("#button")
        
        # Give async task time to complete
        await asyncio.sleep(0.1)
        
        # Check action events
        action_events = [e for e in events_received if e["type"] == "browser_action"]
        assert len(action_events) >= 1
        assert action_events[0]["data"]["action"] == "click"
    
    @pytest.mark.asyncio
    async def test_fill_masks_sensitive_value(self):
        """Test fill action masks sensitive values in events."""
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        
        # Setup fallback browser
        tool._fallback_browser = MagicMock()
        tool._fallback_browser.browser.return_value = {"status": "simulated"}
        tool._session_active = True
        tool._using_agentcore = False
        
        # Fill with sensitive value
        await tool._fill_impl("#password", "my-secret-password")
        
        # Give async task time to complete
        await asyncio.sleep(0.1)
        
        # Check that value is masked in events
        action_events = [e for e in events_received if e["type"] == "browser_action"]
        for event in action_events:
            if "value" in event["data"]:
                # Value should be masked
                assert event["data"]["value"] != "my-secret-password"


class TestStreamingEventHandler:
    """Test StreamingEventHandler browser event handling."""
    
    @pytest.mark.asyncio
    async def test_handle_browser_session_started(self):
        """Test handling browser_session_started event."""
        events_sent = []
        
        async def send_callback(event):
            events_sent.append(event)
        
        from app.services.streaming import StreamingEventHandler
        
        handler = StreamingEventHandler(
            send_callback=send_callback,
            task_id="test-task",
            conversation_id="test-conv",
        )
        
        await handler.handle_browser_session_started(
            session_id="session-123",
            live_view_url="https://dcv.example.com/live",
            dcv_stream_url="https://dcv.example.com/stream",
            mode="agentcore",
            message="Browser connected",
        )
        
        assert len(events_sent) == 1
        assert events_sent[0]["type"] == "browser_session_started"
        assert events_sent[0]["data"]["session_id"] == "session-123"
        # dcv_stream_url takes precedence when provided
        assert events_sent[0]["data"]["dcv_stream_url"] == "https://dcv.example.com/stream"
        assert events_sent[0]["data"]["live_view_url"] == "https://dcv.example.com/stream"
        assert events_sent[0]["data"]["message"] == "Browser connected"
    
    @pytest.mark.asyncio
    async def test_handle_browser_session_started_legacy(self):
        """Test handling browser_session_started event with legacy live_view_url only."""
        events_sent = []
        
        async def send_callback(event):
            events_sent.append(event)
        
        from app.services.streaming import StreamingEventHandler
        
        handler = StreamingEventHandler(
            send_callback=send_callback,
            task_id="test-task",
            conversation_id="test-conv",
        )
        
        # Test backward compatibility - only live_view_url provided
        await handler.handle_browser_session_started(
            session_id="session-456",
            live_view_url="https://dcv.example.com/legacy",
            mode="agentcore",
        )
        
        assert len(events_sent) == 1
        assert events_sent[0]["type"] == "browser_session_started"
        assert events_sent[0]["data"]["session_id"] == "session-456"
        # Both fields should have the same value for backward compatibility
        assert events_sent[0]["data"]["dcv_stream_url"] == "https://dcv.example.com/legacy"
        assert events_sent[0]["data"]["live_view_url"] == "https://dcv.example.com/legacy"
    
    @pytest.mark.asyncio
    async def test_handle_browser_action(self):
        """Test handling browser_action event."""
        events_sent = []
        
        async def send_callback(event):
            events_sent.append(event)
        
        from app.services.streaming import StreamingEventHandler
        
        handler = StreamingEventHandler(
            send_callback=send_callback,
            task_id="test-task",
            conversation_id="test-conv",
        )
        
        await handler.handle_browser_action(
            action="navigate",
            status="completed",
            url="https://example.com",
            title="Example",
        )
        
        assert len(events_sent) == 1
        assert events_sent[0]["type"] == "browser_action"
        assert events_sent[0]["data"]["action"] == "navigate"
        assert events_sent[0]["data"]["status"] == "completed"
    
    @pytest.mark.asyncio
    async def test_handle_browser_screenshot(self):
        """Test handling browser_screenshot event."""
        events_sent = []
        
        async def send_callback(event):
            events_sent.append(event)
        
        from app.services.streaming import StreamingEventHandler
        
        handler = StreamingEventHandler(
            send_callback=send_callback,
            task_id="test-task",
            conversation_id="test-conv",
        )
        
        await handler.handle_browser_screenshot(
            screenshot="base64-encoded-png",
            url="https://example.com",
            title="Example",
        )
        
        assert len(events_sent) == 1
        assert events_sent[0]["type"] == "browser_screenshot"
        assert events_sent[0]["data"]["screenshot"] == "base64-encoded-png"
    
    @pytest.mark.asyncio
    async def test_handle_browser_session_ended(self):
        """Test handling browser_session_ended event."""
        events_sent = []
        
        async def send_callback(event):
            events_sent.append(event)
        
        from app.services.streaming import StreamingEventHandler
        
        handler = StreamingEventHandler(
            send_callback=send_callback,
            task_id="test-task",
            conversation_id="test-conv",
        )
        
        await handler.handle_browser_session_ended(
            session_id="session-123",
            reason="stopped",
        )
        
        assert len(events_sent) == 1
        assert events_sent[0]["type"] == "browser_session_ended"
        assert events_sent[0]["data"]["session_id"] == "session-123"
        assert events_sent[0]["data"]["reason"] == "stopped"
    
    @pytest.mark.asyncio
    async def test_handle_browser_fallback_mode(self):
        """Test handling browser_fallback_mode event."""
        events_sent = []
        
        async def send_callback(event):
            events_sent.append(event)
        
        from app.services.streaming import StreamingEventHandler
        
        handler = StreamingEventHandler(
            send_callback=send_callback,
            task_id="test-task",
            conversation_id="test-conv",
        )
        
        await handler.handle_browser_fallback_mode(
            message="Using fallback browser",
        )
        
        assert len(events_sent) == 1
        assert events_sent[0]["type"] == "browser_fallback_mode"
        assert events_sent[0]["data"]["mode"] == "fallback"
