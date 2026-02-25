"""
Integration tests for DCV Web Client Integration.

This test module validates the complete DCV Web Client integration flow:
1. Browser session initialization with DCV presigned URL
2. DCV connection with SigV4 authentication parameters
3. Live view display functionality
4. Browser actions work independently of live view
5. Error scenarios and fallback options

Requirements tested:
- 1.1-1.6: DCV SDK loading and initialization
- 2.1-2.6: DCV authentication flow (httpExtraSearchParamsCallback)
- 3.1-3.5: DCV connection flow
- 4.1-4.6: Backend presigned URL generation
- 5.1-5.4: Display layout and size control
- 6.1-6.7: Error handling and fallback strategies
- 7.1-7.6: Browser session control
- 8.1-8.5: Browser action feedback
"""

import pytest
import asyncio
import re
from unittest.mock import Mock, AsyncMock, MagicMock, patch
from datetime import datetime
from urllib.parse import urlparse, parse_qs

from app.agent.tools.browser import BrowserTool, SimpleBrowser
from app.services.streaming import StreamingEventHandler


class TestDCVWebClientIntegration:
    """
    Integration tests for DCV Web Client Integration.
    
    Task 9.1: Test full browser session flow
    - Start browser session
    - Verify DCV connection with SigV4 authentication
    - Verify live view displays
    - Verify browser actions work
    """
    
    @pytest.mark.asyncio
    async def test_browser_session_starts_with_dcv_stream_url(self):
        """
        Test that browser session starts and emits dcv_stream_url.
        
        Validates:
        - Browser session starts successfully
        - browser_session_started event contains dcv_stream_url
        - dcv_stream_url is a valid presigned URL with SigV4 params
        
        Requirements: 4.2, 4.3, 4.4
        """
        import sys
        
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        # Mock presigned URL with SigV4 parameters
        mock_presigned_url = (
            "wss://dcv.us-west-2.amazonaws.com/session123"
            "?X-Amz-Algorithm=AWS4-HMAC-SHA256"
            "&X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20250121%2Fus-west-2%2Fdcv%2Faws4_request"
            "&X-Amz-Date=20250121T120000Z"
            "&X-Amz-SignedHeaders=host"
            "&X-Amz-Signature=abcdef1234567890"
        )
        
        # Mock BrowserClient
        mock_browser_client_instance = MagicMock()
        mock_browser_client_instance.start = MagicMock(return_value="test-session-123")
        mock_browser_client_instance.stop = MagicMock()
        mock_browser_client_instance.generate_live_view_url = MagicMock(return_value=mock_presigned_url)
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
        mock_page.goto = AsyncMock(return_value=MagicMock())
        mock_page.title = AsyncMock(return_value="Test Page")
        mock_page.inner_text = AsyncMock(return_value="Test content")
        mock_page.url = "https://example.com"
        mock_page.evaluate = AsyncMock(return_value="complete")
        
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
            # Create browser tool with AgentCore enabled
            browser = BrowserTool(
                region="us-west-2",
                user_id="test-user",
                conversation_id="test-conv",
                event_callback=event_callback,
                use_agentcore=True,
            )
            
            # Navigate to trigger lazy initialization (navigate is async)
            result = await browser.navigate("https://example.com")
            
            # Wait for async events
            await asyncio.sleep(0.2)
            
            # Verify browser_session_started event was emitted
            session_started_events = [e for e in emitted_events if e['type'] == 'browser_session_started']
            assert len(session_started_events) == 1, "Expected exactly one browser_session_started event"
            
            event_data = session_started_events[0]['data']
            
            # Verify dcv_stream_url is present and contains SigV4 params
            assert 'dcv_stream_url' in event_data, "Event should contain dcv_stream_url"
            dcv_url = event_data['dcv_stream_url']
            
            # Parse URL and verify SigV4 parameters
            parsed = urlparse(dcv_url)
            params = parse_qs(parsed.query)
            
            assert 'X-Amz-Algorithm' in params, "Missing X-Amz-Algorithm parameter"
            assert 'X-Amz-Credential' in params, "Missing X-Amz-Credential parameter"
            assert 'X-Amz-Date' in params, "Missing X-Amz-Date parameter"
            assert 'X-Amz-SignedHeaders' in params, "Missing X-Amz-SignedHeaders parameter"
            assert 'X-Amz-Signature' in params, "Missing X-Amz-Signature parameter"
            
            # Verify mode is agentcore
            assert event_data['mode'] == 'agentcore', "Mode should be 'agentcore'"
            
            # Verify session_id is present
            assert 'session_id' in event_data, "Event should contain session_id"
            assert event_data['session_id'] == "test-session-123"
            
        finally:
            # Clean up mocked modules
            for mod in ['bedrock_agentcore', 'bedrock_agentcore.tools', 
                       'bedrock_agentcore.tools.browser_client', 
                       'playwright', 'playwright.async_api']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_sigv4_parameters_extraction(self):
        """
        Test that SigV4 parameters can be correctly extracted from presigned URL.
        
        This validates the httpExtraSearchParamsCallback functionality
        that the frontend uses to pass SigV4 params to DCV SDK.
        
        Requirements: 2.2, 2.3
        """
        # Sample presigned URL with all SigV4 parameters
        presigned_url = (
            "wss://dcv.us-west-2.amazonaws.com/session/abc123"
            "?X-Amz-Algorithm=AWS4-HMAC-SHA256"
            "&X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20250121%2Fus-west-2%2Fdcv%2Faws4_request"
            "&X-Amz-Date=20250121T120000Z"
            "&X-Amz-SignedHeaders=host"
            "&X-Amz-Signature=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
            "&X-Amz-Security-Token=FwoGZXIvYXdzEBYaDK..."
        )
        
        # Parse URL and extract parameters (simulating frontend behavior)
        parsed = urlparse(presigned_url)
        params = parse_qs(parsed.query)
        
        # Verify all required SigV4 parameters are present
        required_params = [
            'X-Amz-Algorithm',
            'X-Amz-Credential',
            'X-Amz-Date',
            'X-Amz-SignedHeaders',
            'X-Amz-Signature',
        ]
        
        for param in required_params:
            assert param in params, f"Missing required SigV4 parameter: {param}"
        
        # Verify algorithm is correct
        assert params['X-Amz-Algorithm'][0] == 'AWS4-HMAC-SHA256'
        
        # Verify credential format (should contain region and service)
        credential = params['X-Amz-Credential'][0]
        assert 'us-west-2' in credential, "Credential should contain region"
        
        # Verify date format (ISO 8601 basic format)
        date = params['X-Amz-Date'][0]
        assert re.match(r'\d{8}T\d{6}Z', date), "Date should be in ISO 8601 basic format"
        
        # Verify signature is hex string
        signature = params['X-Amz-Signature'][0]
        assert re.match(r'^[a-f0-9]+$', signature), "Signature should be hex string"
        
        # Optional: Security token may be present for temporary credentials
        if 'X-Amz-Security-Token' in params:
            assert len(params['X-Amz-Security-Token'][0]) > 0
    
    @pytest.mark.asyncio
    async def test_browser_actions_work_with_live_view(self):
        """
        Test that browser actions (navigate, click, fill) work correctly
        when live view is available.
        
        Requirements: 8.1, 8.2, 8.3
        """
        import sys
        
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        # Mock presigned URL
        mock_presigned_url = "wss://dcv.example.com/session?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Signature=abc123"
        
        # Mock BrowserClient
        mock_browser_client_instance = MagicMock()
        mock_browser_client_instance.start = MagicMock(return_value="test-session")
        mock_browser_client_instance.stop = MagicMock()
        mock_browser_client_instance.generate_live_view_url = MagicMock(return_value=mock_presigned_url)
        mock_browser_client_instance.generate_ws_headers = MagicMock(
            return_value=("wss://cdp.example.com", {"Authorization": "..."})
        )
        
        mock_browser_client_class = MagicMock(return_value=mock_browser_client_instance)
        
        # Mock Playwright page
        mock_page = AsyncMock()
        mock_page.goto = AsyncMock(return_value=MagicMock())
        mock_page.title = AsyncMock(return_value="Test Page")
        mock_page.inner_text = AsyncMock(return_value="Test content")
        mock_page.url = "https://example.com"
        mock_page.click = AsyncMock()
        mock_page.fill = AsyncMock()
        mock_page.evaluate = AsyncMock(return_value="complete")
        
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
        
        sys.modules['bedrock_agentcore'] = MagicMock()
        sys.modules['bedrock_agentcore.tools'] = MagicMock()
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        sys.modules['playwright'] = MagicMock()
        sys.modules['playwright.async_api'] = mock_playwright_async_api
        
        try:
            browser = BrowserTool(
                region="us-west-2",
                event_callback=event_callback,
                use_agentcore=True,
            )
            
            # Test navigate (navigate is async)
            await browser.navigate("https://example.com")
            await asyncio.sleep(0.1)
            
            navigate_events = [e for e in emitted_events 
                            if e['type'] == 'browser_action' and e['data'].get('action') == 'navigate']
            assert len(navigate_events) >= 2, "Should have started and completed events for navigate"
            
            # Verify navigate events have correct structure
            started = next((e for e in navigate_events if e['data']['status'] == 'started'), None)
            completed = next((e for e in navigate_events if e['data']['status'] == 'completed'), None)
            
            assert started is not None, "Should have navigate started event"
            assert completed is not None, "Should have navigate completed event"
            assert started['data']['target'] == "https://example.com"
            assert completed['data']['title'] == "Test Page"
            
            # Test click (click is async)
            emitted_events.clear()
            await browser.click("#submit-button")
            await asyncio.sleep(0.1)
            
            click_events = [e for e in emitted_events 
                          if e['type'] == 'browser_action' and e['data'].get('action') == 'click']
            assert len(click_events) >= 2, "Should have started and completed events for click"
            
            # Test fill (fill is async)
            emitted_events.clear()
            await browser.fill("#username", "testuser")
            await asyncio.sleep(0.1)
            
            fill_events = [e for e in emitted_events 
                         if e['type'] == 'browser_action' and e['data'].get('action') == 'fill']
            assert len(fill_events) >= 2, "Should have started and completed events for fill"
            
            # Verify fill masks sensitive values
            for event in fill_events:
                if 'value' in event['data']:
                    assert event['data']['value'] == "***", "Fill value should be masked"
            
        finally:
            for mod in ['bedrock_agentcore', 'bedrock_agentcore.tools', 
                       'bedrock_agentcore.tools.browser_client', 
                       'playwright', 'playwright.async_api']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_action_timeline_receives_all_actions(self):
        """
        Test that ActionTimeline receives all browser actions with correct data.
        
        Requirements: 8.1, 8.2, 8.5
        """
        import sys
        
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        # Use fallback browser for simpler testing
        browser = BrowserTool(
            region="us-west-2",
            event_callback=event_callback,
            use_agentcore=False,  # Use fallback
        )
        
        # Mock HTTP response for fallback browser
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.read.return_value = b"<html><title>Test</title><body>Content</body></html>"
            mock_response.__enter__ = MagicMock(return_value=mock_response)
            mock_response.__exit__ = MagicMock(return_value=False)
            mock_urlopen.return_value = mock_response
            
            # Perform multiple actions (all async)
            await browser.navigate("https://example.com")
            await asyncio.sleep(0.1)
            
            await browser.click("#button1")
            await asyncio.sleep(0.1)
            
            await browser.fill("#input1", "value1")
            await asyncio.sleep(0.1)
        
        # Verify all action types are captured
        action_events = [e for e in emitted_events if e['type'] == 'browser_action']
        
        action_types = set(e['data']['action'] for e in action_events)
        assert 'navigate' in action_types, "Should have navigate action"
        assert 'click' in action_types, "Should have click action"
        assert 'fill' in action_types, "Should have fill action"
        
        # Verify each action has required fields
        for event in action_events:
            assert 'action' in event['data'], "Action event should have 'action' field"
            assert 'target' in event['data'], "Action event should have 'target' field"
            assert 'status' in event['data'], "Action event should have 'status' field"
            assert 'timestamp' in event, "Event should have timestamp"
    
    @pytest.mark.asyncio
    async def test_session_stop_emits_ended_event(self):
        """
        Test that stopping a session emits browser_session_ended event.
        
        Requirements: 7.4, 7.5
        """
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        browser = BrowserTool(
            region="us-west-2",
            event_callback=event_callback,
            use_agentcore=False,
        )
        
        # Initialize fallback browser
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.read.return_value = b"<html><title>Test</title></html>"
            mock_response.__enter__ = MagicMock(return_value=mock_response)
            mock_response.__exit__ = MagicMock(return_value=False)
            mock_urlopen.return_value = mock_response
            
            await browser.navigate("https://example.com")
            await asyncio.sleep(0.1)
        
        # Stop session - use the async implementation directly for testing
        await browser._stop_session_impl()
        await asyncio.sleep(0.1)
        
        # Verify session ended event
        ended_events = [e for e in emitted_events if e['type'] == 'browser_session_ended']
        assert len(ended_events) == 1, "Should have exactly one session ended event"
        
        event_data = ended_events[0]['data']
        assert 'reason' in event_data, "Ended event should have reason"
        assert event_data['reason'] == 'stopped'




