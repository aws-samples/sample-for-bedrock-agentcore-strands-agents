"""
Browser Viewer Server for Zmead AI.

Provides a local HTTP server that hosts the DCV Web Client SDK
for viewing AgentCore Browser sessions in real-time.

Uses Python's built-in http.server to avoid blocking issues with uvicorn/FastAPI.
"""

import os
import json
import socket
import threading
import logging
from pathlib import Path
from typing import Optional
from http.server import HTTPServer, SimpleHTTPRequestHandler

logger = logging.getLogger(__name__)


class BrowserViewerServer:
    """Server for viewing AgentCore Browser sessions with DCV streaming."""
    
    def __init__(self, browser_client, port: int = 8765):
        """
        Initialize the viewer server.
        
        Args:
            browser_client: BrowserClient instance with active session
            port: Port to run the viewer server on
        """
        self.browser_client = browser_client
        self.port = port
        self.server_thread = None
        self.server = None
        self.is_running = False
        self.has_control = False
        
        # Setup directory structure
        self.package_dir = Path(__file__).parent
        self.static_dir = self.package_dir / "viewer_static"
        self.js_dir = self.static_dir / "js"
        self.css_dir = self.static_dir / "css"
        self.dcv_dir = self.static_dir / "dcvjs"
        
        # Create directories
        for directory in [self.static_dir, self.js_dir, self.css_dir, self.dcv_dir]:
            directory.mkdir(parents=True, exist_ok=True)
        
        # Create static files
        self._create_static_files()
        
        # Copy DCV SDK if available
        self._setup_dcv_sdk()
    
    def _setup_dcv_sdk(self):
        """Setup DCV SDK files - check if already present in viewer_static/dcvjs."""
        dcv_js_path = self.dcv_dir / "dcv.js"
        lib_dir = self.dcv_dir / "lib"
        
        # Check if DCV SDK is already present with lib folder
        if dcv_js_path.exists() and lib_dir.exists():
            file_size = dcv_js_path.stat().st_size
            if file_size > 100000:  # Real DCV SDK is ~2MB
                logger.info(f"DCV SDK found at {dcv_js_path} ({file_size:,} bytes)")
                return
            else:
                logger.warning(f"DCV SDK file appears to be a placeholder ({file_size} bytes)")
        
        # Try to copy from frontend/public/dcv-sdk if available (has complete lib folder)
        source_dcv_dir = Path(__file__).parent.parent.parent.parent.parent / "frontend" / "public" / "dcv-sdk" / "dcvjs"
        
        if not source_dcv_dir.exists():
            # Fallback to agentcore-on-aws-demo
            source_dcv_dir = Path("/Users/xiaowely/ws/git/agentcore-on-aws-demo/interactive_tools/static/dcvjs")
        
        if source_dcv_dir.exists():
            import shutil
            
            # Remove existing dcvjs folder and copy fresh
            if self.dcv_dir.exists():
                shutil.rmtree(self.dcv_dir)
            
            shutil.copytree(source_dcv_dir, self.dcv_dir)
            logger.info(f"Copied complete DCV SDK from {source_dcv_dir}")
        else:
            logger.warning(
                "DCV SDK not found. Live view requires the Amazon DCV Web Client SDK. "
                "Download from: https://d1uj6qtbmh3dt5.cloudfront.net/webclientsdk/nice-dcv-web-client-sdk-1.9.100-952.zip"
            )
    
    def _create_static_files(self):
        """Create the JavaScript and CSS files."""
        # Create viewer.js
        # NOTE: DCV SDK is loaded as a global script (window.dcv), not as an ES6 module
        js_content = '''// Zmead Browser Viewer Module
// DCV SDK is loaded globally via <script> tag (window.dcv)

export class BrowserLiveViewer {
    constructor(presignedUrl, containerId = 'dcv-display') {
        this.displayLayoutRequested = false;
        this.presignedUrl = presignedUrl;
        this.containerId = containerId;
        this.connection = null;
        this.desiredWidth = 1280;
        this.desiredHeight = 720;
        this.debugMode = false;
    }

    httpExtraSearchParamsCallBack(method, url, body, returnType) {
        const parsedUrl = new URL(this.presignedUrl);
        return parsedUrl.searchParams;
    }

    displayLayoutCallback(serverWidth, serverHeight, heads) {
        const display = document.getElementById(this.containerId);
        display.style.width = `${this.desiredWidth}px`;
        display.style.height = `${this.desiredHeight}px`;

        if (this.connection && !this.displayLayoutRequested) {
            this.connection.requestDisplayLayout([{
                name: "Main Display",
                rect: { x: 0, y: 0, width: this.desiredWidth, height: this.desiredHeight },
                primary: true
            }]);
            this.displayLayoutRequested = true;
        }
    }

    async connect() {
        return new Promise((resolve, reject) => {
            // Check if DCV SDK is loaded globally
            if (typeof window.dcv === 'undefined') {
                reject(new Error('DCV SDK not loaded. Make sure dcv.js is loaded before initializing the viewer.'));
                return;
            }

            const dcv = window.dcv;

            if (dcv.setLogLevel) {
                dcv.setLogLevel(this.debugMode ? dcv.LogLevel.DEBUG : dcv.LogLevel.INFO);
            }

            dcv.authenticate(this.presignedUrl, {
                promptCredentials: () => {},
                error: (auth, error) => {
                    console.error('[Viewer] DCV auth error:', error);
                    reject(error);
                },
                success: (auth, result) => {
                    if (result && result[0]) {
                        const { sessionId, authToken } = result[0];
                        this.connectToSession(sessionId, authToken, resolve, reject);
                    } else {
                        reject(new Error('No session data in auth result'));
                    }
                },
                httpExtraSearchParams: this.httpExtraSearchParamsCallBack.bind(this)
            });
        });
    }

    connectToSession(sessionId, authToken, resolve, reject) {
        const dcv = window.dcv;

        dcv.connect({
            url: this.presignedUrl,
            sessionId: sessionId,
            authToken: authToken,
            divId: this.containerId,
            observers: {
                httpExtraSearchParams: this.httpExtraSearchParamsCallBack.bind(this),
                displayLayout: this.displayLayoutCallback.bind(this)
            }
        })
        .then(connection => {
            this.connection = connection;
            console.log('[Viewer] Connected successfully');
            resolve(connection);
        })
        .catch(error => {
            console.error('[Viewer] Connection failed:', error);
            reject(error);
        });
    }

    setDisplaySize(width, height) {
        this.desiredWidth = width;
        this.desiredHeight = height;
        if (this.connection) {
            this.displayLayoutRequested = false;
            this.displayLayoutCallback(0, 0, []);
        }
    }

    disconnect() {
        if (this.connection) {
            this.connection.disconnect();
            this.connection = null;
        }
    }
}
'''
        js_file = self.js_dir / "viewer.js"
        with open(js_file, 'w', encoding='utf-8') as f:
            f.write(js_content)
        
        # Create viewer.css
        css_content = '''/* Zmead Browser Viewer Styles */
* { margin: 0; padding: 0; box-sizing: border-box; }
body { 
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #1a1a2e;
    height: 100vh;
    overflow: hidden;
}
.container { display: flex; flex-direction: column; height: 100vh; }
.header { 
    background: #16213e; 
    color: white; 
    padding: 8px 16px;
    display: flex;
    justify-content: space-between;
    align-items: center;
}
.header h2 { font-size: 14px; font-weight: 500; }
.viewer-wrapper {
    flex: 1;
    display: flex;
    justify-content: center;
    align-items: center;
    background: #0f0f23;
    overflow: hidden;
}
#dcv-display { 
    background: #000;
    border-radius: 4px;
    box-shadow: 0 4px 20px rgba(0,0,0,0.5);
}
.controls {
    background: #16213e;
    padding: 8px 16px;
    display: flex;
    gap: 12px;
    align-items: center;
}
button {
    padding: 6px 12px;
    border: 1px solid #3a4a6b;
    background: #1a2744;
    color: #e0e0e0;
    border-radius: 4px;
    cursor: pointer;
    font-size: 12px;
    transition: all 0.2s;
}
button:hover { background: #2a3a5a; }
button.active { background: #0073bb; border-color: #0073bb; color: white; }
.btn-control { background: #28a745; border-color: #28a745; }
.btn-control:hover { background: #218838; }
.btn-release { background: #dc3545; border-color: #dc3545; }
.btn-release:hover { background: #c82333; }
#status { margin-left: auto; font-size: 12px; color: #9ca3af; }
.live-badge {
    display: flex;
    align-items: center;
    gap: 6px;
    background: rgba(220, 38, 38, 0.9);
    padding: 4px 10px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 600;
}
.live-dot {
    width: 6px;
    height: 6px;
    background: white;
    border-radius: 50%;
    animation: pulse 2s infinite;
}
@keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.5; }
}
.error-display {
    padding: 40px;
    text-align: center;
    color: white;
}
.error-display h3 { color: #dc3545; margin-bottom: 16px; }
.error-display p { color: #9ca3af; line-height: 1.6; }
'''
        css_file = self.css_dir / "viewer.css"
        with open(css_file, 'w', encoding='utf-8') as f:
            f.write(css_content)
    
    def _generate_html(self, presigned_url: str) -> str:
        """Generate the viewer HTML."""
        session_id = self.browser_client.session_id if self.browser_client else "unknown"
        return f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Zmead Browser Viewer</title>
    <link rel="stylesheet" href="/static/css/viewer.css">
