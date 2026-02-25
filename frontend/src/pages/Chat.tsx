import { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useWebSocket } from '../hooks/useWebSocket';
import { ChatInput } from '../components/ChatInput';
import { ChatMessage } from '../components/ChatMessage';
import { TaskInterruptedBanner } from '../components/StopButton';
import { ErrorDisplay, ConnectionError } from '../components/ErrorDisplay';
import { CredentialModal } from '../components/CredentialModal';
import api from '../services/api';
import type { Message, StreamEvent, DeliverableFile, ErrorInfo, Conversation, BrowserAction } from '../types';

// Icons
const BackIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
  </svg>
);

const SparkleIcon = () => (
  <svg className="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
    <path d="M12 2L9.19 8.63L2 9.24L7.46 13.97L5.82 21L12 17.27L18.18 21L16.54 13.97L22 9.24L14.81 8.63L12 2Z" />
  </svg>
);

const LoadingSpinner = () => (
  <div className="flex items-center justify-center">
    <div className="relative">
      <div className="w-12 h-12 rounded-full border-4 border-slate-200"></div>
      <div className="absolute top-0 left-0 w-12 h-12 rounded-full border-4 border-indigo-500 border-t-transparent animate-spin"></div>
    </div>
  </div>
);

interface ChatState {
  messages: Message[];
  streamingContent: string;
  streamingFiles: DeliverableFile[];
  events: StreamEvent[];
  isTaskRunning: boolean;
  wasInterrupted: boolean;
  error: ErrorInfo | null;
  credentialRequest: { type: 'password' | 'verification_code'; prompt?: string } | null;
  streamingDurationMs?: number; // Duration from complete event for real-time display
  browserSession: {
    sessionId: string | null;
    liveViewUrl: string | null;
    viewerUrl: string | null;
    dcvStreamUrl: string | null;
    mode: 'agentcore' | 'fallback';
    currentUrl: string | null;
    currentTitle: string | null;
    isActive: boolean;
    actions: BrowserAction[];
    screenshot: string | null;
    statusMessage: string | null;
  };
  reasoning: string[];
}

