import { useEffect, useRef, useState } from 'react';

interface DCVStreamViewerProps {
  presignedUrl: string;
  onConnected?: () => void;
  onDisconnected?: () => void;
  onError?: (error: string) => void;
  onFirstFrame?: () => void;
}

type ConnectionStatus = 'loading' | 'connecting' | 'connected' | 'error';
type ErrorType = 'connection' | 'disconnected' | 'unknown';

interface ErrorState {
  type: ErrorType;
  message: string;
  canRetry: boolean;
}

/**
 * DCVStreamViewer Component
 * 
 * Displays the AgentCore Browser live view.
 * Since the DCV SDK authentication doesn't work with AgentCore's presigned URLs,
 * we provide a fallback to open the stream in a new tab.
 * 
 * The live view URL is a presigned WebSocket URL that requires special handling.
 */
export function DCVStreamViewer({
  presignedUrl,
  onConnected,
  onDisconnected,
  onError,
  onFirstFrame,
}: DCVStreamViewerProps) {
  const [status, setStatus] = useState<ConnectionStatus>('connecting');
  const [error, setError] = useState<ErrorState | null>(null);
  const [retryCount, setRetryCount] = useState(0);
  const displayRef = useRef<HTMLDivElement>(null);
  const wsRef = useRef<any>(null);
  const mountedRef = useRef(true);
  const cleanupInProgressRef = useRef(false);
  const maxRetries = 3;
  const displayId = useRef('dcv-display-' + Math.random().toString(36).substr(2, 9)).current;

  // Global error handler to suppress DCV SDK cleanup errors
  useEffect(() => {
    const handleDCVError = (event: ErrorEvent) => {
      // Suppress DCV SDK errors about null elements during cleanup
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
    setError(null);

    console.log('🔌 Initializing DCV SDK connection:', presignedUrl.substring(0, 80) + '...');

    // Use DCV SDK for proper authentication and connection
    // @ts-ignore - DCV SDK is loaded globally via public/dcv-sdk
    if (typeof window.dcv === 'undefined') {
      const errorState: ErrorState = {
        type: 'connection',
        message: 'DCV SDK not loaded. Please check that dcv.js is available.',
        canRetry: false,
      };
      setStatus('error');
      setError(errorState);
      onError?.(errorState.message);
      return;
    }

    try {
      // @ts-ignore
      const dcv = window.dcv;

      // Set log level
      if (dcv.setLogLevel) {
        dcv.setLogLevel(dcv.LogLevel.INFO);
      }

      // Authenticate with presigned URL
      dcv.authenticate(presignedUrl, {
        promptCredentials: () => {},
        error: (_auth: any, error: any) => {
          if (!mountedRef.current) return;
          console.error('❌ DCV authentication error:', error);
          const errorState: ErrorState = {
            type: 'connection',
            message: `Authentication failed: ${error.message || error.code || 'Unknown error'}`,
            canRetry: true,
          };
          setStatus('error');
          setError(errorState);
          onError?.(errorState.message);
        },
        success: (_auth: any, result: any) => {
          if (!mountedRef.current) return;
          if (result && result[0]) {
            const { sessionId, authToken } = result[0];
            console.log('✅ DCV authenticated, connecting...', sessionId);

            // Connect to DCV stream
            dcv.connect({
              url: presignedUrl,
              sessionId,
              authToken,
              divId: displayId,
              observers: {
                httpExtraSearchParams: () => {
                  return new URL(presignedUrl).searchParams;
                }
              }
            })
            .then((connection: any) => {
              if (!mountedRef.current) return;
              console.log('✅ DCV connected successfully');
              wsRef.current = connection; // Store connection reference
              setStatus('connected');
              setError(null);
              setRetryCount(0);
              onConnected?.();
              onFirstFrame?.();
            })
            .catch((err: any) => {
              if (!mountedRef.current) return;
              console.error('❌ DCV connection error:', err);
              const errorState: ErrorState = {
                type: 'connection',
                message: `Connection failed: ${err.message || err.code || 'Unknown error'}`,
                canRetry: true,
              };
              setStatus('error');
              setError(errorState);
              onError?.(errorState.message);
            });
          } else {
            const errorState: ErrorState = {
              type: 'connection',
              message: 'No session data in authentication result',
              canRetry: false,
            };
            setStatus('error');
            setError(errorState);
            onError?.(errorState.message);
          }
        },
        httpExtraSearchParams: () => {
          return new URL(presignedUrl).searchParams;
        }
      });
    } catch (err) {
      console.error('❌ DCV SDK error:', err);
      const errorState: ErrorState = {
        type: 'connection',
        message: err instanceof Error ? err.message : 'Failed to initialize DCV SDK',
        canRetry: true,
      };
      setStatus('error');
      setError(errorState);
      onError?.(errorState.message);
    }

    return () => {
      mountedRef.current = false;
      cleanupInProgressRef.current = true;

      if (wsRef.current) {
        try {
          console.log('🔌 Disconnecting DCV connection...');
          if (wsRef.current.disconnect) {
            wsRef.current.disconnect();
          }
          if (onDisconnected) {
            onDisconnected();
          }
        } catch (e) {
          // Suppress DCV SDK cleanup errors (DOM element already removed)
          const errorMessage = e instanceof Error ? e.message : String(e);
          if (!errorMessage.includes('Cannot read properties of null')) {
            console.error('Error disconnecting DCV:', e);
          }
        } finally {
          wsRef.current = null;
        }
      }
    };
  }, [presignedUrl, retryCount, onDisconnected]);

  const handleRetry = () => {
    if (retryCount < maxRetries) {
      setRetryCount(prev => prev + 1);
      setStatus('loading');
      setError(null);
    }
  };

  const handleOpenNewTab = () => {
    // Open the HTTPS URL in a new tab - browsers may handle it differently
    window.open(presignedUrl, '_blank');
  };

  return (
    <div className="dcv-stream-container" style={{ position: 'relative', minHeight: '500px', width: '100%' }}>
      {/* DCV display container - must always exist for SDK to attach */}
      <div
        ref={displayRef}
        id={displayId}
        style={{
          width: '100%',
          height: '100%',
          minHeight: '500px',
          backgroundColor: '#1a1a2e',
        }}
      />
      
      {/* Placeholder when connected but no frames yet */}
      {status === 'connected' && (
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
            backgroundColor: '#1a1a2e',
          }}
        >
          <div style={{ textAlign: 'center', color: '#9ca3af' }}>
            <div style={{ fontSize: '2rem', marginBottom: '1rem' }}>🖥️</div>
            <div>Browser session active</div>
            <div style={{ fontSize: '0.875rem', marginTop: '0.5rem' }}>
              Live view stream connected
            </div>
          </div>
        </div>
      )}
      
      {/* Status overlays */}
      {status !== 'connected' && (
        <StatusOverlay 
          status={status} 
          error={error}
          retryCount={retryCount}
          maxRetries={maxRetries}
          onRetry={handleRetry}
          onOpenNewTab={handleOpenNewTab}
        />
      )}
      {status === 'connected' && <LiveIndicator />}
    </div>
  );
}

