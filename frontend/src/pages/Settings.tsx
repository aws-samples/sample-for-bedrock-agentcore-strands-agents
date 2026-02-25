import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import api from '../services/api';
import type { MCPServerConfig, AgentSkill, OAuthDiscoveryResponse } from '../types';

// Icons
const UserIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
  </svg>
);

const LogoutIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
  </svg>
);

const GoogleIcon = () => (
  <svg className="w-5 h-5" viewBox="0 0 24 24">
    <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
    <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
    <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
    <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
  </svg>
);

const GitHubIcon = () => (
  <svg className="w-5 h-5" viewBox="0 0 24 24" fill="currentColor">
    <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/>
  </svg>
);

const PlugIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" />
  </svg>
);

const PlusIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
  </svg>
);

const TrashIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
  </svg>
);

const RefreshIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
  </svg>
);

const ChevronIcon = ({ open }: { open: boolean }) => (
  <svg className={`w-4 h-4 transition-transform duration-200 ${open ? 'rotate-90' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
  </svg>
);

const CloseIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
  </svg>
);

// Helper to extract auth provider from user ID
const getAuthProvider = (userId?: string): 'google' | 'github' | 'unknown' => {
  if (!userId) return 'unknown';
  if (userId.startsWith('github_')) return 'github';
  if (userId.startsWith('google_')) return 'google';
  return 'unknown';
};

const AuthProviderBadge = ({ provider }: { provider: 'google' | 'github' | 'unknown' }) => {
  if (provider === 'github') {
    return (
      <div className="inline-flex items-center gap-2 px-4 py-2 bg-slate-100 rounded-xl text-sm text-slate-700">
        <GitHubIcon />
        <span>Connected with GitHub</span>
      </div>
    );
  }
  if (provider === 'google') {
    return (
      <div className="inline-flex items-center gap-2 px-4 py-2 bg-slate-100 rounded-xl text-sm text-slate-700">
        <GoogleIcon />
        <span>Connected with Google</span>
      </div>
    );
  }
  return null;
};

const ShieldIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
  </svg>
);

const SparkleIcon = () => (
  <svg className="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
    <path d="M12 2L9.19 8.63L2 9.24L7.46 13.97L5.82 21L12 17.27L18.18 21L16.54 13.97L22 9.24L14.81 8.63L12 2Z" />
  </svg>
);

const SkillIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
  </svg>
);

function SignOutModal({ isOpen, onClose, onConfirm, isLoading }: { isOpen: boolean; onClose: () => void; onConfirm: () => void; isLoading: boolean }) {
  if (!isOpen) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full animate-slide-up">
        <div className="w-12 h-12 mx-auto mb-4 bg-red-100 rounded-xl flex items-center justify-center text-red-600">
          <LogoutIcon />
        </div>
        <h3 className="text-lg font-semibold text-slate-900 text-center mb-2">Sign Out</h3>
        <p className="text-slate-600 text-center mb-6">Are you sure you want to sign out? You'll need to sign in again to access your conversations.</p>
        <div className="flex gap-3">
          <button onClick={onClose} disabled={isLoading} className="flex-1 px-4 py-2.5 text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl font-medium transition-colors disabled:opacity-50 cursor-pointer">Cancel</button>
          <button onClick={onConfirm} disabled={isLoading} className="flex-1 px-4 py-2.5 bg-red-600 text-white rounded-xl font-medium hover:bg-red-700 transition-colors disabled:opacity-50 flex items-center justify-center gap-2 cursor-pointer">
            {isLoading ? (
              <>
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                Signing out...
              </>
            ) : (
              <>
                <LogoutIcon />
                Sign Out
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

// --- Add MCP Server Modal ---

type AuthTypeOption = 'none' | 'api_key' | 'oauth';

interface AddServerForm {
  name: string;
  description: string;
  endpoint: string;
  auth_type: AuthTypeOption;
  api_key: string;
  auth_header: string;
  client_id: string;
  client_secret: string;
  authorization_url: string;
  token_url: string;
  scopes: string;
}

const INITIAL_ADD_FORM: AddServerForm = {
  name: '',
  description: '',
  endpoint: '',
  auth_type: 'none',
  api_key: '',
  auth_header: '',
  client_id: '',
  client_secret: '',
  authorization_url: '',
  token_url: '',
  scopes: '',
};

function AddMCPServerModal({ isOpen, onClose, onAdd }: {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (form: AddServerForm) => Promise<MCPServerConfig | void>;
}) {
  const [form, setForm] = useState<AddServerForm>({ ...INITIAL_ADD_FORM });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [showApiKey, setShowApiKey] = useState(false);
  const [showClientSecret, setShowClientSecret] = useState(false);
  // OAuth discovery state
  const [discoveryPhase, setDiscoveryPhase] = useState<'idle' | 'discovering' | 'needs_credentials' | 'authorizing'>('idle');
  const [discovery, setDiscovery] = useState<OAuthDiscoveryResponse | null>(null);
  const [createdServerId, setCreatedServerId] = useState<string | null>(null);

  if (!isOpen) return null;

  const startOAuthAuthorize = async (serverId: string) => {
    setDiscoveryPhase('authorizing');
    try {
      const oauthResp = await api.initiateMCPOAuth(serverId);
      const popup = window.open(oauthResp.authorization_url, 'mcp-oauth', 'width=600,height=700');
      const handler = (event: MessageEvent) => {
        if (event.origin !== window.location.origin) return;
        if (event.data?.type === 'mcp-oauth-complete') {
          window.removeEventListener('message', handler);
          if (!event.data.success) {
            setError(`OAuth failed: ${event.data.error || 'Unknown error'}`);
            setDiscoveryPhase('idle');
          } else {
            // Success — close modal
            setForm({ ...INITIAL_ADD_FORM });
            setShowApiKey(false);
            setShowClientSecret(false);
            setDiscoveryPhase('idle');
            setDiscovery(null);
            setCreatedServerId(null);
            onClose();
          }
        }
      };
      window.addEventListener('message', handler);
      popup?.focus();
    } catch (oauthErr) {
      setError(oauthErr instanceof Error ? oauthErr.message : 'Failed to start OAuth flow');
      setDiscoveryPhase('idle');
    }
  };

  const handleSubmitCredentials = async () => {
    if (!createdServerId || !form.client_id.trim()) {
      setError('Client ID is required');
      return;
    }
    setError('');
    setIsSubmitting(true);
    try {
      await api.updateMCPServerOAuthCredentials(createdServerId, {
        client_id: form.client_id,
        client_secret: form.client_secret || undefined,
        scopes: form.scopes || undefined,
        authorization_url: form.authorization_url || undefined,
      });
      await startOAuthAuthorize(createdServerId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update credentials');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim() || !form.endpoint.trim()) {
      setError('Name and Endpoint URL are required');
      return;
    }
    // For OAuth with manual URLs (advanced), keep original validation
    if (form.auth_type === 'oauth' && form.authorization_url.trim() && form.token_url.trim()) {
      if (!form.client_id.trim()) {
        setError('Client ID is required for OAuth');
        return;
      }
    }
    setError('');
    setIsSubmitting(true);
    try {
      const result = await onAdd(form);
      if (form.auth_type === 'oauth' && result && result.id) {
        // If user provided all manual OAuth fields, skip discovery
        if (form.client_id.trim() && form.authorization_url.trim() && form.token_url.trim()) {
          await startOAuthAuthorize(result.id);
          setIsSubmitting(false);
          return;
        }

        // Auto-discover OAuth metadata
        setCreatedServerId(result.id);
        setDiscoveryPhase('discovering');
        try {
          const disc = await api.discoverMCPOAuth(result.id);
          setDiscovery(disc);

          if (disc.dcr_supported || !disc.needs_client_credentials) {
            // DCR succeeded or client_id was already known — go straight to authorize
            await startOAuthAuthorize(result.id);
          } else {
            // Need client credentials from user
            setDiscoveryPhase('needs_credentials');
            setIsSubmitting(false);
            return;
          }
        } catch (discErr) {
          setError(discErr instanceof Error ? discErr.message : 'OAuth discovery failed');
          setDiscoveryPhase('idle');
          setIsSubmitting(false);
          return;
        }
      } else {
        // Non-OAuth or no result — just close
        setForm({ ...INITIAL_ADD_FORM });
        setShowApiKey(false);
        setShowClientSecret(false);
        setDiscoveryPhase('idle');
        setDiscovery(null);
        setCreatedServerId(null);
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add server');
    } finally {
      setIsSubmitting(false);
    }
  };

  const EyeIcon = ({ visible }: { visible: boolean }) => visible ? (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-5 h-5">
      <path fillRule="evenodd" d="M3.28 2.22a.75.75 0 00-1.06 1.06l14.5 14.5a.75.75 0 101.06-1.06l-1.745-1.745a10.029 10.029 0 003.3-4.38 1.651 1.651 0 000-1.185A10.004 10.004 0 009.999 3a9.956 9.956 0 00-4.744 1.194L3.28 2.22zM7.752 6.69l1.092 1.092a2.5 2.5 0 013.374 3.373l1.092 1.092a4 4 0 00-5.558-5.558z" clipRule="evenodd" />
      <path d="M10.748 13.93l2.523 2.523A9.987 9.987 0 0110 17c-4.257 0-7.855-2.66-9.336-6.41a1.651 1.651 0 010-1.186A10.007 10.007 0 014.09 5.12L6.06 7.09a4 4 0 004.688 4.688l.75.75.25.25z" />
    </svg>
  ) : (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-5 h-5">
      <path d="M10 12.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5z" />
      <path fillRule="evenodd" d="M.664 10.59a1.651 1.651 0 010-1.186A10.004 10.004 0 0110 3c4.257 0 7.893 2.66 9.336 6.41.147.381.146.804 0 1.186A10.004 10.004 0 0110 17c-4.257 0-7.893-2.66-9.336-6.41zM14 10a4 4 0 11-8 0 4 4 0 018 0z" clipRule="evenodd" />
    </svg>
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-white rounded-2xl shadow-2xl max-w-lg w-full animate-slide-up max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 sticky top-0 bg-white z-10">
          <h3 className="text-lg font-semibold text-slate-900">Add MCP Server</h3>
          <button onClick={onClose} className="p-1 text-slate-400 hover:text-slate-600 rounded-lg transition-colors cursor-pointer">
            <CloseIcon />
          </button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{error}</div>
          )}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Name</label>
            <input
              type="text"
              value={form.name}
              onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
              placeholder="e.g. GitHub Tools"
              className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Description</label>
            <input
              type="text"
              value={form.description}
              onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
              placeholder="Optional description"
              className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Endpoint URL</label>
            <input
              type="text"
              value={form.endpoint}
              onChange={e => setForm(f => ({ ...f, endpoint: e.target.value }))}
              placeholder="https://mcp.example.com/sse"
              className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
            />
            <p className="mt-1 text-xs text-slate-400">Streamable HTTP endpoint of the MCP server</p>
          </div>

          {/* Auth Type Selector */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Authentication</label>
            <div className="flex gap-1 bg-slate-100 rounded-xl p-1">
              {(['none', 'api_key', 'oauth'] as AuthTypeOption[]).map(opt => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setForm(f => ({ ...f, auth_type: opt }))}
                  className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium transition-colors cursor-pointer ${
                    form.auth_type === opt ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  {opt === 'none' ? 'None' : opt === 'api_key' ? 'API Key' : 'OAuth 2.1'}
                </button>
              ))}
            </div>
          </div>

          {/* API Key fields */}
          {form.auth_type === 'api_key' && (
            <>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">API Key</label>
                <div className="relative">
                  <input
                    type={showApiKey ? 'text' : 'password'}
                    value={form.api_key}
                    onChange={e => setForm(f => ({ ...f, api_key: e.target.value }))}
                    placeholder="sk-..."
                    className="w-full px-4 py-2.5 pr-12 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                  />
                  <button
                    type="button"
                    onClick={() => setShowApiKey(v => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
                    tabIndex={-1}
                  >
                    <EyeIcon visible={showApiKey} />
                  </button>
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Auth Header (optional)</label>
                <input
                  type="text"
                  value={form.auth_header}
                  onChange={e => setForm(f => ({ ...f, auth_header: e.target.value }))}
                  placeholder="Authorization"
                  className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                />
                <p className="mt-1 text-xs text-slate-400">Default: Authorization (Bearer). Use custom headers like X-Figma-Token for Figma</p>
              </div>
            </>
          )}

          {/* OAuth fields */}
          {form.auth_type === 'oauth' && discoveryPhase === 'idle' && (
            <>
              <div className="px-4 py-3 bg-indigo-50 border border-indigo-100 rounded-xl text-sm text-indigo-700">
                OAuth endpoints will be auto-discovered from the server. Just provide the endpoint URL above and click Add Server.
              </div>
              <details className="group">
                <summary className="text-xs font-medium text-slate-400 cursor-pointer hover:text-slate-600 transition-colors">
                  Advanced: manually provide OAuth URLs
                </summary>
                <div className="mt-3 space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Client ID</label>
                    <input
                      type="text"
                      value={form.client_id}
                      onChange={e => setForm(f => ({ ...f, client_id: e.target.value }))}
                      placeholder="your-client-id"
                      className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Client Secret</label>
                    <div className="relative">
                      <input
                        type={showClientSecret ? 'text' : 'password'}
                        value={form.client_secret}
                        onChange={e => setForm(f => ({ ...f, client_secret: e.target.value }))}
                        placeholder="your-client-secret"
                        className="w-full px-4 py-2.5 pr-12 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                      />
                      <button
                        type="button"
                        onClick={() => setShowClientSecret(v => !v)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
                        tabIndex={-1}
                      >
                        <EyeIcon visible={showClientSecret} />
                      </button>
                    </div>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Authorization URL</label>
                    <input
                      type="url"
                      value={form.authorization_url}
                      onChange={e => setForm(f => ({ ...f, authorization_url: e.target.value }))}
                      placeholder="https://provider.com/oauth/authorize"
                      className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Token URL</label>
                    <input
                      type="url"
                      value={form.token_url}
                      onChange={e => setForm(f => ({ ...f, token_url: e.target.value }))}
                      placeholder="https://provider.com/oauth/token"
                      className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Scopes (optional)</label>
                    <input
                      type="text"
                      value={form.scopes}
                      onChange={e => setForm(f => ({ ...f, scopes: e.target.value }))}
                      placeholder="read write"
                      className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                    />
                    <p className="mt-1 text-xs text-slate-400">Space-separated list of OAuth scopes</p>
                  </div>
                </div>
              </details>
            </>
          )}

          {/* OAuth discovery in progress */}
          {form.auth_type === 'oauth' && discoveryPhase === 'discovering' && (
            <div className="flex items-center gap-3 px-4 py-3 bg-indigo-50 border border-indigo-100 rounded-xl text-sm text-indigo-700">
              <div className="w-4 h-4 border-2 border-indigo-400 border-t-transparent rounded-full animate-spin shrink-0" />
              Discovering OAuth configuration from server...
            </div>
          )}

          {/* OAuth needs client credentials */}
          {form.auth_type === 'oauth' && discoveryPhase === 'needs_credentials' && (
            <>
              <div className="px-4 py-3 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-700">
                This server requires a pre-registered OAuth app. Provide the Client ID and Client Secret from your app registration
                {discovery?.authorization_endpoint && (
                  <span> (authorization server: <code className="text-xs bg-amber-100 px-1 rounded">{new URL(discovery.authorization_endpoint).origin}</code>)</span>
                )}
                .
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Client ID</label>
                <input
                  type="text"
                  value={form.client_id}
                  onChange={e => setForm(f => ({ ...f, client_id: e.target.value }))}
                  placeholder="your-client-id"
                  className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                  autoFocus
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Client Secret</label>
                <div className="relative">
                  <input
                    type={showClientSecret ? 'text' : 'password'}
                    value={form.client_secret}
                    onChange={e => setForm(f => ({ ...f, client_secret: e.target.value }))}
                    placeholder="your-client-secret"
                    className="w-full px-4 py-2.5 pr-12 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                  />
                  <button
                    type="button"
                    onClick={() => setShowClientSecret(v => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
                    tabIndex={-1}
                  >
                    <EyeIcon visible={showClientSecret} />
                  </button>
                </div>
              </div>
              <details className="group">
                <summary className="text-xs font-medium text-slate-400 cursor-pointer hover:text-slate-600 transition-colors">
                  Advanced: override discovered OAuth settings
                </summary>
                <div className="mt-3 space-y-3">
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">
                      Scopes
                      {discovery?.scopes && <span className="ml-1 text-xs text-slate-400">(discovered: {discovery.scopes})</span>}
                    </label>
                    <input
                      type="text"
                      value={form.scopes}
                      onChange={e => setForm(f => ({ ...f, scopes: e.target.value }))}
                      placeholder={discovery?.scopes || 'e.g. file_content:read'}
                      className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                    />
                    <p className="mt-1 text-xs text-slate-400">Override if the discovered scope doesn't work with your app</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">
                      Authorization URL
                      {discovery?.authorization_endpoint && <span className="ml-1 text-xs text-slate-400">(discovered)</span>}
                    </label>
                    <input
                      type="url"
                      value={form.authorization_url}
                      onChange={e => setForm(f => ({ ...f, authorization_url: e.target.value }))}
                      placeholder={discovery?.authorization_endpoint || 'https://provider.com/oauth/authorize'}
                      className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                    />
                    <p className="mt-1 text-xs text-slate-400">Override if the MCP-specific endpoint doesn't accept pre-registered apps</p>
                  </div>
                </div>
              </details>
              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => { setDiscoveryPhase('idle'); setCreatedServerId(null); setDiscovery(null); }}
                  className="flex-1 px-4 py-2.5 text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl font-medium transition-colors cursor-pointer"
                >
                  Back
                </button>
                <button
                  type="button"
                  onClick={handleSubmitCredentials}
                  disabled={isSubmitting || !form.client_id.trim()}
                  className="flex-1 px-4 py-2.5 bg-indigo-600 text-white rounded-xl font-medium hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-50 flex items-center justify-center gap-2"
                >
                  {isSubmitting ? (
                    <>
                      <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      Connecting...
                    </>
                  ) : 'Connect with OAuth'}
                </button>
              </div>
            </>
          )}

          {/* OAuth authorizing */}
          {form.auth_type === 'oauth' && discoveryPhase === 'authorizing' && (
            <div className="flex items-center gap-3 px-4 py-3 bg-indigo-50 border border-indigo-100 rounded-xl text-sm text-indigo-700">
              <div className="w-4 h-4 border-2 border-indigo-400 border-t-transparent rounded-full animate-spin shrink-0" />
              Waiting for authorization in popup window...
            </div>
          )}

          {/* Hide default buttons when showing credential input or authorizing */}
          {discoveryPhase !== 'needs_credentials' && discoveryPhase !== 'authorizing' && (
            <div className="flex gap-3 pt-2">
              <button type="button" onClick={onClose} disabled={isSubmitting} className="flex-1 px-4 py-2.5 text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl font-medium transition-colors cursor-pointer disabled:opacity-50">
                Cancel
              </button>
              <button type="submit" disabled={isSubmitting} className="flex-1 px-4 py-2.5 bg-indigo-600 text-white rounded-xl font-medium hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-50 flex items-center justify-center gap-2">
                {isSubmitting ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    {discoveryPhase === 'discovering' ? 'Discovering...' : 'Adding...'}
                  </>
                ) : (
                  <>
                    <PlusIcon />
                    Add Server
                  </>
                )}
              </button>
            </div>
          )}
        </form>
      </div>
    </div>
  );
}

// --- Edit MCP Server Modal ---
function EditMCPServerModal({ server, onClose, onSave, onRefresh }: {
  server: MCPServerConfig;
  onClose: () => void;
  onSave: (data: { name?: string; endpoint?: string; description?: string; api_key?: string; auth_header?: string; clear_api_key?: boolean }) => Promise<void>;
  onRefresh: () => void;
}) {
  const [name, setName] = useState(server.name);
  const [endpoint, setEndpoint] = useState(server.endpoint || '');
  const [description, setDescription] = useState(server.description || '');
  const [apiKey, setApiKey] = useState('');
  const [authHeader, setAuthHeader] = useState(server.auth_header || '');
  const [clearApiKey, setClearApiKey] = useState(false);
  const [showApiKey, setShowApiKey] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [connectingOAuth, setConnectingOAuth] = useState(false);

  const isOAuth = server.auth_type === 'oauth';

  const handleOAuthConnect = async () => {
    setConnectingOAuth(true);
    setError('');
    try {
      // Discover first, then authorize
      const disc = await api.discoverMCPOAuth(server.id);
      if (disc.needs_client_credentials) {
        setError('Server requires OAuth client credentials. Please re-add the server with OAuth auth type to configure.');
        setConnectingOAuth(false);
        return;
      }
      const resp = await api.initiateMCPOAuth(server.id);
      const popup = window.open(resp.authorization_url, 'mcp-oauth', 'width=600,height=700');
      const handler = (event: MessageEvent) => {
        if (event.origin !== window.location.origin) return;        if (event.data?.type === 'mcp-oauth-complete') {
          window.removeEventListener('message', handler);
          setConnectingOAuth(false);
          onRefresh();
          onClose();
        }
      };
      window.addEventListener('message', handler);
      popup?.focus();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'OAuth connection failed');
      setConnectingOAuth(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !endpoint.trim()) {
      setError('Name and Endpoint URL are required');
      return;
    }
    setError('');
    setIsSubmitting(true);
    try {
      const data: Record<string, unknown> = {};
      if (name !== server.name) data.name = name;
      if (endpoint !== (server.endpoint || '')) data.endpoint = endpoint;
      if (description !== (server.description || '')) data.description = description;
      if (!isOAuth) {
        if (authHeader !== (server.auth_header || '')) data.auth_header = authHeader || undefined;
        if (clearApiKey) {
          data.clear_api_key = true;
        } else if (apiKey) {
          data.api_key = apiKey;
        }
      }
      await onSave(data as { name?: string; endpoint?: string; description?: string; api_key?: string; auth_header?: string; clear_api_key?: boolean });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update server');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-white rounded-2xl shadow-2xl max-w-lg w-full animate-slide-up">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
          <h3 className="text-lg font-semibold text-slate-900">Edit MCP Server</h3>
          <button onClick={onClose} className="p-1 text-slate-400 hover:text-slate-600 rounded-lg transition-colors cursor-pointer">
            <CloseIcon />
          </button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{error}</div>
          )}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Name</label>
            <input
              type="text"
              value={name}
              onChange={e => setName(e.target.value)}
              className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Description</label>
            <input
              type="text"
              value={description}
              onChange={e => setDescription(e.target.value)}
              placeholder="Optional description"
              className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Endpoint URL</label>
            <input
              type="text"
              value={endpoint}
              onChange={e => setEndpoint(e.target.value)}
              placeholder="https://mcp.example.com/sse"
              className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
            />
          </div>

          {/* OAuth section */}
          {isOAuth && (
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1.5">Authentication</label>
              <div className={`flex items-center justify-between px-4 py-3 rounded-xl border ${
                server.oauth_connected
                  ? 'bg-emerald-50 border-emerald-200'
                  : 'bg-amber-50 border-amber-200'
              }`}>
                <div className="flex items-center gap-2">
                  <span className={`w-2 h-2 rounded-full ${server.oauth_connected ? 'bg-emerald-500' : 'bg-amber-500'}`} />
                  <span className={`text-sm font-medium ${server.oauth_connected ? 'text-emerald-700' : 'text-amber-700'}`}>
                    {server.oauth_connected ? 'OAuth Connected' : 'OAuth Not Connected'}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={handleOAuthConnect}
                  disabled={connectingOAuth}
                  className="px-3 py-1.5 text-xs font-medium text-indigo-600 bg-white border border-indigo-200 rounded-lg hover:bg-indigo-50 transition-colors cursor-pointer disabled:opacity-50 flex items-center gap-1.5"
                >
                  {connectingOAuth ? (
                    <div className="w-3.5 h-3.5 border-2 border-indigo-400 border-t-transparent rounded-full animate-spin" />
                  ) : null}
                  {server.oauth_connected ? 'Reconnect' : 'Connect'}
                </button>
              </div>
            </div>
          )}

          {/* API Key section — only for non-OAuth servers */}
          {!isOAuth && (
            <>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">
                  API Key
                  {server.has_api_key && !clearApiKey && (
                    <span className="ml-2 text-xs text-slate-400">(currently set)</span>
                  )}
                </label>
                {server.has_api_key && !clearApiKey ? (
                  <div className="flex items-center gap-2">
                    <span className="flex-1 px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-sm text-slate-400">••••••••</span>
                    <button
                      type="button"
                      onClick={() => setClearApiKey(true)}
                      className="px-3 py-2.5 text-sm text-red-600 hover:bg-red-50 border border-red-200 rounded-xl transition-colors cursor-pointer"
                    >
                      Remove
                    </button>
                    <button
                      type="button"
                      onClick={() => { setClearApiKey(false); setShowApiKey(true); }}
                      className="px-3 py-2.5 text-sm text-indigo-600 hover:bg-indigo-50 border border-indigo-200 rounded-xl transition-colors cursor-pointer"
                    >
                      Change
                    </button>
                  </div>
                ) : (
                  <div className="space-y-2">
                    {clearApiKey && (
                      <div className="flex items-center gap-2 px-3 py-2 bg-red-50 border border-red-200 rounded-xl text-xs text-red-600">
                        <span>API key will be removed on save</span>
                        <button type="button" onClick={() => setClearApiKey(false)} className="ml-auto text-red-500 hover:text-red-700 cursor-pointer">Undo</button>
                      </div>
                    )}
                    <div className="relative">
                      <input
                        type={showApiKey ? 'text' : 'password'}
                        value={apiKey}
                        onChange={e => { setApiKey(e.target.value); if (e.target.value) setClearApiKey(false); }}
                        placeholder={clearApiKey ? 'Enter new key or leave empty to remove' : 'sk-...'}
                        className="w-full px-4 py-2.5 pr-12 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                      />
                      <button
                        type="button"
                        onClick={() => setShowApiKey(v => !v)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
                        tabIndex={-1}
                      >
                        {showApiKey ? (
                          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-5 h-5">
                            <path fillRule="evenodd" d="M3.28 2.22a.75.75 0 00-1.06 1.06l14.5 14.5a.75.75 0 101.06-1.06l-1.745-1.745a10.029 10.029 0 003.3-4.38 1.651 1.651 0 000-1.185A10.004 10.004 0 009.999 3a9.956 9.956 0 00-4.744 1.194L3.28 2.22zM7.752 6.69l1.092 1.092a2.5 2.5 0 013.374 3.373l1.092 1.092a4 4 0 00-5.558-5.558z" clipRule="evenodd" />
                            <path d="M10.748 13.93l2.523 2.523A9.987 9.987 0 0110 17c-4.257 0-7.855-2.66-9.336-6.41a1.651 1.651 0 010-1.186A10.007 10.007 0 014.09 5.12L6.06 7.09a4 4 0 004.688 4.688l.75.75.25.25z" />
                          </svg>
                        ) : (
                          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-5 h-5">
                            <path d="M10 12.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5z" />
                            <path fillRule="evenodd" d="M.664 10.59a1.651 1.651 0 010-1.186A10.004 10.004 0 0110 3c4.257 0 7.893 2.66 9.336 6.41.147.381.146.804 0 1.186A10.004 10.004 0 0110 17c-4.257 0-7.893-2.66-9.336-6.41zM14 10a4 4 0 11-8 0 4 4 0 018 0z" clipRule="evenodd" />
                          </svg>
                        )}
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Auth Header</label>
                <input
                  type="text"
                  value={authHeader}
                  onChange={e => setAuthHeader(e.target.value)}
                  placeholder="Authorization"
                  className="w-full px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
                />
                <p className="mt-1 text-xs text-slate-400">Header name for the API key. Default: Authorization (Bearer)</p>
              </div>
            </>
          )}

          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} disabled={isSubmitting} className="flex-1 px-4 py-2.5 text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl font-medium transition-colors cursor-pointer disabled:opacity-50">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="flex-1 px-4 py-2.5 bg-indigo-600 text-white rounded-xl font-medium hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-50 flex items-center justify-center gap-2">
              {isSubmitting ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Saving...
                </>
              ) : 'Save Changes'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// --- MCP Server Card ---
function MCPServerCard({ server, onRemove, onToggle, onRetry, onUpdate, onRefresh }: {
  server: MCPServerConfig;
  onRemove: (id: string) => void;
  onToggle: (id: string, enabled: boolean) => void;
  onRetry: (id: string) => void;
  onUpdate: (id: string, data: { name?: string; endpoint?: string; description?: string; api_key?: string; auth_header?: string; clear_api_key?: boolean }) => Promise<void>;
  onRefresh: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [tools, setTools] = useState<{ name: string; description: string }[] | null>(null);
  const [toolsMessage, setToolsMessage] = useState('');
  const [loadingTools, setLoadingTools] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [toggling, setToggling] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [editing, setEditing] = useState(false);
  const [connectingOAuth, setConnectingOAuth] = useState(false);
  const [showOAuthCredentials, setShowOAuthCredentials] = useState(false);
  const [oauthClientId, setOauthClientId] = useState('');
  const [oauthClientSecret, setOauthClientSecret] = useState('');
  const [oauthDiscovery, setOauthDiscovery] = useState<OAuthDiscoveryResponse | null>(null);

  const isEnabled = server.status === 'active';
  const isDisabled = server.status === 'disabled';
  const isError = server.status === 'error';

  const fetchTools = async () => {
    setLoadingTools(true);
    setToolsMessage('');
    try {
      const res = await api.getMCPServerTools(server.id);
      setTools(res.tools);
      if (res.message) setToolsMessage(res.message);
    } catch {
      setTools([]);
      setToolsMessage('Failed to connect');
    } finally {
      setLoadingTools(false);
    }
  };

  const handleExpand = async () => {
    const next = !expanded;
    setExpanded(next);
    if (next && tools === null && isEnabled) {
      await fetchTools();
    }
  };

  const handleRemove = async () => {
    setRemoving(true);
    try { await onRemove(server.id); } finally { setRemoving(false); }
  };

  const handleToggle = async () => {
    setToggling(true);
    try { await onToggle(server.id, !isEnabled && !isDisabled ? true : isDisabled); } finally { setToggling(false); }
  };

  const handleRetry = async () => {
    setRetrying(true);
    try { await onRetry(server.id); } finally { setRetrying(false); }
  };

  const startOAuthPopup = async () => {
    try {
      const resp = await api.initiateMCPOAuth(server.id);
      const popup = window.open(resp.authorization_url, 'mcp-oauth', 'width=600,height=700');
      const handler = (event: MessageEvent) => {
        if (event.data?.type === 'mcp-oauth-complete') {
          window.removeEventListener('message', handler);
        if (event.origin !== window.location.origin) return;          setConnectingOAuth(false);
          setShowOAuthCredentials(false);
          onRefresh();
        }
      };
      window.addEventListener('message', handler);
      popup?.focus();
    } catch {
      setConnectingOAuth(false);
    }
  };

  const handleOAuthConnect = async () => {
    setConnectingOAuth(true);
    try {
      // First try discovery to ensure endpoints are configured
      const disc = await api.discoverMCPOAuth(server.id);
      setOauthDiscovery(disc);

      if (disc.needs_client_credentials) {
        // Need client credentials — show inline form
        setShowOAuthCredentials(true);
        setConnectingOAuth(false);
        return;
      }

      // Proceed directly to authorization
      await startOAuthPopup();
    } catch {
      setConnectingOAuth(false);
    }
  };

  const [oauthScopes, setOauthScopes] = useState('');
  const [oauthAuthUrl, setOauthAuthUrl] = useState('');

  const handleOAuthCredentialSubmit = async () => {
    if (!oauthClientId.trim()) return;
    setConnectingOAuth(true);
    try {
      await api.updateMCPServerOAuthCredentials(server.id, {
        client_id: oauthClientId,
        client_secret: oauthClientSecret || undefined,
        scopes: oauthScopes || undefined,
        authorization_url: oauthAuthUrl || undefined,
      });
      await startOAuthPopup();
    } catch {
      setConnectingOAuth(false);
    }
  };

  const statusColor = isEnabled
    ? 'bg-emerald-100 text-emerald-700'
    : isError
      ? 'bg-red-100 text-red-700'
      : isDisabled
        ? 'bg-slate-100 text-slate-400'
        : 'bg-slate-100 text-slate-600';

  return (
    <>
      <div className={`border rounded-xl overflow-hidden transition-colors ${isDisabled ? 'border-slate-150 opacity-60' : 'border-slate-200 hover:border-slate-300'}`}>
        <div className="px-4 py-3 flex items-center gap-3 cursor-pointer" onClick={handleExpand}>
          <ChevronIcon open={expanded} />
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className={`font-medium truncate ${isDisabled ? 'text-slate-400' : 'text-slate-900'}`}>{server.name}</span>
              <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${statusColor}`}>{server.status}</span>
              {server.has_api_key && (
                <span className="px-2 py-0.5 rounded-full text-xs font-medium bg-amber-50 text-amber-600">
                  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="currentColor" className="w-3 h-3 inline -mt-0.5 mr-0.5"><path fillRule="evenodd" d="M8 1a3.5 3.5 0 00-3.5 3.5V7A1.5 1.5 0 003 8.5v5A1.5 1.5 0 004.5 15h7a1.5 1.5 0 001.5-1.5v-5A1.5 1.5 0 0011.5 7V4.5A3.5 3.5 0 008 1zm2 6V4.5a2 2 0 10-4 0V7h4z" clipRule="evenodd" /></svg>
                  {server.auth_header && server.auth_header.toLowerCase() !== 'authorization' ? server.auth_header : 'API Key'}
                </span>
              )}
              {server.has_oauth && (
                <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                  server.oauth_connected ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'
                }`}>
                  {server.oauth_connected ? 'OAuth Connected' : 'OAuth Not Connected'}
                </span>
              )}
            </div>
            {server.description && (
              <p className="text-sm text-slate-500 truncate mt-0.5">{server.description}</p>
            )}
            {server.endpoint && (
              <p className="text-xs text-slate-400 truncate mt-0.5 font-mono">{server.endpoint}</p>
            )}
          </div>
          <div className="flex items-center gap-1 shrink-0" onClick={e => e.stopPropagation()}>
            {server.has_oauth && !server.oauth_connected && (
              <button
                onClick={handleOAuthConnect}
                disabled={connectingOAuth}
                title="Connect OAuth"
                className="px-2.5 py-1.5 text-xs font-medium text-indigo-600 bg-indigo-50 hover:bg-indigo-100 rounded-lg transition-colors cursor-pointer disabled:opacity-50"
              >
                {connectingOAuth ? (
                  <div className="w-3.5 h-3.5 border-2 border-indigo-400 border-t-transparent rounded-full animate-spin" />
                ) : 'Connect'}
              </button>
            )}
            <button
              onClick={handleToggle}
              disabled={toggling}
              title={isEnabled ? 'Disable' : 'Enable'}
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors cursor-pointer disabled:opacity-50 ${
                isEnabled ? 'bg-indigo-600' : 'bg-slate-200'
              }`}
            >
              <span className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform shadow-sm ${
                isEnabled ? 'translate-x-6' : 'translate-x-1'
              }`} />
            </button>
            {isError && (
              <button onClick={handleRetry} disabled={retrying} title="Retry" className="p-2 text-slate-400 hover:text-amber-600 hover:bg-amber-50 rounded-lg transition-colors cursor-pointer disabled:opacity-50">
                {retrying ? <div className="w-4 h-4 border-2 border-slate-300 border-t-transparent rounded-full animate-spin" /> : <RefreshIcon />}
              </button>
            )}
            <button onClick={() => setEditing(true)} title="Edit" className="p-2 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors cursor-pointer">
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-4 h-4"><path d="M2.695 14.763l-1.262 3.154a.5.5 0 00.65.65l3.155-1.262a4 4 0 001.343-.885L17.5 5.5a2.121 2.121 0 00-3-3L3.58 13.42a4 4 0 00-.885 1.343z" /></svg>
            </button>
            <button onClick={handleRemove} disabled={removing} title="Remove" className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors cursor-pointer disabled:opacity-50">
              {removing ? <div className="w-4 h-4 border-2 border-slate-300 border-t-transparent rounded-full animate-spin" /> : <TrashIcon />}
            </button>
          </div>
        </div>
        {/* Inline OAuth credential form (shown when discovery needs credentials) */}
        {showOAuthCredentials && (
          <div className="px-4 py-3 border-t border-amber-100 bg-amber-50/50">
            <p className="text-sm text-amber-700 mb-3">
              This server requires a pre-registered OAuth app. Provide your Client ID and Secret
              {oauthDiscovery?.authorization_endpoint && (
                <span> from <code className="text-xs bg-amber-100 px-1 rounded">{new URL(oauthDiscovery.authorization_endpoint).origin}</code></span>
              )}
              .
              {oauthDiscovery?.scopes && (
                <span> Required scope: <code className="text-xs bg-amber-100 px-1 rounded">{oauthDiscovery.scopes}</code></span>
              )}
            </p>
            <div className="space-y-2">
              <input
                type="text"
                value={oauthClientId}
                onChange={e => setOauthClientId(e.target.value)}
                placeholder="Client ID"
                className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
                autoFocus
              />
              <input
                type="password"
                value={oauthClientSecret}
                onChange={e => setOauthClientSecret(e.target.value)}
                placeholder="Client Secret (optional)"
                className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
              />
              <details className="group">
                <summary className="text-xs text-slate-400 cursor-pointer hover:text-slate-600">Advanced overrides</summary>
                <div className="mt-2 space-y-2">
                  <input
                    type="text"
                    value={oauthScopes}
                    onChange={e => setOauthScopes(e.target.value)}
                    placeholder={`Scopes${oauthDiscovery?.scopes ? ` (discovered: ${oauthDiscovery.scopes})` : ''}`}
                    className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
                  />
                  <input
                    type="url"
                    value={oauthAuthUrl}
                    onChange={e => setOauthAuthUrl(e.target.value)}
                    placeholder={`Authorization URL${oauthDiscovery?.authorization_endpoint ? ' (discovered)' : ''}`}
                    className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
                  />
                </div>
              </details>
              <div className="flex gap-2">
                <button
                  onClick={() => { setShowOAuthCredentials(false); setOauthClientId(''); setOauthClientSecret(''); setOauthScopes(''); setOauthAuthUrl(''); }}
                  className="px-3 py-1.5 text-sm text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  onClick={handleOAuthCredentialSubmit}
                  disabled={connectingOAuth || !oauthClientId.trim()}
                  className="px-3 py-1.5 text-sm text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-50 flex items-center gap-1.5"
                >
                  {connectingOAuth ? (
                    <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  ) : null}
                  Connect
                </button>
              </div>
            </div>
          </div>
        )}
        {expanded && (
          <div className="px-4 pb-3 border-t border-slate-100">
            <div className="pt-3">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-medium text-slate-500 uppercase tracking-wide">Tools</span>
                {isEnabled && !loadingTools && (
                  <button onClick={fetchTools} title="Refresh tools" className="flex items-center gap-1 text-xs text-slate-400 hover:text-indigo-600 transition-colors cursor-pointer">
                    <RefreshIcon />
                    <span>Refresh</span>
                  </button>
                )}
              </div>
              {isDisabled ? (
                <p className="text-sm text-slate-400 py-1">Server is disabled</p>
              ) : loadingTools ? (
                <div className="flex items-center gap-2 py-2 text-sm text-slate-400">
                  <div className="w-3.5 h-3.5 border-2 border-slate-300 border-t-transparent rounded-full animate-spin" />
                  Loading tools...
                </div>
              ) : tools && tools.length > 0 ? (
                <div className="space-y-1.5">
                  {tools.map(t => (
                    <div key={t.name} className="flex items-start gap-2 py-1">
                      <code className="text-xs font-mono bg-slate-100 text-indigo-600 px-1.5 py-0.5 rounded shrink-0">{t.name}</code>
                      {t.description && <span className="text-xs text-slate-500">{t.description}</span>}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="py-1">
                  <p className="text-sm text-slate-400">
                    {isEnabled ? 'No tools discovered' : 'Enable the server to discover tools'}
                  </p>
                  {toolsMessage && <p className="text-xs text-slate-400 mt-1">{toolsMessage}</p>}
                </div>
              )}
            </div>
            {server.last_connected_at && (
              <div className="mt-3 pt-2 border-t border-slate-100 text-xs text-slate-400">
                Last connected: {new Date(server.last_connected_at).toLocaleString()}
              </div>
            )}
          </div>
        )}
      </div>
      {editing && (
        <EditMCPServerModal
          server={server}
          onClose={() => setEditing(false)}
          onSave={async (data) => { await onUpdate(server.id, data); setEditing(false); }}
          onRefresh={onRefresh}
        />
      )}
    </>
  );
}

// --- MCP Servers Tab Content ---
function MCPServersTab() {
  const [servers, setServers] = useState<MCPServerConfig[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const [error, setError] = useState('');

  const fetchServers = useCallback(async () => {
    try {
      const data = await api.getMCPServers();
      setServers(data);
      setError('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load servers');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchServers();
  }, [fetchServers]);

  const handleAdd = async (form: AddServerForm): Promise<MCPServerConfig> => {
    const result = await api.addMCPServer({
      name: form.name,
      endpoint: form.endpoint,
      description: form.description || undefined,
      auth_type: form.auth_type,
      api_key: form.api_key || undefined,
      auth_header: form.auth_header || undefined,
      client_id: form.client_id || undefined,
      client_secret: form.client_secret || undefined,
      authorization_url: form.authorization_url || undefined,
      token_url: form.token_url || undefined,
      scopes: form.scopes || undefined,
    });
    await fetchServers();
    return result;
  };

  const handleRemove = async (id: string) => {
    await api.removeMCPServer(id);
    setServers(prev => prev.filter(s => s.id !== id));
  };

  const handleToggle = async (id: string, enable: boolean) => {
    const updated = enable
      ? await api.enableMCPServer(id)
      : await api.disableMCPServer(id);
    setServers(prev => prev.map(s => s.id === id ? { ...s, status: updated.status } : s));
  };

  const handleRetry = async (id: string) => {
    const updated = await api.retryMCPServer(id);
    setServers(prev => prev.map(s => s.id === id ? { ...s, status: updated.status } : s));
  };

  const handleUpdate = async (id: string, data: { name?: string; endpoint?: string; description?: string; api_key?: string; auth_header?: string; clear_api_key?: boolean }) => {
    await api.updateMCPServer(id, data);
    await fetchServers();
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <>
      {error && (
        <div className="mb-4 px-4 py-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{error}</div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-indigo-100 rounded-xl text-indigo-600">
              <PlugIcon />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-slate-900">MCP Servers</h2>
              <p className="text-sm text-slate-500">Manage external tool connections via Model Context Protocol</p>
            </div>
          </div>
          <button
            onClick={() => setShowAddModal(true)}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 transition-colors cursor-pointer"
          >
            <PlusIcon />
            Add Server
          </button>
        </div>

        <div className="p-4">
          {servers.length === 0 ? (
            <div className="text-center py-12">
              <div className="w-12 h-12 mx-auto mb-3 bg-slate-100 rounded-xl flex items-center justify-center text-slate-400">
                <PlugIcon />
              </div>
              <p className="text-slate-600 font-medium mb-1">No MCP servers configured</p>
              <p className="text-sm text-slate-400 mb-4">Add an MCP server to extend your agent's capabilities</p>
              <button
                onClick={() => setShowAddModal(true)}
                className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 transition-colors cursor-pointer"
              >
                <PlusIcon />
                Add Your First Server
              </button>
            </div>
          ) : (
            <div className="space-y-2">
              {servers.map(s => (
                <MCPServerCard key={s.id} server={s} onRemove={handleRemove} onToggle={handleToggle} onRetry={handleRetry} onUpdate={handleUpdate} onRefresh={fetchServers} />
              ))}
            </div>
          )}
        </div>
      </div>

      <AddMCPServerModal isOpen={showAddModal} onClose={() => setShowAddModal(false)} onAdd={handleAdd} />
    </>
  );
}

// --- Install Skill Modal ---
const GitHubIcon2 = () => (
  <svg className="w-5 h-5" viewBox="0 0 24 24" fill="currentColor">
    <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/>
  </svg>
);

const DocumentIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
  </svg>
);

function InstallSkillModal({ isOpen, onClose, onInstall, onInstallFromGithub }: {
  isOpen: boolean;
  onClose: () => void;
  onInstall: (content: string) => Promise<void>;
  onInstallFromGithub: (url: string) => Promise<void>;
}) {
  const [mode, setMode] = useState<'github' | 'paste'>('github');
  const [content, setContent] = useState('');
  const [githubUrl, setGithubUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  if (!isOpen) return null;

  const handleSubmit = async () => {
    setError('');
    setLoading(true);
    try {
      if (mode === 'github') {
        if (!githubUrl.trim()) { setError('GitHub URL is required'); setLoading(false); return; }
        await onInstallFromGithub(githubUrl.trim());
      } else {
        if (!content.trim()) { setError('SKILL.md content is required'); setLoading(false); return; }
        await onInstall(content);
      }
      setContent('');
      setGithubUrl('');
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Installation failed');
    } finally {
      setLoading(false);
    }
  };

  const canSubmit = mode === 'github' ? githubUrl.trim().length > 0 : content.trim().length > 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-white rounded-2xl shadow-2xl w-full max-w-lg animate-slide-up">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
          <h3 className="text-lg font-semibold text-slate-900">Install Agent Skill</h3>
          <button onClick={onClose} className="p-1 text-slate-400 hover:text-slate-600 rounded-lg transition-colors cursor-pointer">
            <CloseIcon />
          </button>
        </div>
        <div className="p-6 space-y-4">
          {/* Mode toggle */}
          <div className="flex gap-1 bg-slate-100 rounded-xl p-1">
            <button
              onClick={() => { setMode('github'); setError(''); }}
              className={`flex items-center justify-center gap-2 flex-1 px-3 py-2 rounded-lg text-sm font-medium transition-colors cursor-pointer ${
                mode === 'github' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <GitHubIcon2 />
              From GitHub
            </button>
            <button
              onClick={() => { setMode('paste'); setError(''); }}
              className={`flex items-center justify-center gap-2 flex-1 px-3 py-2 rounded-lg text-sm font-medium transition-colors cursor-pointer ${
                mode === 'paste' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <DocumentIcon />
              Paste SKILL.md
            </button>
          </div>

          {error && (
            <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{error}</div>
          )}

          {mode === 'github' ? (
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1.5">GitHub Repository URL</label>
              <input
                type="url"
                value={githubUrl}
                onChange={e => setGithubUrl(e.target.value)}
                placeholder="https://github.com/owner/repo/tree/main/path/to/skill"
                className="w-full px-4 py-3 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              />
              <p className="mt-2 text-xs text-slate-400">
                Point to a directory containing SKILL.md. Supports repo root or subdirectory paths.
              </p>
              <div className="mt-3 px-3 py-2.5 bg-slate-50 rounded-lg text-xs text-slate-500 space-y-1">
                <p className="font-medium text-slate-600">Supported URL formats:</p>
                <p className="font-mono">github.com/owner/repo</p>
                <p className="font-mono">github.com/owner/repo/tree/main/skills/my-skill</p>
              </div>
            </div>
          ) : (
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1.5">SKILL.md Content</label>
              <textarea
                value={content}
                onChange={e => setContent(e.target.value)}
                rows={12}
                placeholder={"---\nname: my-skill\ndescription: A custom skill\n---\n\n# My Skill\n\nInstructions here..."}
                className="w-full px-4 py-3 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent resize-none font-mono"
              />
              <p className="mt-1 text-xs text-slate-400">Must include YAML frontmatter with name and description fields</p>
            </div>
          )}
        </div>
        <div className="flex justify-end gap-3 px-6 py-4 border-t border-slate-100">
          <button onClick={onClose} disabled={loading} className="px-4 py-2.5 text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl text-sm font-medium transition-colors cursor-pointer">Cancel</button>
          <button onClick={handleSubmit} disabled={loading || !canSubmit} className="px-4 py-2.5 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 transition-colors disabled:opacity-50 flex items-center gap-2 cursor-pointer">
            {loading ? (
              <>
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                {mode === 'github' ? 'Importing...' : 'Installing...'}
              </>
            ) : (
              <>
                <PlusIcon />
                Install
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

// --- Skill Card ---
function SkillCard({ skill, onToggle, onUninstall, isAdmin }: {
  skill: AgentSkill;
  onToggle: (name: string, enabled: boolean) => Promise<void>;
  onUninstall: (name: string) => Promise<void>;
  isAdmin: boolean;
}) {
  const [toggling, setToggling] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const isPreset = skill.source === 'preset';

  const handleToggle = async () => {
    setToggling(true);
    try {
      await onToggle(skill.name, !skill.is_enabled);
    } catch {
      // error handled by parent
    } finally {
      setToggling(false);
    }
  };

  const handleRemove = async () => {
    setRemoving(true);
    try {
      await onUninstall(skill.name);
    } catch {
      // error handled by parent
    } finally {
      setRemoving(false);
      setConfirmRemove(false);
    }
  };

  return (
    <div className={`flex items-start gap-4 p-4 rounded-xl border transition-colors ${skill.is_enabled ? 'border-slate-100 hover:border-slate-200' : 'border-slate-100 bg-slate-50 opacity-75'}`}>
      <div className={`p-2 rounded-xl ${isPreset ? 'bg-amber-100 text-amber-600' : 'bg-indigo-100 text-indigo-600'}`}>
        <SkillIcon />
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1">
          <h3 className="font-medium text-slate-900 truncate">{skill.name}</h3>
          <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${isPreset ? 'bg-amber-100 text-amber-700' : 'bg-indigo-100 text-indigo-700'}`}>
            {isPreset ? 'Preset' : 'Custom'}
          </span>
        </div>
        <p className="text-sm text-slate-500 mb-2">{skill.description}</p>
        <div className="flex items-center gap-3 text-xs text-slate-400">
          {skill.has_references && <span>References</span>}
          {skill.has_templates && <span>Templates</span>}
          {skill.has_scripts && <span>Scripts</span>}
        </div>
      </div>
      <div className="flex-shrink-0 flex items-center gap-2">
        {/* Enable/disable toggle */}
        <button
          onClick={handleToggle}
          disabled={toggling}
          className="relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-none cursor-pointer disabled:opacity-50"
          style={{ backgroundColor: skill.is_enabled ? '#4f46e5' : '#cbd5e1' }}
          title={skill.is_enabled ? 'Disable skill' : 'Enable skill'}
        >
          <span
            className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${skill.is_enabled ? 'translate-x-6' : 'translate-x-1'}`}
          />
        </button>
        {/* Admin-only uninstall for custom skills */}
        {isAdmin && !isPreset && (
          <>
            {confirmRemove ? (
              <div className="flex items-center gap-2">
                <button onClick={handleRemove} disabled={removing} className="px-3 py-1.5 bg-red-600 text-white rounded-lg text-xs font-medium hover:bg-red-700 transition-colors disabled:opacity-50 cursor-pointer">
                  {removing ? 'Removing...' : 'Confirm'}
                </button>
                <button onClick={() => setConfirmRemove(false)} disabled={removing} className="px-3 py-1.5 bg-slate-100 text-slate-600 rounded-lg text-xs font-medium hover:bg-slate-200 transition-colors cursor-pointer">
                  Cancel
                </button>
              </div>
            ) : (
              <button onClick={() => setConfirmRemove(true)} className="p-2 text-slate-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors cursor-pointer" title="Uninstall skill">
                <TrashIcon />
              </button>
            )}
          </>
        )}
      </div>
    </div>
  );
}

// --- Skills Tab ---
function SkillsTab() {
  const { user } = useAuth();
  const [skills, setSkills] = useState<AgentSkill[]>([]);
  const [loading, setLoading] = useState(true);
  const [showInstallModal, setShowInstallModal] = useState(false);
  const [error, setError] = useState('');

  const isAdmin = user?.role === 'admin' || user?.role === 'super_admin';

  const fetchSkills = useCallback(async () => {
    try {
      const data = await api.getSkills();
      setSkills(data);
      setError('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load skills');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSkills();
  }, [fetchSkills]);

  const handleToggle = async (name: string, enabled: boolean) => {
    try {
      if (enabled) {
        await api.enableSkill(name);
      } else {
        await api.disableSkill(name);
      }
      setSkills(prev => prev.map(s => s.name === name ? { ...s, is_enabled: enabled } : s));
      setError('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update skill');
    }
  };

  const handleInstall = async (content: string) => {
    const result = await api.installSkill({ skill_md_content: content });
    if (!result.success) {
      throw new Error(result.error || 'Installation failed');
    }
    await fetchSkills();
  };

  const handleInstallFromGithub = async (url: string) => {
    const result = await api.installSkillFromGithub(url);
    if (!result.success) {
      throw new Error(result.error || 'GitHub import failed');
    }
    await fetchSkills();
  };

  const handleUninstall = async (name: string) => {
    await api.uninstallSkill(name);
    setSkills(prev => prev.filter(s => s.name !== name));
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  const presetSkills = skills.filter(s => s.source === 'preset');
  const customSkills = skills.filter(s => s.source === 'custom');

  return (
    <>
      {error && (
        <div className="mb-4 px-4 py-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{error}</div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-amber-100 rounded-xl text-amber-600">
              <SkillIcon />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Agent Skills</h2>
              <p className="text-sm text-slate-500">Toggle skills on or off to customize your agent</p>
            </div>
          </div>
          {isAdmin && (
            <button
              onClick={() => setShowInstallModal(true)}
              className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 transition-colors cursor-pointer"
            >
              <PlusIcon />
              Install Skill
            </button>
          )}
        </div>

        <div className="p-4">
          {skills.length === 0 ? (
            <div className="text-center py-12">
              <div className="w-12 h-12 mx-auto mb-3 bg-slate-100 rounded-xl flex items-center justify-center text-slate-400">
                <SkillIcon />
              </div>
              <p className="text-slate-600 font-medium mb-1">No skills available</p>
              <p className="text-sm text-slate-400">
                {isAdmin ? 'Install skills to give your agent domain expertise' : 'No skills have been installed by an administrator yet'}
              </p>
              {isAdmin && (
                <button
                  onClick={() => setShowInstallModal(true)}
                  className="mt-4 inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 transition-colors cursor-pointer"
                >
                  <PlusIcon />
                  Install Your First Skill
                </button>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              {presetSkills.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2 px-1">Preset Skills ({presetSkills.length})</h3>
                  <div className="space-y-2">
                    {presetSkills.map(s => (
                      <SkillCard key={s.name} skill={s} onToggle={handleToggle} onUninstall={handleUninstall} isAdmin={isAdmin} />
                    ))}
                  </div>
                </div>
              )}
              {customSkills.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2 px-1">Custom Skills ({customSkills.length})</h3>
                  <div className="space-y-2">
                    {customSkills.map(s => (
                      <SkillCard key={s.name} skill={s} onToggle={handleToggle} onUninstall={handleUninstall} isAdmin={isAdmin} />
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {isAdmin && (
        <InstallSkillModal isOpen={showInstallModal} onClose={() => setShowInstallModal(false)} onInstall={handleInstall} onInstallFromGithub={handleInstallFromGithub} />
      )}
    </>
  );
}

// --- Tab definitions ---
type SettingsTab = 'account' | 'mcp' | 'skills';

const TABS: { id: SettingsTab; label: string; icon: () => React.ReactNode }[] = [
  { id: 'account', label: 'Account', icon: () => <UserIcon /> },
  { id: 'mcp', label: 'MCP Servers', icon: () => <PlugIcon /> },
  { id: 'skills', label: 'Skills', icon: () => <SkillIcon /> },
];

// --- Main Settings Component ---
export function Settings() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const [showSignOutModal, setShowSignOutModal] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [activeTab, setActiveTab] = useState<SettingsTab>('account');

  const handleSignOut = async () => {
    setIsLoggingOut(true);
    try {
      await logout();
      navigate('/login');
    } catch (error) {
      console.error('Failed to sign out:', error);
    } finally {
      setIsLoggingOut(false);
      setShowSignOutModal(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white">
      <div className="px-4 sm:px-6 lg:px-8 py-8">
        <div className="max-w-2xl mx-auto">
          {/* Header */}
          <div className="mb-6 animate-fade-in">
            <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-2">Settings</h1>
            <p className="text-slate-600">Manage your account and preferences</p>
          </div>

          {/* Tab Navigation */}
          <div className="flex gap-1 mb-6 bg-slate-100 rounded-xl p-1 animate-fade-in" style={{ animationDelay: '0.05s' }}>
            {TABS.map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 flex-1 px-4 py-2.5 rounded-lg text-sm font-medium transition-colors cursor-pointer ${
                  activeTab === tab.id
                    ? 'bg-white text-slate-900 shadow-sm'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                <span className="w-5 h-5">{tab.icon()}</span>
                {tab.label}
              </button>
            ))}
          </div>

          {/* Tab Content */}
          {activeTab === 'account' && (
            <>
              {/* Account Section */}
              <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden mb-6 animate-fade-in" style={{ animationDelay: '0.1s' }}>
                <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-3">
                  <div className="p-2 bg-indigo-100 rounded-xl text-indigo-600">
                    <UserIcon />
                  </div>
                  <h2 className="text-lg font-semibold text-slate-900">Account</h2>
                </div>
                <div className="p-6">
                  {user ? (
                    <div className="flex items-start gap-5">
                      {user.picture ? (
                        <img src={user.picture} alt={user.name} className="w-20 h-20 rounded-2xl shadow-lg" />
                      ) : (
                        <div className="w-20 h-20 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-2xl flex items-center justify-center shadow-lg">
                          <span className="text-2xl font-bold text-white">{user.name?.charAt(0).toUpperCase()}</span>
                        </div>
                      )}
                      <div className="flex-1 min-w-0">
                        <h3 className="text-xl font-semibold text-slate-900 mb-1">{user.name}</h3>
                        <p className="text-slate-600 mb-4">{user.email}</p>
                        <AuthProviderBadge provider={getAuthProvider(user.id)} />
                      </div>
                    </div>
                  ) : (
                    <div className="text-center py-8 text-slate-500">No account information available</div>
                  )}
                </div>
              </div>

              {/* Security Section */}
              <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden mb-6 animate-fade-in" style={{ animationDelay: '0.2s' }}>
                <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-3">
                  <div className="p-2 bg-emerald-100 rounded-xl text-emerald-600">
                    <ShieldIcon />
                  </div>
                  <h2 className="text-lg font-semibold text-slate-900">Security</h2>
                </div>
                <div className="p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-medium text-slate-900">Two-Factor Authentication</p>
                      <p className="text-sm text-slate-500">Managed through your Google account</p>
                    </div>
                    <span className="px-3 py-1.5 bg-emerald-100 text-emerald-700 rounded-full text-sm font-medium">Active</span>
                  </div>
                </div>
              </div>

              {/* About Section */}
              <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden mb-6 animate-fade-in" style={{ animationDelay: '0.3s' }}>
                <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-3">
                  <div className="p-2 bg-purple-100 rounded-xl text-purple-600">
                    <SparkleIcon />
                  </div>
                  <h2 className="text-lg font-semibold text-slate-900">About Zmead</h2>
                </div>
                <div className="p-6 space-y-4">
                  <div className="flex items-center justify-between py-2">
                    <span className="text-slate-600">Version</span>
                    <span className="text-slate-900 font-medium">1.0.0</span>
                  </div>
                  <div className="flex items-center justify-between py-2 border-t border-slate-100">
                    <span className="text-slate-600">Powered by</span>
                    <span className="text-slate-900 font-medium">Amazon Bedrock AgentCore</span>
                  </div>
                  <div className="flex items-center justify-between py-2 border-t border-slate-100">
                    <span className="text-slate-600">AI Model</span>
                    <span className="text-slate-900 font-medium">Claude Sonnet 4.5</span>
                  </div>
                </div>
              </div>

              {/* Sign Out Section */}
              <div className="bg-white rounded-2xl border border-red-200 overflow-hidden animate-fade-in" style={{ animationDelay: '0.4s' }}>
                <div className="p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="font-semibold text-slate-900">Sign Out</h3>
                      <p className="text-sm text-slate-500">Sign out of your Zmead account</p>
                    </div>
                    <button onClick={() => setShowSignOutModal(true)} className="flex items-center gap-2 px-5 py-2.5 text-red-600 hover:bg-red-50 rounded-xl transition-colors font-medium cursor-pointer">
                      <LogoutIcon />
                      Sign Out
                    </button>
                  </div>
                </div>
              </div>
            </>
          )}

          {activeTab === 'mcp' && <MCPServersTab />}

          {activeTab === 'skills' && <SkillsTab />}
        </div>
      </div>

      <SignOutModal isOpen={showSignOutModal} onClose={() => setShowSignOutModal(false)} onConfirm={handleSignOut} isLoading={isLoggingOut} />
    </div>
  );
}
