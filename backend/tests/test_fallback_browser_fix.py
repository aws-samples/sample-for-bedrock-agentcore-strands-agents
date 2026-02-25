"""
Test to verify the fallback browser initialization fix.

This test ensures that when AgentCore is unavailable, the fallback
browser is properly initialized with await.
"""

import pytest
import asyncio
from unittest.mock import MagicMock, patch
from app.agent.tools.browser import BrowserTool


class TestFallbackBrowserFix:
    """Test fallback browser initialization fix."""
    
    @pytest.mark.asyncio
    async def test_fallback_browser_initialized_properly(self):
        """
        Test that fallback browser is properly initialized when AgentCore unavailable.
        
        This verifies the fix for the RuntimeWarning:
        "coroutine 'BrowserTool._initialize_fallback_browser' was never awaited"
        """
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        # Create tool with AgentCore disabled
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        
        # Ensure initialization (should use fallback)
        await tool._ensure_initialized()
        
        # Verify fallback browser is initialized
        assert tool._fallback_browser is not None, "Fallback browser should be initialized"
        assert tool._session_active is True, "Session should be active"
        assert tool._using_agentcore is False, "Should not be using AgentCore"
        
        # Give async tasks time to complete
        await asyncio.sleep(0.1)
        
        # Verify fallback mode event was emitted
        fallback_events = [e for e in events_received if e["type"] == "browser_fallback_mode"]
        assert len(fallback_events) >= 1, "Fallback mode event should be emitted"
        
        print("✓ Fallback browser properly initialized with await")
    
    @pytest.mark.asyncio
    async def test_navigate_works_in_fallback_mode(self):
        """
        Test that navigate works correctly in fallback mode.
        
        This verifies the fix for:
        "'NoneType' object has no attribute 'browser'"
        """
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        # Create tool with AgentCore disabled
        tool = BrowserTool(
            use_agentcore=False,
            event_callback=event_callback,
        )
        
        # Mock urllib to avoid actual HTTP requests
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.read.return_value = b"<html><title>Test Page</title><body>Test content</body></html>"
            mock_response.__enter__ = MagicMock(return_value=mock_response)
            mock_response.__exit__ = MagicMock(return_value=False)
            mock_urlopen.return_value = mock_response
            
            # Navigate should work without errors
            result = await tool._navigate_impl("https://example.com")
            
            # Verify navigation succeeded
            assert "Successfully navigated" in result, "Navigation should succeed"
            assert "Test Page" in result, "Should contain page title"
            assert tool._fallback_browser is not None, "Fallback browser should be initialized"
            
            print("✓ Navigate works correctly in fallback mode")
    
    @pytest.mark.asyncio
    async def test_no_runtime_warning_on_fallback(self):
        """
        Test that no RuntimeWarning is raised when using fallback mode.
        
        This is a regression test for the async/await fix.
        """
        import warnings
        
        events_received = []
        
        async def event_callback(event):
            events_received.append(event)
        
        # Capture warnings
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            
            # Create tool and initialize
            tool = BrowserTool(
                use_agentcore=False,
                event_callback=event_callback,
            )
            
            await tool._ensure_initialized()
            
            # Give async tasks time to complete
            await asyncio.sleep(0.1)
            
            # Check for RuntimeWarning about unawaited coroutine
            runtime_warnings = [
                warning for warning in w 
                if issubclass(warning.category, RuntimeWarning) 
                and "was never awaited" in str(warning.message)
            ]
            
            assert len(runtime_warnings) == 0, f"Should not have RuntimeWarning about unawaited coroutine. Got: {runtime_warnings}"
            
            print("✓ No RuntimeWarning raised")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
