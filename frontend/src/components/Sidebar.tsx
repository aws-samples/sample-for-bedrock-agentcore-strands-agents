import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useState, useEffect } from 'react';
import { useAuth } from '../contexts/AuthContext';
import api from '../services/api';
import type { Conversation } from '../types';

// Modern SVG Icons
const PlusIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M12 4v16m8-8H4" />
  </svg>
);

const HistoryIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.75}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
  </svg>
);

const LibraryIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.75}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M5 8h14M5 8a2 2 0 110-4h14a2 2 0 110 4M5 8v10a2 2 0 002 2h10a2 2 0 002-2V8m-9 4h4" />
  </svg>
);

const TemplateIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.75}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M4 5a1 1 0 011-1h14a1 1 0 011 1v2a1 1 0 01-1 1H5a1 1 0 01-1-1V5zM4 13a1 1 0 011-1h6a1 1 0 011 1v6a1 1 0 01-1 1H5a1 1 0 01-1-1v-6zM16 13a1 1 0 011-1h2a1 1 0 011 1v6a1 1 0 01-1 1h-2a1 1 0 01-1-1v-6z" />
  </svg>
);

const KnowledgeIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.75}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25" />
  </svg>
);

const TasksIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.75}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
  </svg>
);

const SettingsIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.75}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
    <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
  </svg>
);

const AdminIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.75}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z" />
  </svg>
);

const MenuIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
  </svg>
);

const CloseIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
  </svg>
);

const LogoutIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
  </svg>
);

const LoginIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M11 16l-4-4m0 0l4-4m-4 4h14m-5 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h7a3 3 0 013 3v1" />
  </svg>
);

const navItems = [
  { id: 'new-chat', path: '/history', label: 'New Chat', icon: PlusIcon, action: 'new', highlight: true },
  { id: 'history', path: '/history', label: 'History', icon: HistoryIcon, requiresAuth: true },
  { id: 'library', path: '/library', label: 'Library', icon: LibraryIcon, requiresAuth: true },
  { id: 'knowledge', path: '/knowledge', label: 'Knowledge Base', icon: KnowledgeIcon, requiresAuth: true },
  { id: 'tasks', path: '/tasks', label: 'Tasks', icon: TasksIcon, requiresAuth: true },
  { id: 'templates', path: '/templates', label: 'Templates', icon: TemplateIcon },
  { id: 'settings', path: '/settings', label: 'Settings', icon: SettingsIcon, requiresAuth: true },
  { id: 'admin', path: '/admin', label: 'Admin', icon: AdminIcon, requiresAuth: true, requiresSuperAdmin: true },
];

interface SidebarProps {
  isOpen?: boolean;
  onClose?: () => void;
}