</head>
<body>
    <div class="container">
        <div class="header">
            <h2>🌐 Browser Session: {session_id[:20]}...</h2>
            <div class="live-badge"><span class="live-dot"></span>LIVE</div>
        </div>
        <div class="viewer-wrapper">
            <div id="dcv-display"></div>
        </div>
        <div class="controls">
            <button id="take-control" class="btn-control" onclick="takeControl()">🎮 Take Control</button>
            <button id="release-control" class="btn-release" onclick="releaseControl()" style="display:none;">🚫 Release</button>
            <button onclick="setSize(1280, 720)" id="s720">720p</button>
            <button onclick="setSize(1600, 900)" id="s900" class="active">900p</button>
            <button onclick="setSize(1920, 1080)" id="s1080">1080p</button>
            <span id="status">Connecting...</span>
        </div>
    </div>
    <script src="/static/dcvjs/dcv.js"></script>
    <script type="module">
        import {{ BrowserLiveViewer }} from '/static/js/viewer.js';
        let viewer = null;
        
        window.takeControl = async () => {{
            const res = await fetch('/api/take-control', {{method: 'POST'}});
            const data = await res.json();
            if (data.status === 'success') {{
                document.getElementById('take-control').style.display = 'none';
                document.getElementById('release-control').style.display = 'inline-block';
                document.getElementById('status').textContent = '🎮 You have control';
            }}
        }};
        
        window.releaseControl = async () => {{
            const res = await fetch('/api/release-control', {{method: 'POST'}});
            const data = await res.json();
            if (data.status === 'success') {{
                document.getElementById('take-control').style.display = 'inline-block';
                document.getElementById('release-control').style.display = 'none';
                document.getElementById('status').textContent = 'Automation active';
            }}
        }};
        
        window.setSize = (w, h) => {{
            if (viewer) {{
                viewer.setDisplaySize(w, h);
                document.querySelectorAll('.controls button[id^="s"]').forEach(b => b.classList.remove('active'));
                event.target.classList.add('active');
                document.getElementById('status').textContent = `Display: ${{w}}×${{h}}`;
            }}
        }};
        
        async function init() {{
            try {{
                document.getElementById('status').textContent = 'Initializing...';
                viewer = new BrowserLiveViewer('{presigned_url}', 'dcv-display');
                viewer.setDisplaySize(1600, 900);
                await viewer.connect();
                document.getElementById('status').textContent = 'Connected - 1600×900';
            }} catch (e) {{
                console.error('Viewer error:', e);
                document.getElementById('status').textContent = 'Error: ' + e.message;
                document.getElementById('dcv-display').innerHTML = `
                    <div class="error-display">
                        <h3>Connection Failed</h3>
                        <p>${{e.message}}</p>
                        <p>Please check the console for details.</p>
                    </div>`;
            }}
        }}
        document.addEventListener('DOMContentLoaded', init);
    </script>
