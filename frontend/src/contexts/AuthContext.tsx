import { createContext, useContext, useState, useCallback, useEffect } from 'react';
import type { ReactNode } from 'react';
import type { User } from '../types';
import api from '../services/api';

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (token: string, user: User) => void;
  logout: () => Promise<void>;
  checkTokenExpiry: () => boolean;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const TOKEN_KEY = 'zmead_token';
const USER_KEY = 'zmead_user';
const SESSION_KEY = 'zmead_session_id';
const TOKEN_EXPIRY_KEY = 'zmead_token_expiry';

// Helper to extract session_id and expiry from JWT token
function decodeJwtPayload(token: string): { session_id?: string; exp?: number } | null {
  try {
    const payload = token.split('.')[1];
    const decoded = JSON.parse(atob(payload));
    return decoded;
  } catch {
    return null;
  }
}

// Check if token is expired (with 5 minute buffer)
function isTokenExpired(expiryTimestamp: number): boolean {
  const bufferMs = 5 * 60 * 1000; // 5 minutes buffer
  return Date.now() >= (expiryTimestamp * 1000) - bufferMs;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  // Clear auth state (used internally and by API interceptor)
  const clearAuthState = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(SESSION_KEY);
    localStorage.removeItem(TOKEN_EXPIRY_KEY);
    api.setToken(null);
    setUser(null);
  }, []);

  // Fetch fresh user data from backend
  const refreshUser = useCallback(async () => {
    const storedToken = localStorage.getItem(TOKEN_KEY);
    if (!storedToken) {
      setUser(null);
      return;
    }

    try {
      api.setToken(storedToken);
      const freshUser = await api.get<User>('/auth/me');
      setUser(freshUser);
      // Update localStorage with fresh data
      localStorage.setItem(USER_KEY, JSON.stringify(freshUser));
    } catch (error) {
      console.error('Failed to refresh user:', error);
      // Token might be invalid, clear auth state
      clearAuthState();
    }
  }, [clearAuthState]);

  // Initialize: check token and fetch fresh user data
  useEffect(() => {
    const initAuth = async () => {
      const storedToken = localStorage.getItem(TOKEN_KEY);
      const storedExpiry = localStorage.getItem(TOKEN_EXPIRY_KEY);

      if (!storedToken) {
        setIsLoading(false);
        return;
      }

      // Check if token is expired
      if (storedExpiry) {
        const expiryTimestamp = parseInt(storedExpiry, 10);
        if (isTokenExpired(expiryTimestamp)) {
          clearAuthState();
          setIsLoading(false);
          return;
        }
      }

      // Fetch fresh user data from backend
      await refreshUser();
      setIsLoading(false);
    };

    initAuth();
  }, [clearAuthState, refreshUser]);

  // Check if token is expired and clear if so
  const checkTokenExpiry = useCallback((): boolean => {
    const storedExpiry = localStorage.getItem(TOKEN_EXPIRY_KEY);
    if (storedExpiry) {
      const expiryTimestamp = parseInt(storedExpiry, 10);
      if (isTokenExpired(expiryTimestamp)) {
        clearAuthState();
        return true; // Token was expired
      }
    }
    return false; // Token is valid
  }, [clearAuthState]);

  const login = useCallback((token: string, userData: User) => {
    // Decode token to get expiry and session_id
    const payload = decodeJwtPayload(token);
    
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(userData));
    
    if (payload) {
      // Store session_id
      if (payload.session_id) {
        localStorage.setItem(SESSION_KEY, payload.session_id);
      }
      // Store expiry timestamp
      if (payload.exp) {
        localStorage.setItem(TOKEN_EXPIRY_KEY, payload.exp.toString());
      }
    }
    
    api.setToken(token);
    setUser(userData);

    // Report user timezone to backend
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      api.put('/auth/timezone', { timezone: tz }).catch(() => {});
    } catch {}
  }, []);

  const logout = useCallback(async () => {
    const sessionId = localStorage.getItem(SESSION_KEY);
    
    // Call logout API to invalidate session on server
    if (sessionId) {
      try {
        await api.post('/auth/logout', { session_id: sessionId });
      } catch {
        // Continue with local logout even if API call fails
        console.error('Failed to logout on server');
      }
    }
    
    clearAuthState();
  }, [clearAuthState]);

  // Set up API interceptor for 401 responses
  useEffect(() => {
    api.setAuthErrorHandler(() => {
      clearAuthState();
      // Redirect to home/login page
      window.location.href = '/';
    });
  }, [clearAuthState]);

  // Periodically check token expiry and refresh user data (every minute)
  useEffect(() => {
    const interval = setInterval(async () => {
      if (!checkTokenExpiry() && user) {
        // Token is valid, refresh user data to get latest status
        await refreshUser();
      }
    }, 60 * 1000);
    
    return () => clearInterval(interval);
  }, [checkTokenExpiry, refreshUser, user]);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: !!user,
        isLoading,
        login,
        logout,
        checkTokenExpiry,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
