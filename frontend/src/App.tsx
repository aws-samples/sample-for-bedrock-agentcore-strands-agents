import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { Layout } from './components/Layout';
import { Home } from './pages/Home';
import { Login } from './pages/Login';
import { AuthCallback } from './pages/AuthCallback';
import { History } from './pages/History';
import { Library } from './pages/Library';
import { Templates } from './pages/Templates';
import { Settings } from './pages/Settings';
import { Chat } from './pages/Chat';
import { Admin } from './pages/Admin';
import { PendingApproval } from './pages/PendingApproval';
import DiagramViewer from './pages/DiagramViewer';
import KnowledgeBase from './pages/KnowledgeBase';
import KnowledgeDetail from './pages/KnowledgeDetail';
import Tasks from './pages/Tasks';
import MCPOAuthCallback from './pages/MCPOAuthCallback';

function AppRoutes() {
  const { isAuthenticated, user, isLoading } = useAuth();
  
  // Show loading spinner while checking auth
  if (isLoading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }
  
  // Check user status - only meaningful when authenticated
  const isPendingOrRejected = isAuthenticated && (user?.status === 'pending' || user?.status === 'rejected');
  const isSuperAdmin = user?.role === 'super_admin';

  // Not authenticated - show public routes
  if (!isAuthenticated) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/auth/google/callback" element={<AuthCallback provider="google" />} />
        <Route path="/auth/github/callback" element={<AuthCallback provider="github" />} />
        <Route path="/auth/cognito/callback" element={<AuthCallback provider="cognito" />} />
        <Route path="/" element={<Home />} />
        <Route path="/templates" element={<Templates />} />
        <Route path="/history" element={<Navigate to="/login" replace />} />
        <Route path="/library" element={<Navigate to="/login" replace />} />
        <Route path="/settings" element={<Navigate to="/login" replace />} />
        <Route path="/knowledge" element={<Navigate to="/login" replace />} />
        <Route path="/knowledge/:id" element={<Navigate to="/login" replace />} />
        <Route path="/tasks" element={<Navigate to="/login" replace />} />
        <Route path="/chat/:conversationId" element={<Navigate to="/login" replace />} />
        <Route path="/admin" element={<Navigate to="/login" replace />} />
        <Route path="/pending" element={<Navigate to="/login" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  // Authenticated but not approved - show pending page
  if (isPendingOrRejected) {
    return (
      <Routes>
        <Route path="/pending" element={<PendingApproval />} />
        <Route path="/auth/google/callback" element={<AuthCallback provider="google" />} />
        <Route path="/auth/github/callback" element={<AuthCallback provider="github" />} />
        <Route path="/auth/cognito/callback" element={<AuthCallback provider="cognito" />} />
        <Route path="*" element={<Navigate to="/pending" replace />} />
      </Routes>
    );
  }

  // Authenticated and approved - show full app
  return (
    <Routes>
      <Route path="/login" element={<Navigate to="/" replace />} />
      <Route path="/auth/google/callback" element={<AuthCallback provider="google" />} />
      <Route path="/auth/github/callback" element={<AuthCallback provider="github" />} />
      <Route path="/auth/cognito/callback" element={<AuthCallback provider="cognito" />} />
      <Route path="/pending" element={<Navigate to="/" replace />} />
      {/* Full-screen pages — outside Layout (no sidebar) */}
      <Route path="/diagram" element={<DiagramViewer />} />
      <Route path="/mcp/oauth/callback" element={<MCPOAuthCallback />} />
      <Route path="/" element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="templates" element={<Templates />} />
        <Route path="history" element={<History />} />
        <Route path="library" element={<Library />} />
        <Route path="knowledge" element={<KnowledgeBase />} />
        <Route path="knowledge/:id" element={<KnowledgeDetail />} />
        <Route path="tasks" element={<Tasks />} />
        <Route path="settings" element={<Settings />} />
        <Route path="chat/:conversationId" element={<Chat />} />
        {isSuperAdmin && <Route path="admin" element={<Admin />} />}
      </Route>
      {!isSuperAdmin && <Route path="/admin" element={<Navigate to="/" replace />} />}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
