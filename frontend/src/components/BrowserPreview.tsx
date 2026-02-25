import React, { useState } from 'react';
import type { BrowserAction } from '../types';
import { DCVStreamViewer } from './DCVStreamViewer';

interface BrowserPreviewProps {
  sessionId: string | null;
  liveViewUrl: string | null;
  dcvStreamUrl?: string | null;  // DCV presigned URL for embedded streaming
  currentUrl: string | null;
  currentTitle: string | null;
  actions: BrowserAction[];
  screenshot: string | null;
  mode: 'agentcore' | 'fallback';
  isActive: boolean;
  statusMessage?: string;
}

// Icons
const GlobeIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
  </svg>
);

const ExternalLinkIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
  </svg>
);

const LockIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
  </svg>
);

const ChevronDownIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
  </svg>
);

const ChevronUpIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 15l7-7 7 7" />
  </svg>
);

const CheckIcon = () => (
  <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
  </svg>
);

const SpinnerIcon = () => (
  <svg className="w-3 h-3 animate-spin" viewBox="0 0 24 24">
    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
  </svg>
);

const ErrorIcon = () => (
  <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
  </svg>
);

function getActionIcon(action: string) {
  switch (action) {
    case 'navigate':
      return <GlobeIcon />;
    case 'click':
      return (
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122" />
        </svg>
      );
    case 'fill':
      return (
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
        </svg>
      );
    case 'screenshot':
      return (
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 9a2 2 0 012-2h.93a2 2 0 001.664-.89l.812-1.22A2 2 0 0110.07 4h3.86a2 2 0 011.664.89l.812 1.22A2 2 0 0018.07 7H19a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V9z" />
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 13a3 3 0 11-6 0 3 3 0 016 0z" />
        </svg>
      );
    default:
      return <GlobeIcon />;
  }
}

function formatActionDescription(action: BrowserAction): string {
  switch (action.action) {
    case 'navigate':
      return `Navigating to ${action.url || 'page'}`;
    case 'click':
      return `Clicking "${action.selector}"`;
    case 'fill':
      return `Filling "${action.selector}"`;
    case 'screenshot':
      return 'Taking screenshot';
    default:
      return action.action;
  }
}

function BrowserActionItem({ action }: { action: BrowserAction }) {
  const statusColors: Record<string, string> = {
    started: 'text-blue-500',
    running: 'text-blue-500',
    completed: 'text-green-500',
    error: 'text-red-500',
  };

  const statusIcons: Record<string, React.ReactNode> = {
    started: <SpinnerIcon />,
    running: <SpinnerIcon />,
    completed: <CheckIcon />,
    error: <ErrorIcon />,
  };

  return (
    <div className="flex items-center gap-2 py-1.5 text-sm">
      <span className="text-gray-400">{getActionIcon(action.action)}</span>
      <span className="flex-1 text-gray-700">{formatActionDescription(action)}</span>
      <span className={statusColors[action.status]}>{statusIcons[action.status]}</span>
    </div>
  );
}

export function BrowserPreview({
  sessionId,
  liveViewUrl,
  dcvStreamUrl,
  currentUrl,
  currentTitle,
  actions,
  screenshot,
  mode,
  isActive,
  statusMessage,
}: BrowserPreviewProps) {
  const [isExpanded, setIsExpanded] = useState(true);
  const [_isScreenshotLoading, setIsScreenshotLoading] = useState(false);
  const [streamConnected, setStreamConnected] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);

  // Don't render if no session and no screenshot and no actions
  if (!sessionId && !screenshot && actions.length === 0 && !statusMessage && !dcvStreamUrl) {
    return null;
  }

  // Update loading state when new screenshot arrives
  React.useEffect(() => {
    if (screenshot) {
      setIsScreenshotLoading(false);
    }
  }, [screenshot]);

  // Determine if we should show DCV stream
  const showDCVStream = mode === 'agentcore' && dcvStreamUrl && isActive;

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden my-3">
      {/* Header */}
      <div className="flex items-center justify-between p-3 bg-gray-50 border-b">
        <div className="flex items-center gap-2">
          <span className="text-blue-500">
            <GlobeIcon />
          </span>
          <span className="font-medium text-gray-900">Browser Session</span>
          {isActive ? (
            <span className="px-2 py-0.5 text-xs bg-green-100 text-green-700 rounded-full flex items-center gap-1">
              <span className="w-1.5 h-1.5 bg-green-500 rounded-full animate-pulse" />
              Active
            </span>
          ) : (
            <span className="px-2 py-0.5 text-xs bg-gray-100 text-gray-600 rounded-full">
              Ended
            </span>
          )}
          {mode === 'fallback' && (
            <span className="px-2 py-0.5 text-xs bg-yellow-100 text-yellow-700 rounded-full">
              Fallback Mode
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {liveViewUrl && mode === 'agentcore' && (
            <a
              href={liveViewUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="px-3 py-1.5 text-sm bg-blue-500 text-white rounded-lg hover:bg-blue-600 flex items-center gap-1 transition-colors"
            >
              <ExternalLinkIcon />
              Open Live View
            </a>
          )}
          <button
            onClick={() => setIsExpanded(!isExpanded)}
            className="p-1.5 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors"
          >
            {isExpanded ? <ChevronUpIcon /> : <ChevronDownIcon />}
          </button>
        </div>
      </div>

      {/* URL Bar */}
      {currentUrl && (
        <div className="px-3 py-2 bg-gray-100 border-b flex items-center gap-2">
          <span className="text-green-600">
            <LockIcon />
          </span>
          <span className="text-sm text-gray-600 truncate flex-1">{currentUrl}</span>
          {currentTitle && (
            <span className="text-xs text-gray-400 truncate max-w-[200px]">
              {currentTitle}
            </span>
          )}
        </div>
      )}

      {/* Expanded Content */}
      {isExpanded && (
        <div className="p-3">
          {/* DCV Live Stream (AgentCore mode with DCV URL) */}
          {showDCVStream && (
            <div className="mb-3">
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                  Live Browser Stream
                </h4>
                {streamConnected && (
                  <span className="text-xs text-green-600 flex items-center gap-1">
                    <span className="w-1.5 h-1.5 bg-green-500 rounded-full animate-pulse" />
                    Connected
                  </span>
                )}
                {streamError && (
                  <span className="text-xs text-red-600">
                    {streamError}
                  </span>
                )}
              </div>
              <DCVStreamViewer
                presignedUrl={dcvStreamUrl}
                onConnected={() => setStreamConnected(true)}
                onError={(error) => setStreamError(error)}
              />
            </div>
          )}

          {/* Screenshot (fallback mode or when available) */}
          {screenshot && !showDCVStream && (
            <div className="mb-3">
              <div className="mb-2">
                <h4 className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                  Browser Screenshot
                </h4>
              </div>
              <img
                src={`data:image/png;base64,${screenshot}`}
                alt="Browser screenshot"
                className="w-full rounded-lg border border-gray-200"
              />
            </div>
          )}

          {/* Action Timeline */}
          {actions.length > 0 && (
            <div>
              <h4 className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
                Actions ({actions.length})
              </h4>
              <div className="divide-y divide-gray-100">
                {actions.map((action, index) => (
                  <BrowserActionItem key={index} action={action} />
                ))}
              </div>
            </div>
          )}

          {/* Empty state or status message */}
          {actions.length === 0 && !screenshot && (
            <div className="text-center py-4 text-gray-500 text-sm">
              {statusMessage || 'Waiting for browser actions...'}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