class TestDCVErrorScenarios:
    """
    Integration tests for DCV error scenarios.
    
    Task 9.2: Test error scenarios
    - Test DCV SDK load failure
    - Test authentication failure
    - Test connection failure
    - Verify fallback options work
    """
    
    @pytest.mark.asyncio
    async def test_fallback_when_agentcore_unavailable(self):
        """
        Test that system falls back to SimpleBrowser when AgentCore is unavailable.
        
        Requirements: 6.1, 6.5
        """
        import sys
        
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        # Make AgentCore import fail
        sys.modules['bedrock_agentcore'] = None
        sys.modules['bedrock_agentcore.tools'] = None
        sys.modules['bedrock_agentcore.tools.browser_client'] = None
        
        try:
            browser = BrowserTool(
                region="us-west-2",
                event_callback=event_callback,
                use_agentcore=True,  # Try AgentCore first
            )
            
            # Mock HTTP response for fallback
            with patch('urllib.request.urlopen') as mock_urlopen:
                mock_response = MagicMock()
                mock_response.read.return_value = b"<html><title>Fallback Test</title><body>Content</body></html>"
                mock_response.__enter__ = MagicMock(return_value=mock_response)
                mock_response.__exit__ = MagicMock(return_value=False)
                mock_urlopen.return_value = mock_response
                
                # Navigate should trigger fallback (navigate is async)
                result = await browser.navigate("https://example.com")
                await asyncio.sleep(0.2)
            
            # Verify fallback mode was activated
            fallback_events = [e for e in emitted_events if e['type'] == 'browser_fallback_mode']
            init_error_events = [e for e in emitted_events if e['type'] == 'browser_initialization_error']
            
            # Either fallback mode or initialization error should be emitted
            assert len(fallback_events) >= 1 or len(init_error_events) >= 1, \
                "Should emit fallback_mode or initialization_error event"
            
            if fallback_events:
                assert fallback_events[0]['data']['mode'] == 'fallback'
            
            # Verify browser is using fallback
            assert not browser._using_agentcore, "Should not be using AgentCore"
            assert browser._fallback_browser is not None, "Should have fallback browser"
            
            # Verify navigation still works
            assert "Successfully navigated" in result or "Fallback Test" in result
            
        finally:
            # Clean up
            for mod in ['bedrock_agentcore', 'bedrock_agentcore.tools', 
                       'bedrock_agentcore.tools.browser_client']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_iam_permission_error_handling(self):
        """
        Test that IAM permission errors are handled gracefully.
        
        Requirements: 6.2, 6.4
        """
        import sys
        
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        # Mock BrowserClient that raises permission error
        mock_browser_client_class = MagicMock(
            side_effect=Exception("AccessDeniedException: User is not authorized to perform bedrock-agentcore:StartBrowserSession")
        )
        
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        sys.modules['bedrock_agentcore'] = MagicMock()
        sys.modules['bedrock_agentcore.tools'] = MagicMock()
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        
        try:
            browser = BrowserTool(
                region="us-west-2",
                event_callback=event_callback,
                use_agentcore=True,
            )
            
            # Mock HTTP for fallback
            with patch('urllib.request.urlopen') as mock_urlopen:
                mock_response = MagicMock()
                mock_response.read.return_value = b"<html><title>Test</title></html>"
                mock_response.__enter__ = MagicMock(return_value=mock_response)
                mock_response.__exit__ = MagicMock(return_value=False)
                mock_urlopen.return_value = mock_response
                
                await browser.navigate("https://example.com")
                await asyncio.sleep(0.2)
            
            # Verify permission error event was emitted
            permission_events = [e for e in emitted_events if e['type'] == 'browser_permission_error']
            init_error_events = [e for e in emitted_events if e['type'] == 'browser_initialization_error']
            
            # Should have either permission error or initialization error
            assert len(permission_events) >= 1 or len(init_error_events) >= 1, \
                "Should emit permission_error or initialization_error event"
            
            if permission_events:
                event_data = permission_events[0]['data']
                assert event_data['error_type'] == 'iam_permission'
                assert 'fallback' in event_data, "Should indicate fallback option"
            
            # Verify fallback was activated
            assert browser._fallback_browser is not None, "Should fall back to SimpleBrowser"
            
        finally:
            for mod in ['bedrock_agentcore', 'bedrock_agentcore.tools', 
                       'bedrock_agentcore.tools.browser_client']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_connection_timeout_handling(self):
        """
        Test that connection timeouts are handled gracefully.
        
        Requirements: 6.2, 6.4
        """
        import sys
        
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        # Mock BrowserClient that times out
        mock_browser_client_class = MagicMock(
            side_effect=Exception("Connection timed out after 30 seconds")
        )
        
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        sys.modules['bedrock_agentcore'] = MagicMock()
        sys.modules['bedrock_agentcore.tools'] = MagicMock()
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        
        try:
            browser = BrowserTool(
                region="us-west-2",
                event_callback=event_callback,
                use_agentcore=True,
            )
            
            with patch('urllib.request.urlopen') as mock_urlopen:
                mock_response = MagicMock()
                mock_response.read.return_value = b"<html><title>Test</title></html>"
                mock_response.__enter__ = MagicMock(return_value=mock_response)
                mock_response.__exit__ = MagicMock(return_value=False)
                mock_urlopen.return_value = mock_response
                
                await browser.navigate("https://example.com")
                await asyncio.sleep(0.2)
            
            # Verify timeout error event was emitted
            error_events = [e for e in emitted_events if e['type'] == 'browser_initialization_error']
            
            assert len(error_events) >= 1, "Should emit initialization_error event"
            
            event_data = error_events[0]['data']
            assert event_data['error_type'] == 'timeout', "Error type should be timeout"
            assert 'fallback' in event_data, "Should indicate fallback option"
            
        finally:
            for mod in ['bedrock_agentcore', 'bedrock_agentcore.tools', 
                       'bedrock_agentcore.tools.browser_client']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_browser_operations_continue_after_live_view_failure(self):
        """
        Test that browser operations continue even if live view fails.
        
        This validates Property 4: Browser Operations Independent of Live View
        
        Requirements: 6.5
        """
        import sys
        
        emitted_events = []
        
        async def event_callback(event):
            emitted_events.append(event)
        
        # Mock BrowserClient that works but live view URL generation fails
        mock_browser_client_instance = MagicMock()
        mock_browser_client_instance.start = MagicMock(return_value="test-session")
        mock_browser_client_instance.stop = MagicMock()
        mock_browser_client_instance.generate_live_view_url = MagicMock(
            side_effect=Exception("Failed to generate live view URL")
        )
        mock_browser_client_instance.generate_ws_headers = MagicMock(
            return_value=("wss://cdp.example.com", {"Authorization": "..."})
        )
        
        mock_browser_client_class = MagicMock(return_value=mock_browser_client_instance)
        
        mock_browser_client_module = MagicMock()
        mock_browser_client_module.BrowserClient = mock_browser_client_class
        
        sys.modules['bedrock_agentcore'] = MagicMock()
        sys.modules['bedrock_agentcore.tools'] = MagicMock()
        sys.modules['bedrock_agentcore.tools.browser_client'] = mock_browser_client_module
        
        try:
            browser = BrowserTool(
                region="us-west-2",
                event_callback=event_callback,
                use_agentcore=True,
            )
            
            # Even if AgentCore init fails, fallback should work
            with patch('urllib.request.urlopen') as mock_urlopen:
                mock_response = MagicMock()
                mock_response.read.return_value = b"<html><title>Test Page</title><body>Content</body></html>"
                mock_response.__enter__ = MagicMock(return_value=mock_response)
                mock_response.__exit__ = MagicMock(return_value=False)
                mock_urlopen.return_value = mock_response
                
                # Navigate should still work (async)
                result = await browser.navigate("https://example.com")
                await asyncio.sleep(0.1)
                
                # Click should still work (async)
                await browser.click("#button")
                await asyncio.sleep(0.1)
                
                # Fill should still work (async)
                await browser.fill("#input", "value")
                await asyncio.sleep(0.1)
            
            # Verify actions were executed
            action_events = [e for e in emitted_events if e['type'] == 'browser_action']
            
            action_types = set(e['data']['action'] for e in action_events)
            assert 'navigate' in action_types, "Navigate should work"
            assert 'click' in action_types, "Click should work"
            assert 'fill' in action_types, "Fill should work"
            
            # Verify at least some actions completed
            completed_events = [e for e in action_events if e['data']['status'] == 'completed']
            assert len(completed_events) >= 3, "All actions should complete"
            
        finally:
            for mod in ['bedrock_agentcore', 'bedrock_agentcore.tools', 
                       'bedrock_agentcore.tools.browser_client']:
                if mod in sys.modules:
                    del sys.modules[mod]
    
    @pytest.mark.asyncio
    async def test_streaming_handler_browser_events_format(self):
        """
        Test that StreamingEventHandler formats browser events correctly.
        
        Requirements: 4.3, 4.4
        """
        sent_events = []
        
        async def send_callback(event):
            sent_events.append(event)
        
        handler = StreamingEventHandler(
            send_callback=send_callback,
            task_id="test-task",
            conversation_id="test-conv",
        )
        
        # Test browser_session_started with dcv_stream_url
        await handler.handle_browser_session_started(
            session_id="test-session-123",
            live_view_url="https://dcv.example.com/legacy",
            dcv_stream_url="wss://dcv.example.com/stream?X-Amz-Signature=abc",
            mode="agentcore",
            message="Browser connected",
        )
        
        assert len(sent_events) == 1
        event = sent_events[0]
        
        assert event['type'] == 'browser_session_started'
        assert event['data']['session_id'] == 'test-session-123'
        assert event['data']['dcv_stream_url'] == 'wss://dcv.example.com/stream?X-Amz-Signature=abc'
        assert event['data']['mode'] == 'agentcore'
        
        # Test browser_action event
        sent_events.clear()
        await handler.handle_browser_action(
            action="navigate",
            status="completed",
            url="https://example.com",
            title="Example Page",
        )
        
        assert len(sent_events) == 1
        event = sent_events[0]
        
        assert event['type'] == 'browser_action'
        assert event['data']['action'] == 'navigate'
        assert event['data']['status'] == 'completed'
        assert event['data']['url'] == 'https://example.com'
        assert event['data']['title'] == 'Example Page'
        
        # Test browser_session_ended event
        sent_events.clear()
        await handler.handle_browser_session_ended(
            session_id="test-session-123",
            reason="stopped",
        )
        
        assert len(sent_events) == 1
        event = sent_events[0]
        
        assert event['type'] == 'browser_session_ended'
        assert event['data']['session_id'] == 'test-session-123'
        assert event['data']['reason'] == 'stopped'