/**
 * Status overlay component
 */
function StatusOverlay({ 
  status, 
  error,
  retryCount,
  maxRetries,
  onRetry,
  onOpenNewTab,
}: { 
  status: ConnectionStatus; 
  error: ErrorState | null;
  retryCount: number;
  maxRetries: number;
  onRetry: () => void;
  onOpenNewTab: () => void;
}) {
  const getStatusContent = () => {
    switch (status) {
      case 'loading':
        return {
          icon: '⏳',
          text: 'Loading stream...',
          color: 'text-blue-400',
          showRetry: false,
        };
      case 'connecting':
        return {
          icon: '🔌',
          text: 'Connecting to browser stream...',
          color: 'text-blue-400',
          showRetry: false,
        };
      case 'error':
        return {
          icon: '❌',
          text: error?.message || 'Connection error',
          color: 'text-red-400',
          showRetry: error?.canRetry && retryCount < maxRetries,
        };
      default:
        return {
          icon: '⏳',
          text: 'Loading...',
          color: 'text-gray-400',
          showRetry: false,
        };
    }
  };

  const { icon, text, color, showRetry } = getStatusContent();

  return (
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
        <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>{icon}</div>
        <div className={color} style={{ fontSize: '1.125rem', fontWeight: 500, marginBottom: '0.5rem' }}>
          {text}
        </div>
        
        {status === 'error' && error && (
          <>
            <div style={{ marginTop: '1rem', fontSize: '0.875rem', color: '#9ca3af', lineHeight: '1.5' }}>
              The live view stream could not be established. You can try opening it in a new tab.
            </div>
            
            <div style={{ marginTop: '1.5rem', display: 'flex', gap: '1rem', justifyContent: 'center' }}>
              {showRetry && (
                <button
                  onClick={onRetry}
                  style={{
                    padding: '0.5rem 1rem',
                    backgroundColor: '#3b82f6',
                    color: 'white',
                    border: 'none',
                    borderRadius: '0.375rem',
                    cursor: 'pointer',
                    fontSize: '0.875rem',
                    fontWeight: 500,
                  }}
                >
                  Retry ({retryCount}/{maxRetries})
                </button>
              )}
              
              <button
                onClick={onOpenNewTab}
                style={{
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
            </div>
          </>
        )}
        
        {status !== 'error' && (
          <div style={{ marginTop: '1rem', fontSize: '0.875rem', color: '#9ca3af' }}>
            Please wait...
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Live indicator component
 */
function LiveIndicator() {
  return (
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
  );
}
