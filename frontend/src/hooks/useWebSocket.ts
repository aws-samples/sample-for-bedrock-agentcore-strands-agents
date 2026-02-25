import { useEffect, useRef, useState, useCallback } from 'react';
import type { StreamEvent } from '../types';

const WS_BASE_URL = import.meta.env.VITE_WS_BASE_URL || 'ws://localhost:8000/api/ws';

// Reconnection configuration
const RECONNECT_INITIAL_DELAY = 1000; // 1 second
const RECONNECT_MAX_DELAY = 30000; // 30 seconds
const RECONNECT_MAX_ATTEMPTS = 10;

interface UseWebSocketOptions {
  conversationId: string;
  onEvent?: (event: StreamEvent) => void;
  onError?: (error: Event) => void;
  onClose?: () => void;
  onReconnect?: () => void;
  autoConnect?: boolean;
}

interface WebSocketState {
  isConnected: boolean;
  isConnecting: boolean;
  isReconnecting: boolean;
  reconnectAttempts: number;
  lastError: string | null;
}

export function useWebSocket({
  conversationId,
  onEvent,
  onError,
  onClose,
  onReconnect,
  autoConnect = false,
}: UseWebSocketOptions) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const shouldReconnectRef = useRef(true);
  const isConnectingRef = useRef(false);  // Track if connection is in progress
  const connectRef = useRef<(isReconnect?: boolean) => void>(() => {});
  
  const [state, setState] = useState<WebSocketState>({
    isConnected: false,
    isConnecting: false,
    isReconnecting: false,
    reconnectAttempts: 0,
    lastError: null,
  });

  // Calculate reconnect delay with exponential backoff
  const getReconnectDelay = useCallback((attempt: number) => {
    const delay = Math.min(
      RECONNECT_INITIAL_DELAY * Math.pow(2, attempt),
      RECONNECT_MAX_DELAY
    );
    // Add jitter to prevent thundering herd
    return delay + Math.random() * 1000;
  }, []);

  // Clear reconnect timeout
  const clearReconnectTimeout = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }
  }, []);

  // Schedule reconnection
  const scheduleReconnect = useCallback((attempt: number) => {
    if (!shouldReconnectRef.current || attempt >= RECONNECT_MAX_ATTEMPTS) {
      setState((prev) => ({
        ...prev,
        isReconnecting: false,
        lastError: attempt >= RECONNECT_MAX_ATTEMPTS
          ? 'Maximum reconnection attempts reached'
          : prev.lastError,
      }));
      return;
    }

    const delay = getReconnectDelay(attempt);
    
    setState((prev) => ({
      ...prev,
      isReconnecting: true,
      reconnectAttempts: attempt,
    }));

    reconnectTimeoutRef.current = setTimeout(() => {
      connectRef.current(true);
    }, delay);
  }, [getReconnectDelay]);

  // Connect to WebSocket
  const connect = useCallback((isReconnect = false) => {
    // Prevent duplicate connection attempts
    if (isConnectingRef.current) {
      console.log('[useWebSocket] Connection already in progress, skipping');
      return;
    }

    // Don't connect if already connected or connecting
    if (wsRef.current?.readyState === WebSocket.OPEN ||
        wsRef.current?.readyState === WebSocket.CONNECTING) {
      console.log('[useWebSocket] WebSocket already connected or connecting, skipping');
      return;
    }

    // Close existing connection if any
    if (wsRef.current) {
      console.log('[useWebSocket] Closing existing WebSocket connection before reconnecting');
      wsRef.current.close();
      wsRef.current = null;
    }

    // Set connecting flag
    isConnectingRef.current = true;
    console.log('[useWebSocket] Starting connection...');

    clearReconnectTimeout();
    shouldReconnectRef.current = true;

    setState((prev) => ({
      ...prev,
      isConnecting: true,
      isReconnecting: isReconnect,
      lastError: null,
    }));

    const token = localStorage.getItem('zmead_token');
    const ws = new WebSocket(`${WS_BASE_URL}/chat/${conversationId}?token=${token}`);

    ws.onopen = () => {
      console.log('[useWebSocket] Connection opened successfully');
      isConnectingRef.current = false;  // Clear connecting flag

      setState({
        isConnected: true,
        isConnecting: false,
        isReconnecting: false,
        reconnectAttempts: 0,
        lastError: null,
      });

      if (isReconnect) {
        onReconnect?.();
      }
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as StreamEvent;
        onEvent?.(data);
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error);
      }
    };

    ws.onerror = (error) => {
      console.error('[useWebSocket] WebSocket error:', error);
      isConnectingRef.current = false;  // Clear connecting flag

      setState((prev) => ({
        ...prev,
        lastError: 'Connection error',
      }));
      onError?.(error);
    };

    ws.onclose = (event) => {
      console.log('[useWebSocket] Connection closed, wasClean:', event.wasClean, 'code:', event.code);
      wsRef.current = null;
      isConnectingRef.current = false;  // Clear connecting flag

      setState((prev) => {
        const wasConnected = prev.isConnected;

        // Schedule reconnection if:
        // 1. shouldReconnect is true (not manually disconnected)
        // 2. Was previously connected or connecting
        // 3. Not a normal closure (code 1000) or was an abnormal closure
        const shouldAttemptReconnect = shouldReconnectRef.current && 
          (wasConnected || prev.isConnecting) && 
          (event.code !== 1000 || !event.wasClean);

        if (shouldAttemptReconnect) {
          console.log('[useWebSocket] Scheduling automatic reconnection...');
          // Use setTimeout to avoid state update during render
          setTimeout(() => {
            scheduleReconnect(prev.reconnectAttempts);
          }, 0);
        }

        return {
          ...prev,
          isConnected: false,
          isConnecting: false,
        };
      });

      onClose?.();
    };

    wsRef.current = ws;
  }, [conversationId, onEvent, onError, onClose, onReconnect, clearReconnectTimeout, scheduleReconnect]);

  // Keep connectRef in sync with connect
  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  // Disconnect from WebSocket
  const disconnect = useCallback(() => {
    shouldReconnectRef.current = false;
    clearReconnectTimeout();
    
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    setState({
      isConnected: false,
      isConnecting: false,
      isReconnecting: false,
      reconnectAttempts: 0,
      lastError: null,
    });
  }, [clearReconnectTimeout]);

  // Manual reconnect
  const reconnect = useCallback(() => {
    disconnect();
    setTimeout(() => connect(true), 100);
  }, [disconnect, connect]);

  // Send message
  // files can be either File objects (legacy) or uploaded file info with S3 URLs
  interface UploadedFileInfo {
    id: string;
    filename: string;
    content_type: string;
    size: number;
    url: string;
  }
  const sendMessage = useCallback((content: string, files?: File[] | UploadedFileInfo[]) => {
    console.log('[useWebSocket] sendMessage called, readyState:', wsRef.current?.readyState);

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      // Check if files are uploaded file info (have 'url' property) or raw File objects
      const fileData = files?.map((f) => {
        if ('url' in f) {
          // Uploaded file info with S3 URL
          return {
            id: f.id,
            name: f.filename,
            type: f.content_type,
            size: f.size,
            url: f.url,
          };
        } else {
          // Legacy: raw File object (shouldn't happen with new flow)
          return { name: f.name, size: f.size, type: f.type };
        }
      });
      const messageData = {
        type: 'message',
        content,
        files: fileData,
      };
      console.log('[useWebSocket] Sending message:', messageData);
      wsRef.current.send(JSON.stringify(messageData));
      console.log('[useWebSocket] Message sent successfully');
      return true;
    }
    console.warn('[useWebSocket] Cannot send message - WebSocket not OPEN');
    return false;
  }, []);

  // Stop task
  const stopTask = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'stop' }));
      return true;
    }
    return false;
  }, []);

  // Send credentials
  const sendCredentials = useCallback((type: 'password' | 'verification_code', value: string) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({
        type: 'credential_input',
        credentials: { type, value },
      }));
      return true;
    }
    return false;
  }, []);

  // Auto-connect on mount if enabled
  useEffect(() => {
    if (autoConnect && conversationId) {
      console.log('[useWebSocket] Auto-connecting on mount for conversation:', conversationId);
      // Small delay to ensure component is fully mounted
      const timer = setTimeout(() => {
        connectRef.current();
      }, 100);

      return () => {
        clearTimeout(timer);
        // Cleanup: disconnect when conversation changes or component unmounts
        disconnect();
      };
    }

    return () => {
      disconnect();
    };
  // Important: Include conversationId to reconnect when conversation changes
  }, [autoConnect, conversationId, disconnect]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      clearReconnectTimeout();
    };
  }, [clearReconnectTimeout]);

  return {
    ...state,
    connect,
    disconnect,
    reconnect,
    sendMessage,
    stopTask,
    sendCredentials,
  };
}