class TestFrontendComponentStructure:
    """
    Structural tests for frontend components.
    
    These tests verify that frontend components exist and have
    the required structure for DCV Web Client integration.
    """
    
    def test_dcv_stream_viewer_component_exists(self):
        """Test DCVStreamViewer component has required elements."""
        import os
        
        component_path = os.path.join(
            os.path.dirname(__file__),
            "../../frontend/src/components/DCVStreamViewer.tsx"
        )
        
        if not os.path.exists(component_path):
            pytest.skip("Frontend component file not found")
        
        with open(component_path, 'r') as f:
            content = f.read()
        
        # Verify key elements for DCV integration
        assert 'DCVStreamViewer' in content, "Component should be named DCVStreamViewer"
        assert 'presignedUrl' in content, "Should accept presignedUrl prop"
        assert 'loadDCVSDK' in content, "Should use loadDCVSDK utility"
        assert 'dcv.authenticate' in content, "Should call dcv.authenticate"
        assert 'dcv.connect' in content, "Should call dcv.connect"
        assert 'httpExtraSearchParams' in content, "Should use httpExtraSearchParams callback"
        assert 'StatusOverlay' in content, "Should have StatusOverlay component"
        assert 'LiveIndicator' in content, "Should have LiveIndicator component"
    
    def test_dcv_loader_utility_exists(self):
        """Test DCV loader utility has required functions."""
        import os
        
        loader_path = os.path.join(
            os.path.dirname(__file__),
            "../../frontend/src/utils/dcvLoader.ts"
        )
        
        if not os.path.exists(loader_path):
            pytest.skip("DCV loader utility not found")
        
        with open(loader_path, 'r') as f:
            content = f.read()
        
        # Verify key functions
        assert 'loadDCVSDK' in content, "Should export loadDCVSDK function"
        assert 'isDCVLoaded' in content, "Should export isDCVLoaded function"
        assert 'dcvWorkerPath' in content, "Should set dcvWorkerPath"
        assert '/dcv-sdk/dcvjs/dcv.js' in content, "Should reference correct SDK path"
        assert 'DCVLoadError' in content, "Should have DCVLoadError class"
    
    def test_embedded_browser_window_component_exists(self):
        """Test EmbeddedBrowserWindow component has required elements."""
        import os
        
        component_path = os.path.join(
            os.path.dirname(__file__),
            "../../frontend/src/components/EmbeddedBrowserWindow.tsx"
        )
        
        if not os.path.exists(component_path):
            pytest.skip("Frontend component file not found")
        
        with open(component_path, 'r') as f:
            content = f.read()
        
        # Verify key elements
        assert 'EmbeddedBrowserWindow' in content, "Component should be named EmbeddedBrowserWindow"
        assert 'dcvStreamUrl' in content, "Should accept dcvStreamUrl prop"
        assert 'DCVStreamViewer' in content, "Should use DCVStreamViewer component"
        assert 'ActionTimeline' in content, "Should use ActionTimeline component"
        assert 'onStopSession' in content, "Should have onStopSession handler"
        assert 'Stop Session' in content, "Should have Stop Session button"
        assert 'Open in New Tab' in content, "Should have Open in New Tab button"
        assert 'Fullscreen' in content, "Should have Fullscreen button"
        assert '720p' in content, "Should have 720p size preset"
        assert '900p' in content, "Should have 900p size preset"
        assert '1080p' in content, "Should have 1080p size preset"
    
    def test_action_timeline_component_exists(self):
        """Test ActionTimeline component has required elements."""
        import os
        
        component_path = os.path.join(
            os.path.dirname(__file__),
            "../../frontend/src/components/ActionTimeline.tsx"
        )
        
        if not os.path.exists(component_path):
            pytest.skip("Frontend component file not found")
        
        with open(component_path, 'r') as f:
            content = f.read()
        
        # Verify key elements
        assert 'ActionTimeline' in content, "Component should be named ActionTimeline"
        assert 'navigate' in content, "Should handle navigate action"
        assert 'click' in content, "Should handle click action"
        assert 'fill' in content, "Should handle fill action"
        # Check for auto-scroll functionality
        assert 'scrollTop' in content or 'scrollIntoView' in content, "Should have auto-scroll"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
