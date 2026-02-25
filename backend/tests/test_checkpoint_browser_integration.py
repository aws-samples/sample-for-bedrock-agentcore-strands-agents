"""
Checkpoint Test: Backend Browser Integration

This test validates the checkpoint requirements:
1. BrowserClient is correctly created and session started
2. live view URL is correctly generated
3. Events are correctly sent

This is a focused test for Task 3 checkpoint validation.
"""

import pytest
import asyncio
import sys
from unittest.mock import MagicMock, AsyncMock, patch
from app.agent.tools.browser import BrowserTool


def create_playwright_mocks():
    """Create mock objects for Playwright."""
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
    
    return mock_async_playwright_cm, mock_page


class TestCheckpointBrowserIntegration:
    """Test backend browser integration for checkpoint validation."""
    
    @pytest.mark.asyncio
    async def test_browser_session_creation_with_agentcore(self):
        """
        Checkpoint Test 1: Verify BrowserClient session is correctly created.
        
        This test validates that when AgentCore is available:
        - BrowserClient is created
        - Session is started with start()
        - Playwright connects via CDP
        - Session state is tracked correctly
        """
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
            return_value="https://dcv-live-view.example.com/session123?token=abc"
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
        mock_async_playwright_cm, mock_page = create_playwright_mocks()
        
        # Install mocks in sys.modules
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        mock_playwright_async_api = MagicMock()
        mock_playwright_async_api.async_playwright = MagicMock(return_value=mock_async_playwright_cm)
        
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        sys.modules['playwright.async_api'] = mock_playwright_async_api
        
        try:
            # Initialize AgentCore browser
            success = await tool._initialize_agentcore_browser()
            
            # Verify BrowserClient was created
            assert success is True, "AgentCore Browser initialization should succeed"
            assert tool._browser_client is not None, "BrowserClient should be created"
            assert tool._session_active is True, "Session should be active"
            assert tool._using_agentcore is True, "Should be using AgentCore"
            
            # Verify start() was called on BrowserClient
            mock_browser_client_instance.start.assert_called_once()
            
            print("✓ BrowserClient session correctly created")
        finally:
            # Clean up mocked modules
            for mod in ['bedrock_agentcore.tools.browser_client', 'playwright.async_api']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_live_view_url_generation(self):
        """
        Checkpoint Test 2: Verify live view URL is correctly generated.
        
        This test validates that:
        - generate_live_view_url() is called
        - DCV presigned URL is obtained
        - URL is stored in tool state
        """
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=True,
            event_callback=event_callback,
        )
        
        # Mock the AgentCore SDK
        expected_url = "https://dcv-live-view.example.com/session123?token=abc&expires=300"
        
        mock_browser_client_instance = MagicMock()
        mock_browser_client_instance.start = MagicMock(return_value="test-session-123")
        mock_browser_client_instance.stop = MagicMock()
        mock_browser_client_instance.generate_live_view_url = MagicMock(
            return_value=expected_url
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
        mock_async_playwright_cm, mock_page = create_playwright_mocks()
        
        # Install mocks in sys.modules
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        mock_playwright_async_api = MagicMock()
        mock_playwright_async_api.async_playwright = MagicMock(return_value=mock_async_playwright_cm)
        
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        sys.modules['playwright.async_api'] = mock_playwright_async_api
        
        try:
            # Initialize AgentCore browser
            success = await tool._initialize_agentcore_browser()
            
            # Verify generate_live_view_url was called
            mock_browser_client_instance.generate_live_view_url.assert_called_once_with(expires=300)
            
            # Verify URL is stored
            assert tool._live_view_url == expected_url, "Live view URL should be stored"
            assert tool._live_view_url.startswith("https://"), "URL should be HTTPS"
            assert "session123" in tool._live_view_url, "URL should contain session ID"
            
            print(f"✓ Live view URL correctly generated: {tool._live_view_url[:80]}...")
        finally:
            # Clean up mocked modules
            for mod in ['bedrock_agentcore.tools.browser_client', 'playwright.async_api']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_events_correctly_sent(self):
        """
        Checkpoint Test 3: Verify events are correctly sent.
        
        This test validates that:
        - browser_session_started event is emitted with live_view_url
        - browser_action events are emitted during operations
        - Events contain correct data structure
        """
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=True,
            event_callback=event_callback,
        )
        
        # Mock the AgentCore SDK
        expected_url = "https://dcv-live-view.example.com/session123?token=abc"
        
        mock_browser_client_instance = MagicMock()
        mock_browser_client_instance.start = MagicMock(return_value="test-session-123")
        mock_browser_client_instance.stop = MagicMock()
        mock_browser_client_instance.generate_live_view_url = MagicMock(
            return_value=expected_url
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
        mock_async_playwright_cm, mock_page = create_playwright_mocks()
        
        # Configure mock_page for navigation
        mock_page.goto = AsyncMock(return_value=MagicMock())
        mock_page.title = AsyncMock(return_value="Test Page")
        mock_page.inner_text = AsyncMock(return_value="Test content")
        mock_page.url = "https://example.com"
        
        # Install mocks in sys.modules
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        mock_playwright_async_api = MagicMock()
        mock_playwright_async_api.async_playwright = MagicMock(return_value=mock_async_playwright_cm)
        
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        sys.modules['playwright.async_api'] = mock_playwright_async_api
        
        try:
            # Initialize AgentCore browser
            success = await tool._initialize_agentcore_browser()
            
            # Give async tasks time to complete
            await asyncio.sleep(0.1)
            
            # Verify browser_session_started event was emitted
            session_started_events = [e for e in events_received if e["type"] == "browser_session_started"]
            assert len(session_started_events) >= 1, "browser_session_started event should be emitted"
            
            session_event = session_started_events[0]
            assert "data" in session_event, "Event should have data"
            # dcv_stream_url should be the presigned DCV URL with SigV4 params
            dcv_stream_url = session_event["data"]["dcv_stream_url"]
            assert dcv_stream_url is not None, "Event should contain dcv_stream_url"
            assert dcv_stream_url.startswith("http"), "dcv_stream_url should be an HTTP(S) URL"
            assert session_event["data"]["mode"] == "agentcore", "Event should indicate agentcore mode"
            assert session_event["data"]["session_id"] == "test-session-123", "Event should contain session_id"
            
            print("✓ browser_session_started event correctly sent")
            print(f"  - dcv_stream_url: {dcv_stream_url[:80]}...")
            print(f"  - mode: {session_event['data']['mode']}")
            print(f"  - session_id: {session_event['data']['session_id']}")
            
            # Clear events for next test
            events_received.clear()
            
            # Test browser action events
            await tool._navigate_impl("https://example.com")
            
            # Give async tasks time to complete
            await asyncio.sleep(0.1)
            
            # Verify browser_action events were emitted
            action_events = [e for e in events_received if e["type"] == "browser_action"]
            assert len(action_events) >= 2, "Should have started and completed action events"
            
            # Check started event
            started_events = [e for e in action_events if e["data"].get("status") == "started"]
            assert len(started_events) >= 1, "Should have action started event"
            started_event = started_events[0]
            assert started_event["data"]["action"] == "navigate", "Action should be navigate"
            assert started_event["data"]["target"] == "https://example.com", "Target should be URL"
            
            # Check completed event
            completed_events = [e for e in action_events if e["data"].get("status") == "completed"]
            assert len(completed_events) >= 1, "Should have action completed event"
            completed_event = completed_events[0]
            assert completed_event["data"]["action"] == "navigate", "Action should be navigate"
            assert completed_event["data"]["target"] == "https://example.com", "Target should be URL"
            
            print("✓ browser_action events correctly sent")
            print(f"  - Started event: action={started_event['data']['action']}, status={started_event['data']['status']}")
            print(f"  - Completed event: action={completed_event['data']['action']}, status={completed_event['data']['status']}")
        finally:
            # Clean up mocked modules
            for mod in ['bedrock_agentcore.tools.browser_client', 'playwright.async_api']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_fallback_mode_when_agentcore_unavailable(self):
        """
        Additional Test: Verify fallback mode works when AgentCore is unavailable.
        
        This validates graceful degradation when AgentCore SDK is not available.
        """
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=True,
            event_callback=event_callback,
        )
        
        # Mock the import to raise ImportError
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = MagicMock(side_effect=ImportError("No module"))
        
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        
        # Remove strands_tools.browser to simulate it not being available
        if 'strands_tools.browser' in sys.modules:
            del sys.modules['strands_tools.browser']
        
        try:
            # This should fail because of the import error
            success = await tool._initialize_agentcore_browser()
            
            assert success is False, "Should return False when AgentCore unavailable"
            assert tool._using_agentcore is False, "Should not be using AgentCore"
            
            # Now initialize fallback
            await tool._initialize_fallback_browser()
            
            # Give async tasks time to complete
            await asyncio.sleep(0.1)
            
            # Verify fallback mode event was emitted
            fallback_events = [e for e in events_received if e["type"] == "browser_fallback_mode"]
            assert len(fallback_events) >= 1, "browser_fallback_mode event should be emitted"
            
            fallback_event = fallback_events[0]
            assert fallback_event["data"]["mode"] == "fallback", "Mode should be fallback"
            
            print("✓ Fallback mode correctly activated when AgentCore unavailable")
        finally:
            # Clean up mocked modules
            if 'bedrock_agentcore.tools.browser_client' in sys.modules:
                del sys.modules['bedrock_agentcore.tools.browser_client']
    
    @pytest.mark.asyncio
    async def test_session_cleanup(self):
        """
        Additional Test: Verify session cleanup works correctly.
        
        This validates that resources are properly cleaned up when session ends.
        """
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        tool = BrowserTool(
            use_agentcore=True,
            event_callback=event_callback,
        )
        
        # Mock the AgentCore SDK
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
        mock_async_playwright_cm, mock_page = create_playwright_mocks()
        
        # Install mocks in sys.modules
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        mock_playwright_async_api = MagicMock()
        mock_playwright_async_api.async_playwright = MagicMock(return_value=mock_async_playwright_cm)
        
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        sys.modules['playwright.async_api'] = mock_playwright_async_api
        
        try:
            # Initialize
            await tool._initialize_agentcore_browser()
            
            # Verify session is active
            assert tool._session_active is True
            assert tool._browser_client is not None
            
            # Clear events
            events_received.clear()
            
            # Stop session
            await tool._stop_session_impl()
            
            # Give async tasks time to complete
            await asyncio.sleep(0.1)
            
            # Verify cleanup
            assert tool._session_active is False, "Session should be inactive"
            assert tool._browser_client is None, "browser_client should be cleaned up"
            
            # Verify stop() was called on BrowserClient
            mock_browser_client_instance.stop.assert_called_once()
            
            # Verify browser_session_ended event was emitted
            ended_events = [e for e in events_received if e["type"] == "browser_session_ended"]
            assert len(ended_events) >= 1, "browser_session_ended event should be emitted"
            
            ended_event = ended_events[0]
            assert ended_event["data"]["session_id"] == "test-session-123", "Event should contain session_id"
            assert ended_event["data"]["reason"] == "stopped", "Reason should be stopped"
            
            print("✓ Session cleanup correctly performed")
            print(f"  - BrowserClient.stop() called")
            print(f"  - browser_session_ended event emitted")
        finally:
            # Clean up mocked modules
            for mod in ['bedrock_agentcore.tools.browser_client', 'playwright.async_api']:
                if mod in sys.modules:
                    del sys.modules[mod]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
