import { useEffect, useRef, useState } from 'react';

interface AgentCoreLiveViewerProps {
  presignedUrl: string;
  onConnected?: () => void;
  onDisconnected?: () => void;
  onError?: (error: string) => void;
}

type ConnectionStatus = 'connecting' | 'connected' | 'error' | 'closed';

/**
 * AgentCoreLiveViewer Component
 *
 * Uses DCV SDK to connect to AWS AgentCore Browser live view.
 * Based on the working Flask implementation pattern.
 */
export function AgentCoreLiveViewer({
  presignedUrl,
  onConnected,
  onDisconnected,
  onError,
}: AgentCoreLiveViewerProps) {
  const [status, setStatus] = useState<ConnectionStatus>('connecting');
  const [errorMessage, setErrorMessage] = useState<string>('');
  const connectionRef = useRef<any>(null);
  const mountedRef = useRef(true);
  const cleanupInProgressRef = useRef(false);
  const displayId = useRef('dcv-display-' + Math.random().toString(36).substr(2, 9)).current;

  // Global error handler to suppress DCV SDK cleanup errors
  useEffect(() => {
    const handleDCVError = (event: ErrorEvent) => {
      if (cleanupInProgressRef.current &&
          event.message &&
          (event.message.includes('Cannot read properties of null') ||
           event.message.includes('reading \'update\''))) {
        event.preventDefault();
        event.stopPropagation();
        console.log('🔇 Suppressed DCV SDK cleanup error (expected during unmount)');
        return false;
      }
    };

    window.addEventListener('error', handleDCVError);
    return () => window.removeEventListener('error', handleDCVError);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    cleanupInProgressRef.current = false;
    setStatus('connecting');
    setErrorMessage('');

    console.log('🔌 Initializing DCV SDK connection');
    console.log('📝 Full presigned URL:', presignedUrl);

    // Parse URL to debug
    try {
      const url = new URL(presignedUrl);
      console.log('🔍 URL details:', {
        protocol: url.protocol,
        host: url.host,
        pathname: url.pathname,
        searchParams: Array.from(url.searchParams.entries()).map(([k, v]) => `${k}=${v.substring(0, 20)}...`)
      });
    } catch (e) {
      console.error('❌ Invalid presigned URL:', e);
    }

    // @ts-ignore - DCV SDK is loaded globally via public/dcv-sdk
    if (typeof window.dcv === 'undefined') {
      const msg = 'DCV SDK not loaded. Please check that dcv.js is available.';
      setStatus('error');
      setErrorMessage(msg);
      onError?.(msg);
      return;
    }

    try {
      // @ts-ignore
      const dcv = window.dcv;

      // Set log level
      if (dcv.setLogLevel) {
        dcv.setLogLevel(dcv.LogLevel.INFO);
      }

      // Callback to provide presigned URL query parameters
      // This is called by DCV SDK for each HTTP/WebSocket request
      // Note: We don't use the passed parameters, just return the presigned URL's query params
      const httpExtraSearchParamsCb = () => {
        const searchParams = new URL(presignedUrl).searchParams;
        return searchParams;
      };

      // Step 1: Authenticate with presigned URL
      dcv.authenticate(presignedUrl, {
        promptCredentials: () => {},
        error: (_auth: any, error: any) => {
          if (!mountedRef.current) return;
          console.error('❌ DCV authentication error:', error);
          const msg = `Authentication failed: ${error.message || error.code || 'Unknown error'}`;
          setStatus('error');
          setErrorMessage(msg);
          onError?.(msg);
        },
        success: (_auth: any, result: any) => {
          if (!mountedRef.current) return;
          if (result && result[0]) {
            const { sessionId, authToken } = result[0];
            console.log('✅ DCV authenticated, sessionId:', sessionId);

            // Step 2: Connect to DCV stream
            dcv.connect({
              url: presignedUrl,
              sessionId,
              authToken,
              divId: displayId,
              observers: {
                httpExtraSearchParams: httpExtraSearchParamsCb,
              }
            })
            .then((connection: any) => {
              if (!mountedRef.current) return;
              console.log('✅ DCV connected successfully');
              connectionRef.current = connection;
              setStatus('connected');
              setErrorMessage('');
              onConnected?.();
            })
            .catch((err: any) => {
              if (!mountedRef.current) return;
              console.error('❌ DCV connection error:', err);
              const msg = `Connection failed: ${err.message || err.code || 'Unknown error'}`;
              setStatus('error');
              setErrorMessage(msg);
              onError?.(msg);
            });
          } else {
            const msg = 'No session data in authentication result';
            setStatus('error');
            setErrorMessage(msg);
            onError?.(msg);
          }
        },
        httpExtraSearchParams: httpExtraSearchParamsCb
      });
    } catch (err) {
      console.error('❌ DCV SDK error:', err);
      const msg = err instanceof Error ? err.message : 'Failed to initialize DCV SDK';
      setStatus('error');
      setErrorMessage(msg);
      onError?.(msg);
    }

    return () => {
      mountedRef.current = false;
      cleanupInProgressRef.current = true;

      if (connectionRef.current) {
        try {
          console.log('🔌 Disconnecting DCV connection...');
          if (connectionRef.current.disconnect) {
            connectionRef.current.disconnect();
          }
          if (onDisconnected) {
            onDisconnected();
          }
        } catch (e) {
          const errorMessage = e instanceof Error ? e.message : String(e);
          if (!errorMessage.includes('Cannot read properties of null')) {
            console.error('Error disconnecting DCV:', e);
          }
        } finally {
          connectionRef.current = null;
        }
      }
    };
    // Only reconnect when presignedUrl changes, not when callbacks change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [presignedUrl]);

  return (
    <div className="agentcore-live-viewer" style={{ position: 'relative', minHeight: '500px', width: '100%', backgroundColor: '#1a1a2e' }}>
      {/* DCV display container - DCV SDK will render here */}
      <div
        id={displayId}
        style={{
          width: '100%',
          height: '100%',
          minHeight: '500px',
          backgroundColor: '#1a1a2e',
        }}
      />

      {/* Status overlay */}
      {status !== 'connected' && (
        <div
          style={{
            position: 'absolute',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: 'rgba(0, 0, 0, 0.8)',
            zIndex: 10,
          }}
        >
          <div style={{ textAlign: 'center', color: 'white', maxWidth: '500px', padding: '2rem' }}>
            {status === 'connecting' && (
              <>
                <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🔌</div>
                <div style={{ fontSize: '1.125rem', fontWeight: 500, marginBottom: '0.5rem', color: '#3b82f6' }}>
                  Connecting to browser stream...
                </div>
                <div style={{ fontSize: '0.875rem', color: '#9ca3af' }}>
                  Please wait...
                </div>
              </>
            )}
            {status === 'error' && (
              <>
                <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>❌</div>
                <div style={{ fontSize: '1.125rem', fontWeight: 500, marginBottom: '0.5rem', color: '#ef4444' }}>
                  Connection Error
                </div>
                <div style={{ fontSize: '0.875rem', color: '#9ca3af', lineHeight: '1.5' }}>
                  {errorMessage || 'Failed to connect to live view'}
                </div>
                <button
                  onClick={() => window.open(presignedUrl, '_blank')}
                  style={{
                    marginTop: '1.5rem',
                    padding: '0.5rem 1rem',
                    backgroundColor: '#6b7280',
                    color: 'white',
                    border: 'none',
                    borderRadius: '0.375rem',
                    cursor: 'pointer',
                    fontSize: '0.875rem',
                    fontWeight: 500,
                  }}
                >
                  Open in New Tab
                </button>
              </>
            )}
            {status === 'closed' && (
              <>
                <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🔌</div>
                <div style={{ fontSize: '1.125rem', fontWeight: 500, color: '#6b7280' }}>
                  Connection Closed
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Live indicator */}
      {status === 'connected' && (
        <div
          style={{
            position: 'absolute',
            top: '1rem',
            right: '1rem',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            padding: '0.5rem 1rem',
            backgroundColor: 'rgba(220, 38, 38, 0.9)',
            borderRadius: '0.375rem',
            color: 'white',
            fontSize: '0.875rem',
            fontWeight: 600,
            zIndex: 20,
          }}
        >
          <span
            style={{
              width: '0.5rem',
              height: '0.5rem',
              backgroundColor: 'white',
              borderRadius: '50%',
              animation: 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
            }}
          />
          LIVE
        </div>
      )}
    </div>
  );
}
