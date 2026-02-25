import { useState, useEffect, useRef, useCallback } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import pako from 'pako';
import api from '../services/api';

/**
 * Full-screen diagram viewer/editor page.
 *
 * Accessed via: /diagram?url={s3Url}&name={diagramName}&mode=view|edit
 *
 * - "view" mode: read-only viewer via viewer.diagrams.net
 * - "edit" mode: full draw.io editor via embed.diagrams.net + postMessage API
 */

function encodeDrawioXml(xml: string): string {
  const utf8Bytes = new TextEncoder().encode(xml);
  const compressed = pako.deflateRaw(utf8Bytes, { level: 9 });
  let binary = '';
  for (let i = 0; i < compressed.length; i++) {
    binary += String.fromCharCode(compressed[i]);
  }
  return encodeURIComponent(btoa(binary));
}

export default function DiagramViewerPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const s3Url = searchParams.get('url') || '';
  const diagramName = searchParams.get('name') || 'Architecture Diagram';
  const initialMode = (searchParams.get('mode') || 'view') as 'view' | 'edit';

  const [mode, setMode] = useState<'view' | 'edit'>(initialMode);
  const [xmlContent, setXmlContent] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editorReady, setEditorReady] = useState(false);
  const [copied, setCopied] = useState(false);

  const editorIframeRef = useRef<HTMLIFrameElement>(null);

  // Fetch XML from S3
  useEffect(() => {
    if (!s3Url) {
      setError('No diagram URL provided');
      setLoading(false);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const resolved = await api.resolveS3Url(s3Url);
        const res = await fetch(resolved);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const text = await res.text();
        if (!cancelled) {
          setXmlContent(text);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelled) {
          setError('Failed to load diagram');
          setLoading(false);
        }
      }
    })();
    return () => { cancelled = true; };
  }, [s3Url]);

  // postMessage handler for edit mode (draw.io embed API)
  useEffect(() => {
    if (mode !== 'edit' || !xmlContent) return;

    const handleMessage = (evt: MessageEvent) => {
      if (evt.origin !== 'https://embed.diagrams.net') return;
      let msg: { event?: string; xml?: string };
      try {
        msg = typeof evt.data === 'string' ? JSON.parse(evt.data) : evt.data;
      } catch { return; }

      if (msg.event === 'configure') {
        editorIframeRef.current?.contentWindow?.postMessage(
          JSON.stringify({ action: 'configure', config: {} }),
          window.location.origin
        );
      }

      if (msg.event === 'init') {
        editorIframeRef.current?.contentWindow?.postMessage(
          JSON.stringify({ action: 'load', xml: xmlContent, autosave: 0 }),
          window.location.origin
        );
        setEditorReady(true);
      }

      // User clicked "Save" inside draw.io editor
      if (msg.event === 'save' && msg.xml) {
        setXmlContent(msg.xml);
      }

      // User clicked "Exit" inside draw.io editor
      if (msg.event === 'exit') {
        setMode('view');
      }
    };

    window.addEventListener('message', handleMessage);
    return () => window.removeEventListener('message', handleMessage);
  }, [mode, xmlContent]);

  // Reset editor state when switching to edit mode
  useEffect(() => {
    if (mode === 'edit') setEditorReady(false);
  }, [mode]);

  const viewerSrc = xmlContent
    ? `https://viewer.diagrams.net/?tags=%7B%7D&lightbox=1&highlight=0000ff&nav=1&title=${encodeURIComponent(diagramName)}#R${encodeDrawioXml(xmlContent)}`
    : null;

  const editorSrc = 'https://embed.diagrams.net/?embed=1&proto=json&spin=1&configure=1';

  const handleDownload = useCallback(() => {
    if (!xmlContent) return;
    const blob = new Blob([xmlContent], { type: 'application/xml' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = (diagramName || 'diagram') + '.drawio';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }, [xmlContent, diagramName]);

  const handleCopyXml = useCallback(async () => {
    if (!xmlContent) return;
    await navigator.clipboard.writeText(xmlContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }, [xmlContent]);

  const handleBack = () => navigate(-1);

  if (loading) {
    return (
      <div className="h-screen flex items-center justify-center bg-slate-50">
        <div className="flex flex-col items-center gap-3">
          <div className="w-10 h-10 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
          <span className="text-sm text-slate-500">Loading diagram...</span>
        </div>
      </div>
    );
  }

  if (error || !xmlContent) {
    return (
      <div className="h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <p className="text-slate-600 mb-4">{error || 'No diagram data'}</p>
          <button onClick={handleBack} className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors cursor-pointer">
            Go Back
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="h-screen flex flex-col bg-white">
      {/* Top toolbar */}
      <div className="flex items-center justify-between px-4 py-2 bg-slate-50 border-b border-slate-200 flex-shrink-0">
        {/* Left: back + title */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            onClick={handleBack}
            className="p-1.5 text-slate-500 hover:text-slate-700 hover:bg-slate-200 rounded-lg transition-colors cursor-pointer"
            title="Back"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          <svg className="w-5 h-5 text-indigo-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7m0 10a2 2 0 002 2h2a2 2 0 002-2V7a2 2 0 00-2-2h-2a2 2 0 00-2 2" />
          </svg>
          <span className="text-sm font-medium text-slate-700 truncate">{diagramName}</span>
          <span className="text-xs text-slate-400">.drawio</span>
        </div>

        {/* Center: mode toggle */}
        <div className="flex items-center bg-slate-200 rounded-lg p-0.5">
          <button
            onClick={() => setMode('view')}
            className={`px-3 py-1 text-sm font-medium rounded-md transition-colors cursor-pointer ${
              mode === 'view' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <span className="flex items-center gap-1.5">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
              </svg>
              View
            </span>
          </button>
          <button
            onClick={() => setMode('edit')}
            className={`px-3 py-1 text-sm font-medium rounded-md transition-colors cursor-pointer ${
              mode === 'edit' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <span className="flex items-center gap-1.5">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
              </svg>
              Edit
            </span>
          </button>
        </div>

        {/* Right: actions */}
        <div className="flex items-center gap-1">
          <button
            onClick={handleCopyXml}
            className="p-1.5 text-slate-500 hover:text-slate-700 hover:bg-slate-200 rounded-lg transition-colors cursor-pointer"
            title={copied ? 'Copied!' : 'Copy XML'}
          >
            {copied ? (
              <svg className="w-5 h-5 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            ) : (
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
              </svg>
            )}
          </button>
          <button
            onClick={handleDownload}
            className="p-1.5 text-slate-500 hover:text-slate-700 hover:bg-slate-200 rounded-lg transition-colors cursor-pointer"
            title="Download .drawio"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
          </button>
        </div>
      </div>

      {/* Diagram area — takes all remaining space */}
      <div className="flex-1 relative">
        {mode === 'view' && viewerSrc && (
          <iframe
            src={viewerSrc}
            className="w-full h-full border-0"
            title={diagramName}
          />
        )}

        {mode === 'edit' && (
          <>
            {!editorReady && (
              <div className="absolute inset-0 flex items-center justify-center bg-slate-50 z-10">
                <div className="flex flex-col items-center gap-2">
                  <div className="w-8 h-8 border-3 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
                  <span className="text-xs text-slate-400">Loading editor...</span>
                </div>
              </div>
            )}
            <iframe
              ref={editorIframeRef}
              src={editorSrc}
              className="w-full h-full border-0"
              title={`${diagramName} - Editor`}
              allow="clipboard-read; clipboard-write"
            />
          </>
        )}
      </div>
    </div>
  );
}