export function Sidebar({ isOpen = true, onClose }: SidebarProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout, isAuthenticated } = useAuth();
  const [isCreating, setIsCreating] = useState(false);
  const [recentConversations, setRecentConversations] = useState<Conversation[]>([]);

  // Fetch recent conversations (only if authenticated)
  useEffect(() => {
    if (!isAuthenticated) {
      setRecentConversations([]);
      return;
    }
    
    const fetchRecent = async () => {
      try {
        const response = await api.get<{ conversations: Conversation[] }>('/conversations?limit=5');
        setRecentConversations(response.conversations || []);
      } catch (error) {
        console.error('Failed to fetch recent conversations:', error);
      }
    };
    fetchRecent();
  }, [location.pathname, isAuthenticated]); // Refresh when navigating or auth changes

  const handleNewConversation = async () => {
    if (isCreating) return;
    
    // If not authenticated, redirect to login
    if (!isAuthenticated) {
      navigate('/login');
      onClose?.();
      return;
    }
    
    setIsCreating(true);
    try {
      const response = await api.post<Conversation>('/conversations');
      navigate(`/chat/${response.id}`);
      onClose?.();
    } catch (error) {
      console.error('Failed to create conversation:', error);
    } finally {
      setIsCreating(false);
    }
  };

  const handleNavClick = (item: typeof navItems[0]) => {
    if (item.action === 'new') {
      handleNewConversation();
    } else if (item.requiresAuth && !isAuthenticated) {
      navigate('/login');
      onClose?.();
    } else {
      onClose?.();
    }
  };

  const isActive = (path: string) => {
    if (path === '/') {
      return location.pathname === '/' || location.pathname.startsWith('/chat/');
    }
    return location.pathname === path;
  };

  const isConversationActive = (id: string) => {
    return location.pathname === `/chat/${id}`;
  };

  return (
    <>
      {/* Mobile overlay */}
      {isOpen && (
        <div 
          className="fixed inset-0 bg-black/40 backdrop-blur-sm z-40 lg:hidden transition-opacity"
          onClick={onClose}
        />
      )}
      
      {/* Sidebar */}
      <aside 
        className={`
          fixed lg:static inset-y-0 left-0 z-50
          w-72 bg-slate-900 text-white h-screen flex flex-col
          transform transition-all duration-300 ease-out
          ${isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}
          shadow-2xl lg:shadow-none
        `}
      >
        {/* Header */}
        <div className="p-5 border-b border-slate-700/50">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl overflow-hidden shadow-lg shadow-indigo-500/30">
                <img src="/logo.png" alt="Zmead AI" className="w-full h-full object-cover" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-tight">Zmead AI</h1>
                <p className="text-xs text-slate-400">Intelligent Assistant</p>
              </div>
            </div>
            <button 
              onClick={onClose}
              className="lg:hidden p-2 hover:bg-slate-800 rounded-lg transition-colors"
            >
              <CloseIcon />
            </button>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 p-4 overflow-y-auto">
          <ul className="space-y-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = isActive(item.path);
              const isDisabled = item.requiresAuth && !isAuthenticated;
              const isSuperAdmin = user?.role === 'super_admin';
              
              // Hide admin menu for non-super-admin users
              if (item.requiresSuperAdmin && !isSuperAdmin) {
                return null;
              }
              
              if (item.action === 'new') {
                return (
                  <li key={item.id}>
                    <button
                      onClick={() => handleNavClick(item)}
                      disabled={isCreating}
                      className={`
                        w-full flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200
                        ${item.highlight 
                          ? 'bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-lg shadow-indigo-500/25 hover:shadow-indigo-500/40 hover:scale-[1.02]' 
                          : active 
                            ? 'bg-slate-800 text-white' 
                            : 'text-slate-300 hover:bg-slate-800/70 hover:text-white'
                        }
                        ${isCreating ? 'opacity-70 cursor-not-allowed' : ''}
                      `}
                    >
                      {isCreating ? (
                        <svg className="w-5 h-5 animate-spin" viewBox="0 0 24 24">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                        </svg>
                      ) : (
                        <Icon />
                      )}
                      <span className="font-medium">{isCreating ? 'Creating...' : item.label}</span>
                    </button>
                  </li>
                );
              }
              
              // For auth-required items when not authenticated, show as disabled link to login
              if (isDisabled) {
                return (
                  <li key={item.id}>
                    <Link
                      to="/login"
                      onClick={() => handleNavClick(item)}
                      className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-slate-500 hover:bg-slate-800/50 hover:text-slate-400"
                    >
                      <Icon />
                      <span className="font-medium">{item.label}</span>
                    </Link>
                  </li>
                );
              }
              
              return (
                <li key={item.id}>
                  <Link
                    to={item.path}
                    onClick={() => handleNavClick(item)}
                    className={`
                      flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200
                      ${active 
                        ? 'bg-slate-800 text-white sidebar-item-active' 
                        : 'text-slate-400 hover:bg-slate-800/50 hover:text-white'
                      }
                    `}
                  >
                    <Icon />
                    <span className="font-medium">{item.label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>

          {/* Recent Conversations */}
          {recentConversations.length > 0 && (
            <div className="mt-6 pt-4 border-t border-slate-700/50">
              <div className="flex items-center justify-between px-4 mb-2">
                <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Recent</h3>
                <Link 
                  to="/history" 
                  onClick={onClose}
                  className="text-xs text-slate-500 hover:text-slate-300 transition-colors cursor-pointer"
                >
                  View all
                </Link>
              </div>
              <ul className="space-y-0.5">
                {recentConversations.slice(0, 5).map((conv) => (
                  <li key={conv.id}>
                    <Link
                      to={`/chat/${conv.id}`}
                      onClick={onClose}
                      className={`
                        flex items-center gap-2 px-4 py-2 rounded-lg transition-all duration-150 cursor-pointer
                        ${isConversationActive(conv.id)
                          ? 'bg-slate-800 text-white'
                          : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
                        }
                      `}
                    >
                      <svg className="w-4 h-4 flex-shrink-0 opacity-60" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                      </svg>
                      <span className="text-sm truncate flex-1">
                        {conv.title || 'Untitled'}
                      </span>
                      {conv.task_status === 'running' && (
                        <span className="w-2 h-2 bg-indigo-500 rounded-full animate-pulse flex-shrink-0" />
                      )}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </nav>

        {/* User info footer */}
        <div className="p-4 border-t border-slate-700/50">
          {user ? (
            <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-800/50 hover:bg-slate-800 transition-colors group">
              {user.picture ? (
                <img 
                  src={user.picture} 
                  alt={user.name}
                  className="w-10 h-10 rounded-full ring-2 ring-slate-700 group-hover:ring-indigo-500 transition-all"
                />
              ) : (
                <div className="w-10 h-10 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-full flex items-center justify-center ring-2 ring-slate-700">
                  <span className="text-sm font-semibold">
                    {user.name?.charAt(0).toUpperCase()}
                  </span>
                </div>
              )}
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium truncate text-white">{user.name}</p>
                <p className="text-xs text-slate-400 truncate">{user.email}</p>
              </div>
              <button
                onClick={logout}
                className="p-2 text-slate-400 hover:text-white hover:bg-slate-700 rounded-lg transition-colors opacity-0 group-hover:opacity-100"
                title="Sign out"
              >
                <LogoutIcon />
              </button>
            </div>
          ) : (
            <Link
              to="/login"
              onClick={onClose}
              className="flex items-center justify-center gap-2 w-full p-3 rounded-xl bg-slate-800/50 hover:bg-slate-800 transition-colors text-slate-300 hover:text-white"
            >
              <LoginIcon />
              <span className="font-medium">Sign In</span>
            </Link>
          )}
        </div>
      </aside>
    </>
  );
}

// Mobile menu button component
export function MobileMenuButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="lg:hidden fixed top-4 left-4 z-30 p-2.5 bg-white text-slate-700 rounded-xl shadow-lg hover:shadow-xl transition-all border border-slate-200"
    >
      <MenuIcon />
    </button>
  );
}
