import { useState } from 'react';
import { ActionTimeline } from './ActionTimeline';
import type { BrowserAction } from '../types';

interface EmbeddedBrowserWindowProps {
  presignedUrl: string | null;
  viewerUrl?: string | null;  // Local viewer server URL for iframe embedding
  actions: BrowserAction[];
  isActive: boolean;
  mode?: 'agentcore' | 'fallback';
  error?: {
    type: string;
    message: string;
    fallback?: string;
  } | null;
  onStopSession: () => void;
}

/**
 * EmbeddedBrowserWindow Component
 * 
 * Displays an embedded browser window with:
 * - Header with title, status, and control buttons
 * - IFrame viewer (preferred) or DCVStreamViewer for live browser stream
 * - ActionTimeline showing browser actions
 * - Error handling for initialization failures
 * 
 * Requirements: 2.1, 2.5, 5.1, 5.4, 5.5, 5.6, 6.2, 6.3, 6.4, 6.5
 */
export function EmbeddedBrowserWindow({
  presignedUrl,
  viewerUrl,
  actions,
  isActive,
  mode = 'agentcore',
  error = null,
  onStopSession,
}: EmbeddedBrowserWindowProps) {
  const [isConnected, setIsConnected] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [iframeLoaded, setIframeLoaded] = useState(false);

  // Subtask 5.2: Handle fullscreen toggle
  const handleFullscreen = () => {
    const container = document.getElementById('embedded-browser-container');
    if (!container) return;

    if (!document.fullscreenElement) {
      container.requestFullscreen().then(() => {
        setIsFullscreen(true);
      }).catch((err) => {
        console.error('Error attempting to enable fullscreen:', err);
      });
    } else {
      document.exitFullscreen().then(() => {
        setIsFullscreen(false);
      });
    }
  };

  // Subtask 5.2: Handle open in new tab
  const handleOpenInNewTab = () => {
    if (presignedUrl) {
      window.open(presignedUrl, '_blank', 'noopener,noreferrer');
    }
  };

  // Determine if we should show the viewer
  // Only use local viewer server URL for iframe embedding
  const isLocalViewerUrl = viewerUrl?.includes('127.0.0.1') || viewerUrl?.includes('localhost');
  
  // Use iframe viewer if we have a local viewer server URL
  const useIframeViewer = isLocalViewerUrl && isActive && mode === 'agentcore' && !error;

  return (
    <div
      id="embedded-browser-container"
      className="embedded-browser-window"
      style={{
        border: '1px solid #e5e7eb',
        borderRadius: '0.5rem',
        overflow: 'hidden',
        backgroundColor: 'white',
        marginBottom: '1rem',
      }}
    >
      {/* Subtask 5.1: Header with title, status, and controls */}
      <div
        className="browser-header"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '1rem',
          borderBottom: '1px solid #e5e7eb',
          backgroundColor: '#f9fafb',
        }}
      >
        {/* Title and status */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <span style={{ fontSize: '1.25rem' }}>🌐</span>
          <span style={{ fontWeight: 600, fontSize: '1rem', color: '#111827' }}>
            Browser Session
          </span>
          {mode === 'fallback' && (
            <span
              style={{
                padding: '0.25rem 0.625rem',
                backgroundColor: '#f59e0b',
                color: 'white',
                borderRadius: '0.25rem',
                fontSize: '0.75rem',
                fontWeight: 600,
              }}
              title="Using HTTP-based fallback browser (no live view)"
            >
              FALLBACK MODE
            </span>
          )}
          {isConnected && mode === 'agentcore' && (
            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.375rem',
                padding: '0.25rem 0.625rem',
                backgroundColor: '#dc2626',
                color: 'white',
                borderRadius: '0.25rem',
                fontSize: '0.75rem',
                fontWeight: 600,
              }}
            >
              <span
                style={{
                  width: '0.375rem',
                  height: '0.375rem',
                  backgroundColor: 'white',
                  borderRadius: '50%',
                  animation: 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
                }}
              />
              LIVE
            </span>
          )}
          {iframeLoaded && mode === 'agentcore' && !isConnected && (
            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.375rem',
                padding: '0.25rem 0.625rem',
                backgroundColor: '#10b981',
                color: 'white',
                borderRadius: '0.25rem',
                fontSize: '0.75rem',
                fontWeight: 600,
              }}
            >
              <span
                style={{
                  width: '0.375rem',
                  height: '0.375rem',
                  backgroundColor: 'white',
                  borderRadius: '50%',
                  animation: 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
                }}
              />
              STREAMING
            </span>
          )}
          {!isActive && (
            <span
              style={{
                padding: '0.25rem 0.625rem',
                backgroundColor: '#6b7280',
                color: 'white',
                borderRadius: '0.25rem',
                fontSize: '0.75rem',
                fontWeight: 600,
              }}
            >
              ENDED
            </span>
          )}
          {error && (
            <span
              style={{
                padding: '0.25rem 0.625rem',
                backgroundColor: '#dc2626',
                color: 'white',
                borderRadius: '0.25rem',
                fontSize: '0.75rem',
                fontWeight: 600,
              }}
              title={error.message}
            >
              ERROR
            </span>
          )}
        </div>

        {/* Subtask 5.2: Control buttons */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          {/* Open in New Tab button */}
          <button
            onClick={handleOpenInNewTab}
            disabled={!presignedUrl}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.375rem',
              padding: '0.5rem 0.875rem',
              backgroundColor: presignedUrl ? '#f3f4f6' : '#e5e7eb',
              color: presignedUrl ? '#374151' : '#9ca3af',
              border: 'none',
              borderRadius: '0.375rem',
              fontSize: '0.875rem',
              fontWeight: 500,
              cursor: presignedUrl ? 'pointer' : 'not-allowed',
              transition: 'background-color 0.2s',
            }}
            onMouseEnter={(e) => {
              if (presignedUrl) {
                e.currentTarget.style.backgroundColor = '#e5e7eb';
              }
            }}
            onMouseLeave={(e) => {
              if (presignedUrl) {
                e.currentTarget.style.backgroundColor = '#f3f4f6';
              }
            }}
            title="Open stream in new tab"
          >
            <span>↗️</span>
            <span>Open in New Tab</span>
          </button>

          {/* Fullscreen button */}
          <button
            onClick={handleFullscreen}
            disabled={!presignedUrl || mode === 'fallback'}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.375rem',
              padding: '0.5rem 0.875rem',
              backgroundColor: presignedUrl && mode === 'agentcore' ? '#f3f4f6' : '#e5e7eb',
              color: presignedUrl && mode === 'agentcore' ? '#374151' : '#9ca3af',
              border: 'none',
              borderRadius: '0.375rem',
              fontSize: '0.875rem',
              fontWeight: 500,
              cursor: presignedUrl && mode === 'agentcore' ? 'pointer' : 'not-allowed',
              transition: 'background-color 0.2s',
            }}
            onMouseEnter={(e) => {
              if (presignedUrl && mode === 'agentcore') {
                e.currentTarget.style.backgroundColor = '#e5e7eb';
              }
            }}
            onMouseLeave={(e) => {
              if (presignedUrl && mode === 'agentcore') {
                e.currentTarget.style.backgroundColor = '#f3f4f6';
              }
            }}
            title="Toggle fullscreen"
          >
            <span>{isFullscreen ? '⤓' : '⤢'}</span>
            <span>Fullscreen</span>
          </button>

          {/* Stop Session button */}
          {isActive && (
            <button
              onClick={onStopSession}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.375rem',
                padding: '0.5rem 0.875rem',
                backgroundColor: '#dc2626',
                color: 'white',
                border: 'none',
                borderRadius: '0.375rem',
                fontSize: '0.875rem',
                fontWeight: 600,
                cursor: 'pointer',
                transition: 'background-color 0.2s',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.backgroundColor = '#b91c1c';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.backgroundColor = '#dc2626';
              }}
              title="Stop browser session"
            >
              <span>⏹</span>
              <span>Stop Session</span>
            </button>
          )}
        </div>
      </div>

      {/* Subtask 5.1: Viewer area - iframe viewer or status display */}
      <div style={{ position: 'relative' }}>
        {useIframeViewer && viewerUrl ? (
          /* Iframe viewer - best experience with DCV SDK */
          <div style={{ position: 'relative', minHeight: '600px', backgroundColor: '#1a1a2e' }}>
            <iframe
              src={viewerUrl}
              style={{
                width: '100%',
                height: '600px',
                border: 'none',
                backgroundColor: '#1a1a2e',
              }}
              title="Browser Live View"
              allow="fullscreen"
              onLoad={() => {
                setIframeLoaded(true);
                setIsConnected(true);
              }}
              onError={() => {
                setIframeLoaded(false);
                setIsConnected(false);
              }}
            />
            {!iframeLoaded && (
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
                  backgroundColor: 'rgba(26, 26, 46, 0.9)',
                }}
              >
                <div style={{ textAlign: 'center', color: 'white' }}>
                  <div style={{ fontSize: '2rem', marginBottom: '1rem' }}>⏳</div>
                  <div>Loading browser viewer...</div>
                </div>
              </div>
            )}
          </div>
        ) : error ? (
          /* Error display */
          <BrowserErrorDisplay error={error} />
        ) : mode === 'fallback' ? (
          /* Fallback mode display */
          <FallbackModeDisplay />
        ) : isActive && !viewerUrl ? (
          /* Browser active but no viewer URL - show status */
          <div
            style={{
              minHeight: '500px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: '#f0f9ff',
              padding: '2rem',
            }}
          >
            <div style={{ textAlign: 'center', maxWidth: '500px' }}>
              <div style={{ fontSize: '4rem', marginBottom: '1rem' }}>🌐</div>
              <div style={{ fontSize: '1.25rem', fontWeight: 600, color: '#0369a1', marginBottom: '0.75rem' }}>
                Browser Session Active
              </div>
              <div style={{ fontSize: '1rem', color: '#6b7280', marginBottom: '1rem', lineHeight: '1.5' }}>
                The browser is running in the background. Live view is initializing...
              </div>
              <div style={{ fontSize: '2rem' }}>⏳</div>
            </div>
          </div>
        ) : (
          /* Subtask 5.3: Session ended or waiting display */
          <div
            style={{
              minHeight: '500px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: '#f9fafb',
            }}
          >
            <div style={{ textAlign: 'center', color: '#6b7280' }}>
              <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>
                {!presignedUrl ? '⏳' : '✓'}
              </div>
              <div style={{ fontSize: '1.125rem', fontWeight: 500 }}>
                {!presignedUrl ? 'Waiting for browser session...' : 'Session Ended'}
              </div>
              {!isActive && presignedUrl && (
                <div style={{ marginTop: '0.5rem', fontSize: '0.875rem' }}>
                  The browser session has been terminated
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Subtask 5.1: ActionTimeline area */}
      {actions.length > 0 && (
        <ActionTimeline actions={actions} />
      )}
    </div>
  );
}

