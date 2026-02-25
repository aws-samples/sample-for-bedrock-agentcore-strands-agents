import { useEffect, useState } from 'react';
import api from '../services/api';

export default function MCPOAuthCallback() {
  const [status, setStatus] = useState<'loading' | 'success' | 'error'>('loading');
  const [errorMessage, setErrorMessage] = useState('');

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get('code');
    const state = params.get('state');

    if (!code || !state) {
      setStatus('error');
      setErrorMessage('Missing authorization code or state parameter');
      window.opener?.postMessage(
        { type: 'mcp-oauth-complete', success: false, error: 'Missing parameters' },
        window.location.origin
      );
      return;
    }

    api.completeMCPOAuth(code, state)
      .then(() => {
        setStatus('success');
        window.opener?.postMessage(
          { type: 'mcp-oauth-complete', success: true },
          window.location.origin
        );
        setTimeout(() => window.close(), 1000);
      })
      .catch((err) => {
        const msg = err instanceof Error ? err.message : 'OAuth completion failed';
        setStatus('error');
        setErrorMessage(msg);
        window.opener?.postMessage(
          { type: 'mcp-oauth-complete', success: false, error: msg },
          window.location.origin
        );
      });
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center">
      <div className="bg-white rounded-2xl shadow-lg p-8 max-w-sm w-full text-center">
        {status === 'loading' && (
          <>
            <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
            <p className="text-slate-700 font-medium">Completing authorization...</p>
            <p className="text-sm text-slate-400 mt-1">Please wait while we connect your account</p>
          </>
        )}
        {status === 'success' && (
          <>
            <div className="w-12 h-12 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <svg className="w-6 h-6 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <p className="text-slate-900 font-medium">Connected successfully</p>
            <p className="text-sm text-slate-400 mt-1">This window will close automatically</p>
          </>
        )}
        {status === 'error' && (
          <>
            <div className="w-12 h-12 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <svg className="w-6 h-6 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </div>
            <p className="text-slate-900 font-medium">Authorization failed</p>
            <p className="text-sm text-red-500 mt-1">{errorMessage}</p>
            <button
              onClick={() => window.close()}
              className="mt-4 px-4 py-2 bg-slate-100 text-slate-700 rounded-xl text-sm font-medium hover:bg-slate-200 transition-colors cursor-pointer"
            >
              Close Window
            </button>
          </>
        )}
      </div>
    </div>
  );
}
