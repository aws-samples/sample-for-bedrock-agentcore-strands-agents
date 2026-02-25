// Zmead Browser Viewer Module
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