/**
 * Browser Error Display Component
 * 
 * Shows detailed error information for browser initialization failures
 */
function BrowserErrorDisplay({ error }: { error: { type: string; message: string; fallback?: string } }) {
  const getErrorIcon = (type: string): string => {
    switch (type) {
      case 'iam_permission':
        return '🔒';
      case 'timeout':
        return '⏱️';
      case 'region_error':
        return '🌍';
      case 'import_error':
        return '📦';
      default:
        return '❌';
    }
  };

  const getErrorTitle = (type: string): string => {
    switch (type) {
      case 'iam_permission':
        return 'Permission Error';
      case 'timeout':
        return 'Connection Timeout';
      case 'region_error':
        return 'Region Error';
      case 'import_error':
        return 'SDK Not Installed';
      default:
        return 'Initialization Error';
    }
  };

  return (
    <div
      style={{
        minHeight: '500px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: '#fef2f2',
        padding: '2rem',
      }}
    >
      <div style={{ textAlign: 'center', maxWidth: '600px' }}>
        <div style={{ fontSize: '4rem', marginBottom: '1rem' }}>
          {getErrorIcon(error.type)}
        </div>
        <div style={{ fontSize: '1.5rem', fontWeight: 600, color: '#dc2626', marginBottom: '0.75rem' }}>
          {getErrorTitle(error.type)}
        </div>
        <div style={{ fontSize: '1rem', color: '#6b7280', marginBottom: '1rem', lineHeight: '1.5' }}>
          {error.message}
        </div>
        {error.fallback && (
          <div
            style={{
              padding: '1rem',
              backgroundColor: '#fef3c7',
              borderRadius: '0.5rem',
              fontSize: '0.875rem',
              color: '#92400e',
              marginTop: '1rem',
            }}
          >
            <strong>Fallback:</strong> {error.fallback}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Fallback Mode Display Component
 * 
 * Shows information about fallback browser mode
 */
function FallbackModeDisplay() {
  return (
    <div
      style={{
        minHeight: '500px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: '#fffbeb',
        padding: '2rem',
      }}
    >
      <div style={{ textAlign: 'center', maxWidth: '600px' }}>
        <div style={{ fontSize: '4rem', marginBottom: '1rem' }}>
          📄
        </div>
        <div style={{ fontSize: '1.5rem', fontWeight: 600, color: '#f59e0b', marginBottom: '0.75rem' }}>
          Fallback Browser Mode
        </div>
        <div style={{ fontSize: '1rem', color: '#6b7280', marginBottom: '1rem', lineHeight: '1.5' }}>
          Using HTTP-based browser. Live view is not available in this mode.
        </div>
        <div
          style={{
            padding: '1rem',
            backgroundColor: '#fef3c7',
            borderRadius: '0.5rem',
            fontSize: '0.875rem',
            color: '#92400e',
            textAlign: 'left',
          }}
        >
          <strong>Available features:</strong>
          <ul style={{ marginTop: '0.5rem', marginLeft: '1.5rem' }}>
            <li>Navigate to URLs</li>
            <li>Extract page content</li>
            <li>Basic text-based interaction</li>
          </ul>
          <strong style={{ marginTop: '0.5rem', display: 'block' }}>Unavailable features:</strong>
          <ul style={{ marginTop: '0.5rem', marginLeft: '1.5rem' }}>
            <li>Live browser visualization</li>
            <li>Screenshots</li>
            <li>Interactive elements (click, fill)</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