</body>
</html>'''

    
    def start(self) -> str:
        """Start the viewer server and return the URL."""
        
        def is_port_available(port: int) -> bool:
            """Check if a port is available."""
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(('127.0.0.1', port))  # Bind to localhost only (B104)
                    return True
            except OSError:
                return False
        
        # Find an available port starting from self.port
        actual_port = self.port
        for offset in range(10):  # Try up to 10 ports
            test_port = self.port + offset
            if is_port_available(test_port):
                actual_port = test_port
                break
        else:
            logger.warning(f"Could not find available port in range {self.port}-{self.port + 9}")
            return None
        
        self._actual_port = actual_port
        browser_client = self.browser_client
        static_dir = self.static_dir
        generate_html = self._generate_html
        
        class ViewerHandler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(static_dir), **kwargs)
            
            def do_GET(self):
                if self.path == '/' or self.path == '/index.html':
                    self.send_viewer_page()
                elif self.path == '/api/presigned-url':
                    self.send_presigned_url()
                elif self.path == '/api/session-info':
                    self.send_session_info()
                elif self.path == '/health':
                    self.send_json({"status": "ok"})
                elif self.path.startswith('/static/'):
                    # Serve static files - remove '/static' prefix
                    self.path = self.path[7:]
                    super().do_GET()
                else:
                    super().do_GET()
            
            def do_POST(self):
                if self.path == '/api/take-control':
                    try:
                        browser_client.take_control()
                        self.send_json({"status": "success", "has_control": True})
                    except Exception as e:
                        self.send_json({"status": "error", "message": str(e)}, 500)
                elif self.path == '/api/release-control':
                    try:
                        browser_client.release_control()
                        self.send_json({"status": "success", "has_control": False})
                    except Exception as e:
                        self.send_json({"status": "error", "message": str(e)}, 500)
                else:
                    self.send_error(404)
            
            def send_viewer_page(self):
                try:
                    presigned_url = browser_client.generate_live_view_url(expires=300)
                    html = generate_html(presigned_url)
                    self.send_response(200)
                    self.send_header('Content-type', 'text/html')
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.end_headers()
                    self.wfile.write(html.encode())
                except Exception as e:
                    self.send_error(500, str(e))
            
            def send_presigned_url(self):
                try:
                    presigned_url = browser_client.generate_live_view_url(expires=300)
                    self.send_json({"presigned_url": presigned_url, "expires_in": 300})
                except Exception as e:
                    self.send_json({"error": str(e)}, 500)
            
            def send_session_info(self):
                self.send_json({
                    "session_id": browser_client.session_id if browser_client else None,
                    "has_control": False,
                })
            
            def send_json(self, data, status=200):
                self.send_response(status)
                self.send_header('Content-type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())
            
            def log_message(self, format, *args):
                # Suppress logging to avoid noise
                pass
        
        def run_server():
            try:
                self.server = HTTPServer(('127.0.0.1', actual_port), ViewerHandler)  # Bind to localhost only (B104)
                self.server.serve_forever()
            except Exception as e:
                logger.error(f"Viewer server error: {e}")
        
        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()
        self.is_running = True
        
        viewer_url = f"http://127.0.0.1:{actual_port}"
        logger.info(f"Browser viewer server starting at {viewer_url}")
        
        return viewer_url
    
    def stop(self):
        """Stop the viewer server."""
        if self.server:
            self.server.shutdown()
        self.is_running = False
        logger.info("Browser viewer server stopped")
