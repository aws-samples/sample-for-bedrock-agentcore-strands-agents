import { useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';

/**
 * Hook that redirects to login if user is not authenticated.
 * Use this in components that require authentication.
 * 
 * @param redirectTo - Optional path to redirect to after login (defaults to current path)
 * @returns The current user if authenticated, null otherwise
 */
export function useRequireAuth(redirectTo?: string) {
  const { user, isAuthenticated, isLoading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      // Store the intended destination for redirect after login
      const returnTo = redirectTo || location.pathname;
      navigate('/login', { 
        replace: true,
        state: { from: returnTo }
      });
    }
  }, [isAuthenticated, isLoading, navigate, location.pathname, redirectTo]);

  return {
    user,
    isAuthenticated,
    isLoading,
  };
}

/**
 * Hook that redirects authenticated users away from public pages (like login).
 * Use this in components that should only be accessible to unauthenticated users.
 * 
 * @param redirectTo - Path to redirect authenticated users to (defaults to '/')
 */
export function useRedirectIfAuthenticated(redirectTo: string = '/') {
  const { isAuthenticated, isLoading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      // Check if there's a stored return path
      const state = location.state as { from?: string } | null;
      const destination = state?.from || redirectTo;
      navigate(destination, { replace: true });
    }
  }, [isAuthenticated, isLoading, navigate, redirectTo, location.state]);

  return {
    isAuthenticated,
    isLoading,
  };
}
