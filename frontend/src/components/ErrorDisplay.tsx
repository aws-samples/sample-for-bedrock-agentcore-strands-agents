import type { ErrorInfo } from '../types';

interface ErrorDisplayProps {
  error: ErrorInfo;
  onRetry?: () => void;
  onDismiss?: () => void;
}

const errorMessages: Record<string, { title: string; guidance: string; icon: string }> = {
  TIMEOUT: {
    title: 'Task timed out',
    guidance: 'The task took longer than expected. Try breaking it into smaller steps.',
    icon: '⏱️',
  },
  CODE_EXECUTION_ERROR: {
    title: 'Code execution failed',
    guidance: 'There was an error running the code. The agent will try to fix it.',
    icon: '💻',
  },
  BROWSER_ERROR: {
    title: 'Browser operation failed',
    guidance: 'The browser encountered an issue. This might be due to website restrictions.',
    icon: '🌐',
  },
  FILE_TOO_LARGE: {
    title: 'File too large',
    guidance: 'The file exceeds the 200MB limit. Try compressing or splitting it.',
    icon: '📁',
  },
  UNSUPPORTED_FILE_TYPE: {
    title: 'Unsupported file type',
    guidance: 'Supported: PDF, Word, Excel, PPT, CSV, JSON, Markdown, images, videos.',
    icon: '📄',
  },
  NETWORK_ERROR: {
    title: 'Network error',
    guidance: 'Unable to connect. Please check your internet connection.',
    icon: '📡',
  },
  AUTH_ERROR: {
    title: 'Authentication required',
    guidance: 'Your session has expired. Please sign in again.',
    icon: '🔐',
  },
  RATE_LIMIT: {
    title: 'Too many requests',
    guidance: 'Please wait a moment before trying again.',
    icon: '⚡',
  },
  MODEL_ERROR: {
    title: 'AI model error',
    guidance: 'The AI model encountered an issue. Please try again.',
    icon: '🤖',
  },
  UNKNOWN: {
    title: 'Something went wrong',
    guidance: 'An unexpected error occurred. Please try again.',
    icon: '❌',
  },
};

function getErrorDetails(error: ErrorInfo) {
  const code = error.code?.toUpperCase() || error.type?.toUpperCase() || 'UNKNOWN';
  return errorMessages[code] || errorMessages.UNKNOWN;
}

const RefreshIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
  </svg>
);

const CloseIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
  </svg>
);

export function ErrorDisplay({ error, onRetry, onDismiss }: ErrorDisplayProps) {
  const { title, guidance, icon } = getErrorDetails(error);

  return (
    <div className="bg-red-50 border border-red-200 rounded-2xl p-5 animate-fade-in">
      <div className="flex items-start gap-4">
        <div className="w-12 h-12 rounded-xl bg-red-100 flex items-center justify-center text-2xl flex-shrink-0">
          {icon}
        </div>
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold text-red-800 text-lg">{title}</h3>
          <p className="mt-1 text-red-700">{error.message}</p>
          <p className="mt-2 text-sm text-red-600">{guidance}</p>
          
          {error.details && (
            <details className="mt-4">
              <summary className="text-sm text-red-600 cursor-pointer hover:text-red-700 font-medium">
                Show technical details
              </summary>
              <pre className="mt-2 p-3 bg-red-100 rounded-xl text-xs text-red-800 overflow-x-auto font-mono">
                {error.details}
              </pre>
            </details>
          )}

          <div className="mt-5 flex gap-3">
            {onRetry && (
              <button
                onClick={onRetry}
                className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white font-medium rounded-xl hover:bg-red-700 transition-colors shadow-sm"
              >
                <RefreshIcon />
                Try again
              </button>
            )}
            {onDismiss && (
              <button
                onClick={onDismiss}
                className="px-4 py-2 text-red-700 font-medium hover:bg-red-100 rounded-xl transition-colors"
              >
                Dismiss
              </button>
            )}
          </div>
        </div>
        {onDismiss && (
          <button
            onClick={onDismiss}
            className="flex-shrink-0 p-2 text-red-400 hover:text-red-600 hover:bg-red-100 rounded-lg transition-colors"
          >
            <CloseIcon />
          </button>
        )}
      </div>
    </div>
  );
}

// Inline error
interface InlineErrorProps {
  message: string;
  onDismiss?: () => void;
}

export function InlineError({ message, onDismiss }: InlineErrorProps) {
  return (
    <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-xl text-sm animate-fade-in">
      <svg className="w-4 h-4 text-red-500 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
      </svg>
      <span className="text-red-700 flex-1">{message}</span>
      {onDismiss && (
        <button onClick={onDismiss} className="text-red-400 hover:text-red-600 p-1 rounded transition-colors">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      )}
    </div>
  );
}

// Connection error banner
interface ConnectionErrorProps {
  isVisible: boolean;
  onReconnect?: () => void;
}

export function ConnectionError({ isVisible, onReconnect }: ConnectionErrorProps) {
  if (!isVisible) return null;

  return (
    <div className="flex items-center justify-between p-4 bg-amber-50 border border-amber-200 rounded-xl animate-fade-in">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-amber-100 flex items-center justify-center">
          <svg className="w-5 h-5 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M18.364 5.636a9 9 0 010 12.728m0 0l-2.829-2.829m2.829 2.829L21 21M15.536 8.464a5 5 0 010 7.072m0 0l-2.829-2.829m-4.243 2.829a4.978 4.978 0 01-1.414-2.83m-1.414 5.658a9 9 0 01-2.167-9.238m7.824 2.167a1 1 0 111.414 1.414m-1.414-1.414L3 3m8.293 8.293l1.414 1.414" />
          </svg>
        </div>
        <div>
          <p className="font-semibold text-amber-800">Connection lost</p>
          <p className="text-sm text-amber-700">Trying to reconnect...</p>
        </div>
      </div>
      {onReconnect && (
        <button
          onClick={onReconnect}
          className="flex items-center gap-2 px-4 py-2 bg-amber-600 text-white font-medium rounded-xl hover:bg-amber-700 transition-colors shadow-sm"
        >
          <RefreshIcon />
          Reconnect
        </button>
      )}
    </div>
  );
}
