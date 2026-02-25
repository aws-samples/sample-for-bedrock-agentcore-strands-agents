import { useEffect, useRef } from 'react';
import type { BrowserAction } from '../types';

interface ActionTimelineProps {
  actions: BrowserAction[];
}

// Action icon component
function ActionIcon({ type }: { type: BrowserAction['action'] }) {
  const iconMap = {
    navigate: (
      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
      </svg>
    ),
    click: (
      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122" />
      </svg>
    ),
    fill: (
      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
      </svg>
    ),
    screenshot: (
      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 9a2 2 0 012-2h.93a2 2 0 001.664-.89l.812-1.22A2 2 0 0110.07 4h3.86a2 2 0 011.664.89l.812 1.22A2 2 0 0018.07 7H19a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V9z" />
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 13a3 3 0 11-6 0 3 3 0 016 0z" />
      </svg>
    ),
  };

  return (
    <div className="flex-shrink-0 text-gray-400">
      {iconMap[type]}
    </div>
  );
}

// Status indicator component
function StatusIcon({ status }: { status: BrowserAction['status'] }) {
  if (status === 'started') {
    return (
      <div className="flex-shrink-0">
        <div className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (status === 'completed') {
    return (
      <div className="flex-shrink-0 text-green-500">
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
        </svg>
      </div>
    );
  }

  if (status === 'error') {
    return (
      <div className="flex-shrink-0 text-red-500">
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
        </svg>
      </div>
    );
  }

  return null;
}

export function ActionTimeline({ actions }: ActionTimelineProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to latest action when actions change
  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [actions]);

  if (actions.length === 0) {
    return (
      <div className="border-t border-gray-200 bg-gray-50 p-4">
        <p className="text-sm text-gray-500 text-center">No actions yet</p>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="border-t border-gray-200 bg-gray-50 p-4 max-h-48 overflow-y-auto"
    >
      <div className="space-y-2">
        {actions.map((action, index) => {
          // Determine target display text
          let targetText = '';
          if (action.action === 'navigate' && action.url) {
            targetText = action.url;
          } else if (action.action === 'click' && action.selector) {
            targetText = action.selector;
          } else if (action.action === 'fill' && action.selector) {
            targetText = `${action.selector} = "${action.value || ''}"`;
          } else if (action.action === 'screenshot') {
            targetText = action.title || 'Page screenshot';
          }

          return (
            <div
              key={index}
              className={`flex items-center gap-3 p-2 rounded-lg transition-colors ${
                action.status === 'started'
                  ? 'bg-blue-50 border border-blue-200'
                  : action.status === 'completed'
                  ? 'bg-white border border-gray-200'
                  : 'bg-red-50 border border-red-200'
              }`}
            >
              <ActionIcon type={action.action} />
              
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-gray-900 capitalize">
                    {action.action}
                  </span>
                  {action.status === 'started' && (
                    <span className="text-xs text-blue-600">In progress...</span>
                  )}
                </div>
                
                {targetText && (
                  <p className="text-xs text-gray-600 truncate mt-0.5" title={targetText}>
                    {targetText}
                  </p>
                )}
                
                {action.error && (
                  <p className="text-xs text-red-600 mt-1">
                    Error: {action.error}
                  </p>
                )}
              </div>

              <StatusIcon status={action.status} />
            </div>
          );
        })}
      </div>
    </div>
  );
}