export function Chat() {
  const { conversationId } = useParams<{ conversationId: string }>();
  const navigate = useNavigate();
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const loadedConversationIdRef = useRef<string | null>(null);
  const isLoadingRef = useRef(false);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [chatState, setChatState] = useState<ChatState>({
    messages: [],
    streamingContent: '',
    streamingFiles: [],
    events: [],
    isTaskRunning: false,
    wasInterrupted: false,
    error: null,
    credentialRequest: null,
    streamingDurationMs: undefined,
    browserSession: {
      sessionId: null,
      liveViewUrl: null,
      viewerUrl: null,
      dcvStreamUrl: null,
      mode: 'agentcore',
      currentUrl: null,
      currentTitle: null,
      isActive: false,
      actions: [],
      screenshot: null,
      statusMessage: null,
    },
    reasoning: [],
  });

  const handleEvent = useCallback((event: StreamEvent) => {
    // Debug: log all incoming events
    console.log('[WS Event] Raw:', event.type, event.data);

    // Unwrap browser_event from AgentCore Runtime mode
    let actualEvent: StreamEvent = event;
    if (event.type === 'browser_event' && event.data?.type) {
      actualEvent = { type: event.data.type as StreamEvent['type'], data: event.data.data || {} };
      console.log('[WS Event] Unwrapped browser_event:', actualEvent.type, actualEvent.data);
    }

    // Debug: log browser-related events
    if (actualEvent.type.startsWith('browser_')) {
      console.log('[Browser Event]', actualEvent.type, JSON.stringify(actualEvent.data).slice(0, 200));
    }

    setChatState((prev) => {
      const newState = { ...prev };
      newState.events = [...prev.events, actualEvent];

      switch (actualEvent.type) {
        case 'thinking':
        case 'step':
          break;
        case 'text':
          newState.streamingContent = prev.streamingContent + (actualEvent.data.content || '');
          break;
        case 'tool_use':
        case 'tool_result':
          break;
        case 'file':
          if (actualEvent.data.file) newState.streamingFiles = [...prev.streamingFiles, actualEvent.data.file];
          break;
        case 'error':
          newState.error = typeof actualEvent.data.error === 'string'
            ? { code: 'UNKNOWN', message: actualEvent.data.error }
            : actualEvent.data.error || { code: 'UNKNOWN', message: 'An error occurred' };
          newState.isTaskRunning = false;
          break;
        case 'complete':
          // Save duration for real-time streaming display
          console.log('[DEBUG] Complete event received, duration_ms:', actualEvent.data.duration_ms, 'full data:', actualEvent.data);
          newState.streamingDurationMs = actualEvent.data.duration_ms;

          if (prev.streamingContent || prev.streamingFiles.length > 0) {
            const assistantMessage: Message = {
              id: `msg-${Date.now()}`,
              conversation_id: conversationId || '',
              role: 'assistant',
              content: prev.streamingContent,
              created_at: new Date().toISOString(),
              // Store execution data with the message for history display
              execution_data: {
                events: prev.events,
                files: prev.streamingFiles,
                duration_ms: actualEvent.data.duration_ms,
                // Preserve browser session for continued viewing
                browserSession: prev.browserSession.isActive ? prev.browserSession : undefined,
              },
            };
            console.log('[DEBUG] Creating assistant message with execution_data:', assistantMessage.execution_data);
            newState.messages = [...prev.messages, assistantMessage];
          }
          newState.streamingContent = '';
          newState.streamingFiles = [];
          newState.events = [];
          newState.isTaskRunning = false;
          newState.reasoning = [];
          // Keep browserSession active - don't reset it
          // User can continue viewing until URL expires or page refresh
          break;
        case 'credential_request':
          newState.credentialRequest = { type: actualEvent.data.credential_type || 'password', prompt: actualEvent.data.credential_prompt };
          break;
        case 'browser_session_started':
          console.log('[Browser] Session started - dcv_stream_url:', actualEvent.data.dcv_stream_url?.slice(0, 80));
          console.log('[Browser] Session started - live_view_url:', actualEvent.data.live_view_url?.slice(0, 80));
          console.log('[Browser] Session started - viewer_url:', actualEvent.data.viewer_url);
          newState.browserSession = {
            ...prev.browserSession,
            sessionId: actualEvent.data.session_id || null,
            liveViewUrl: actualEvent.data.live_view_url || null,
            viewerUrl: actualEvent.data.viewer_url || null,
            dcvStreamUrl: actualEvent.data.dcv_stream_url || null,
            mode: actualEvent.data.mode || 'agentcore',
            isActive: true,
            actions: [],
            screenshot: null,
            statusMessage: actualEvent.data.message || null,
          };
          console.log('[Browser] Updated browserSession:', newState.browserSession);
          break;
        case 'browser_action':
          if (actualEvent.data.action) {
            const action: BrowserAction = {
              action: actualEvent.data.action,
              url: actualEvent.data.url,
              selector: actualEvent.data.selector,
              value: actualEvent.data.value,
              status: actualEvent.data.status || 'started',
              error: actualEvent.data.error as string | undefined,
              title: actualEvent.data.title,
              timestamp: new Date().toISOString(),
            };
            const existingIndex = prev.browserSession.actions.findIndex(
              (a) => a.action === action.action && a.url === action.url && a.selector === action.selector && a.status === 'started'
            );
            if (existingIndex >= 0 && action.status !== 'started') {
              const updatedActions = [...prev.browserSession.actions];
              updatedActions[existingIndex] = action;
              newState.browserSession = {
                ...prev.browserSession,
                actions: updatedActions,
                currentUrl: action.url || prev.browserSession.currentUrl,
                currentTitle: action.title || prev.browserSession.currentTitle,
              };
            } else if (action.status === 'started') {
              newState.browserSession = { ...prev.browserSession, actions: [...prev.browserSession.actions, action] };
            }
          }
          break;
        case 'browser_screenshot':
          newState.browserSession = {
            ...prev.browserSession,
            screenshot: actualEvent.data.screenshot || null,
            currentUrl: actualEvent.data.url || prev.browserSession.currentUrl,
            currentTitle: actualEvent.data.title || prev.browserSession.currentTitle,
          };
          break;
        case 'browser_session_ended':
          newState.browserSession = { ...prev.browserSession, isActive: false };
          break;
        case 'browser_fallback_mode':
          newState.browserSession = {
            ...prev.browserSession,
            mode: 'fallback',
            isActive: true,
            statusMessage: actualEvent.data.message || 'Using fallback browser mode',
          };
          break;
        case 'browser_permission_error':
        case 'browser_initialization_error': {
          const errorData = actualEvent.data.error;
          const errorDetails = typeof errorData === 'string' ? errorData : errorData?.details || errorData?.message;
          newState.browserSession = {
            ...prev.browserSession,
            mode: actualEvent.data.fallback === 'SimpleBrowser' ? 'fallback' : prev.browserSession.mode,
            isActive: actualEvent.data.fallback === 'SimpleBrowser',
            statusMessage: actualEvent.data.message || 'Browser initialization failed',
          };
          newState.error = {
            type: actualEvent.data.error_type || 'browser_error',
            message: actualEvent.data.message || 'Browser initialization failed',
            details: errorDetails,
            fallback: actualEvent.data.fallback,
            documentation: actualEvent.data.documentation,
          };
          break;
        }
        case 'agent_reasoning':
          if (actualEvent.data.content) newState.reasoning = [...prev.reasoning, actualEvent.data.content];
          break;
      }
      return newState;
    });
  }, [conversationId]);

  const handleClose = useCallback(() => {
    setChatState((prev) => ({ ...prev, isTaskRunning: false }));
  }, []);

  const handleReconnect = useCallback(() => {
    console.log('Reconnected to WebSocket');
  }, []);

  const { isConnected, isConnecting, isReconnecting, lastError, connect, reconnect, sendMessage, stopTask, sendCredentials } = useWebSocket({
    conversationId: conversationId || '',
    onEvent: handleEvent,
    onClose: handleClose,
    onReconnect: handleReconnect,
    autoConnect: true,
  });

  useEffect(() => {
    if (!conversationId) { navigate('/'); return; }
    if (loadedConversationIdRef.current === conversationId || isLoadingRef.current) return;

    const loadConversation = async () => {
      try {
        isLoadingRef.current = true;
        setIsLoading(true);
        setLoadError(null);
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const response = await api.get<{ conversation: Conversation; messages: any[] }>(`/conversations/${conversationId}`);
        setConversation(response.conversation);
        
        // Transform API response to frontend format (snake_case -> camelCase for uploaded_files)
        const transformedMessages: Message[] = (response.messages || []).map((msg) => ({
          ...msg,
          uploadedFiles: msg.uploaded_files?.map((f: { id: string; filename: string; content_type: string; size: number; url: string }) => ({
            id: f.id,
            filename: f.filename,
            content_type: f.content_type,
            size: f.size,
            url: f.url,
          })),
        }));
        
        // Check if we need to auto-trigger agent (template case: last message is user, no assistant reply)
        const needsAutoTrigger = transformedMessages.length > 0 && 
          transformedMessages[transformedMessages.length - 1].role === 'user' &&
          response.conversation.task_status !== 'running';
        
        setChatState((prev) => ({
          ...prev,
          messages: transformedMessages,
          isTaskRunning: response.conversation.task_status === 'running',
          // Reset browser session state when loading a new conversation
          browserSession: {
            sessionId: null,
            liveViewUrl: null,
            viewerUrl: null,
            dcvStreamUrl: null,
            mode: 'agentcore',
            currentUrl: null,
            currentTitle: null,
            isActive: false,
            actions: [],
            screenshot: null,
            statusMessage: null,
          },
          // Also clear other streaming state
          streamingContent: '',
          streamingFiles: [],
          events: [],
          wasInterrupted: false,
          error: null,
          credentialRequest: null,
          reasoning: [],
        }));
        loadedConversationIdRef.current = conversationId;
        
        // Auto-trigger agent for template messages (after state is set)
        if (needsAutoTrigger) {
          const lastUserMessage = transformedMessages[transformedMessages.length - 1];
          // Small delay to ensure WebSocket is connected
          setTimeout(() => {
            if (lastUserMessage.content) {
              sendMessage(lastUserMessage.content, []);
              setChatState((prev) => ({
                ...prev,
                isTaskRunning: true,
              }));
            }
          }, 500);
        }
      } catch (err) {
        console.error('Failed to load conversation:', err);
        setLoadError('Failed to load conversation. Please try again.');
      } finally {
        setIsLoading(false);
        isLoadingRef.current = false;
      }
    };
    loadConversation();
  }, [conversationId, navigate, sendMessage]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatState.messages, chatState.streamingContent]);

  const handleSend = useCallback(async (content: string, _files: File[], uploadedFiles: { id: string; filename: string; content_type: string; size: number; url: string }[]) => {
    if (!isConnected) { connect(); return; }
    const userMessage: Message = {
      id: `msg-${Date.now()}`,
      conversation_id: conversationId || '',
      role: 'user',
      content,
      files: uploadedFiles.map(f => f.id),
      uploadedFiles: uploadedFiles,
      created_at: new Date().toISOString(),
    };
    setChatState((prev) => ({
      ...prev,
      messages: [...prev.messages, userMessage],
      streamingContent: '',
      streamingFiles: [],
      events: [],
      isTaskRunning: true,
      wasInterrupted: false,
      error: null,
      streamingDurationMs: undefined, // Reset duration for new message
      reasoning: [], // Reset reasoning for new message
      // Reset browser session for new message
      browserSession: {
        sessionId: null,
        liveViewUrl: null,
        dcvStreamUrl: null,
        viewerUrl: null,
        screenshot: null,
        isActive: false,
        mode: 'agentcore',
        currentUrl: null,
        currentTitle: null,
        statusMessage: null,
        actions: [],
      },
    }));
    sendMessage(content, uploadedFiles);
  }, [isConnected, connect, sendMessage, conversationId]);

  const handleStop = useCallback(() => {
    stopTask();
    setChatState((prev) => ({ ...prev, isTaskRunning: false, wasInterrupted: true }));
  }, [stopTask]);

  const handleCredentialSubmit = useCallback((value: string) => {
    if (chatState.credentialRequest) {
      sendCredentials(chatState.credentialRequest.type, value);
      setChatState((prev) => ({ ...prev, credentialRequest: null }));
    }
  }, [chatState.credentialRequest, sendCredentials]);

  const handleCredentialCancel = useCallback(() => {
    setChatState((prev) => ({ ...prev, credentialRequest: null }));
    handleStop();
  }, [handleStop]);

  const dismissError = useCallback(() => {
    setChatState((prev) => ({ ...prev, error: null }));
  }, []);

  const handleRetry = useCallback(() => {
    // Find the last user message to resend
    const lastUserMessage = [...chatState.messages].reverse().find((m) => m.role === 'user');
    if (!lastUserMessage?.content) {
      // No user message to retry — just dismiss
      dismissError();
      return;
    }

    if (!isConnected) {
      connect();
      return;
    }

    // Clear error and reset streaming state, then resend
    setChatState((prev) => ({
      ...prev,
      streamingContent: '',
      streamingFiles: [],
      events: [],
      isTaskRunning: true,
      wasInterrupted: false,
      error: null,
      streamingDurationMs: undefined,
      reasoning: [],
      browserSession: {
        sessionId: null,
        liveViewUrl: null,
        dcvStreamUrl: null,
        viewerUrl: null,
        screenshot: null,
        isActive: false,
        mode: 'agentcore',
        currentUrl: null,
        currentTitle: null,
        statusMessage: null,
        actions: [],
      },
    }));

    // Resend the last user message (with uploaded files if any)
    const uploadedFiles = lastUserMessage.uploadedFiles || [];
    sendMessage(lastUserMessage.content, uploadedFiles);
  }, [chatState.messages, isConnected, connect, sendMessage, dismissError]);

  const dismissInterrupted = useCallback(() => {
    setChatState((prev) => ({ ...prev, wasInterrupted: false }));
  }, []);

  if (isLoading) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center bg-gradient-to-b from-slate-50 to-white">
        <LoadingSpinner />
        <p className="mt-4 text-slate-500 font-medium">Loading conversation...</p>
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="flex-1 flex items-center justify-center p-8 bg-gradient-to-b from-slate-50 to-white">
        <div className="text-center max-w-md">
          <div className="w-16 h-16 mx-auto mb-4 bg-red-100 rounded-2xl flex items-center justify-center">
            <svg className="w-8 h-8 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
            </svg>
          </div>
          <p className="text-red-600 mb-6 font-medium">{loadError}</p>
          <button
            onClick={() => navigate('/')}
            className="px-6 py-3 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 transition-colors font-medium shadow-lg shadow-indigo-500/25"
          >
            Go Home
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full bg-gradient-to-b from-slate-50 to-white">
      {/* Header */}
      <header className="flex items-center gap-4 px-4 py-3 bg-white/80 backdrop-blur-xl border-b border-slate-200/50 sticky top-0 z-10">
        <button
          onClick={() => navigate('/history')}
          className="p-2 text-slate-500 hover:text-slate-700 hover:bg-slate-100 rounded-xl transition-all"
        >
          <BackIcon />
        </button>
        <div className="flex-1 min-w-0">
          <h1 className="font-semibold text-slate-800 truncate">
            {conversation?.title || 'New Conversation'}
          </h1>
          <div className="flex items-center gap-2 text-sm">
            {isConnected ? (
              <span className="flex items-center gap-1.5 text-emerald-600">
                <span className="status-dot status-dot-online" />
                Connected
              </span>
            ) : isConnecting || isReconnecting ? (
              <span className="flex items-center gap-1.5 text-amber-600">
                <span className="status-dot status-dot-connecting" />
                {isReconnecting ? 'Reconnecting...' : 'Connecting...'}
              </span>
            ) : (
              <span className="flex items-center gap-1.5 text-red-500">
                <span className="status-dot status-dot-offline" />
                Disconnected
              </span>
            )}
          </div>
        {chatState.isTaskRunning && (
          <span className="flex items-center gap-1.5 text-indigo-600">
            <span className="status-dot status-dot-connecting" />
            Processing...
          </span>
        )}
        </div>
      </header>

      {/* Connection status banner */}
      {!isConnected && !isConnecting && !isReconnecting && lastError && (
        <div className="px-4 pt-2">
          <ConnectionError isVisible={true} onReconnect={reconnect} />
        </div>
      )}
      
      {/* Reconnecting banner */}
      {isReconnecting && (
        <div className="px-4 pt-2">
          <div className="max-w-3xl mx-auto">
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 flex items-center gap-3 animate-fade-in">
              <div className="w-5 h-5 border-2 border-amber-500 border-t-transparent rounded-full animate-spin flex-shrink-0" />
              <div className="flex-1">
                <p className="text-sm font-medium text-amber-800">
                  Reconnecting to server...
                </p>
                <p className="text-xs text-amber-600 mt-0.5">
                  This may take a few moments
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-6">
        <div className="max-w-3xl mx-auto space-y-6">
          {/* Welcome */}
          {chatState.messages.length === 0 && !chatState.isTaskRunning && (
            <div className="text-center py-16 animate-fade-in">
              <div className="w-20 h-20 mx-auto mb-6 bg-gradient-to-br from-indigo-500 via-purple-500 to-cyan-400 rounded-3xl flex items-center justify-center shadow-2xl shadow-indigo-500/30 animate-gradient">
                <SparkleIcon />
              </div>
              <h2 className="text-2xl font-bold text-slate-800 mb-3">
                How can I help you today?
              </h2>
              <p className="text-slate-500 max-w-md mx-auto leading-relaxed">
                I can create documents, analyze data, generate images and videos, browse the web, and deploy web pages for you.
              </p>
              <div className="mt-8 flex flex-wrap justify-center gap-2">
                {['Create a report', 'Analyze data', 'Generate an image', 'Build a webpage'].map((suggestion) => (
                  <button
                    key={suggestion}
                    onClick={() => {
                      if (isConnected) {
                        handleSend(suggestion, [], []);
                      }
                    }}
                    disabled={!isConnected || chatState.isTaskRunning}
                    className="px-4 py-2 bg-white border border-slate-200 rounded-full text-sm text-slate-600 hover:border-indigo-300 hover:text-indigo-600 hover:bg-indigo-50 transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Messages */}
          {chatState.messages.map((message) => {
            // For historical messages, use execution_data.files; for streaming, filter from streamingFiles
            const messageFiles = message.execution_data?.files?.length
              ? message.execution_data.files
              : chatState.streamingFiles.filter((f) => message.files?.includes(f.id));
            if (messageFiles.length > 0) {
              console.log('[Chat] Message files for', message.id, ':', messageFiles.map(f => ({ name: f.name, type: f.type, url: f.url?.slice(0, 80) })));
            }
            return (
              <ChatMessage
                key={message.id}
                message={message}
                files={messageFiles}
                showExecutionProgress={message.role === 'assistant'}
              />
            );
          })}

          {/* Streaming - execution progress is now inside ChatMessage */}
          {(chatState.streamingContent || chatState.isTaskRunning) && (
            <div className="space-y-4">
              {/* Streaming message with execution progress, browser session, and reasoning inside */}
              {(chatState.streamingContent || chatState.events.length > 0 || chatState.browserSession.isActive || chatState.reasoning.length > 0) && (
                <ChatMessage
                  message={{
                    id: 'streaming',
                    conversation_id: conversationId || '',
                    role: 'assistant',
                    content: chatState.streamingContent,
                    created_at: new Date().toISOString(),
                    // Include execution_data for streaming message when duration is available
                    execution_data: chatState.streamingDurationMs !== undefined ? {
                      events: chatState.events,
                      files: chatState.streamingFiles,
                      duration_ms: chatState.streamingDurationMs,
                    } : undefined,
                  }}
                  files={chatState.streamingFiles}
                  isStreaming={true}
                  streamingEvents={chatState.events}
                  isTaskRunning={chatState.isTaskRunning}
                  showExecutionProgress={true}
                  browserSession={(chatState.browserSession.isActive || chatState.browserSession.dcvStreamUrl || chatState.browserSession.screenshot) ? {
                    isActive: chatState.browserSession.isActive,
                    dcvStreamUrl: chatState.browserSession.dcvStreamUrl,
                    liveViewUrl: chatState.browserSession.liveViewUrl,
                    viewerUrl: chatState.browserSession.viewerUrl,
                    screenshot: chatState.browserSession.screenshot,
                    mode: chatState.browserSession.mode,
                    actions: chatState.browserSession.actions,
                    error: chatState.error && chatState.error.type?.includes('browser') ? {
                      type: chatState.error.type,
                      message: chatState.error.message,
                      fallback: chatState.error.fallback,
                    } : null,
                  } : undefined}
                  reasoning={chatState.reasoning}
                />
              )}

              {/* Show typing indicator only when no content and no events yet */}
              {chatState.isTaskRunning && !chatState.streamingContent && chatState.events.length === 0 && !chatState.browserSession.isActive && chatState.reasoning.length === 0 && (
                <ChatMessage
                  message={{
                    id: 'typing',
                    conversation_id: conversationId || '',
                    role: 'assistant',
                    content: '',
                    created_at: new Date().toISOString(),
                  }}
                  isStreaming={true}
                />
              )}
            </div>
          )}

          <TaskInterruptedBanner isVisible={chatState.wasInterrupted} onDismiss={dismissInterrupted} />

          {chatState.error && (
            <ErrorDisplay error={chatState.error} onRetry={handleRetry} onDismiss={dismissError} />
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input */}
      <ChatInput
        onSend={handleSend}
        onStop={handleStop}
        disabled={!isConnected || isConnecting || isReconnecting}
        isTaskRunning={chatState.isTaskRunning}
        conversationId={conversationId}
        placeholder={
          isConnecting || isReconnecting ? 'Connecting...' : !isConnected ? 'Disconnected' : chatState.isTaskRunning ? 'Waiting for response...' : 'Message Zmead...'
        }
      />

      <CredentialModal
        isOpen={!!chatState.credentialRequest}
        credentialType={chatState.credentialRequest?.type || 'password'}
        prompt={chatState.credentialRequest?.prompt}
        onSubmit={handleCredentialSubmit}
        onCancel={handleCredentialCancel}
      />
    </div>
  );
}
