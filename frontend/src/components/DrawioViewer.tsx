import { useState, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import pako from 'pako';

interface DrawioViewerProps {
  /** The raw draw.io mxGraphModel XML string */
  xmlContent: string;
  /** Display name for the diagram */
  name?: string;
  /** Height of the viewer */
  height?: number;
  /** Original S3 URL — needed for full-screen page navigation */
  s3Url?: string;
}

export function encodeDrawioXml(xml: string): string {
  const utf8Bytes = new TextEncoder().encode(xml);
  const compressed = pako.deflateRaw(utf8Bytes, { level: 9 });
  let binary = '';
  for (let i = 0; i < compressed.length; i++) {
    binary += String.fromCharCode(compressed[i]);
  }
  return encodeURIComponent(btoa(binary));
}

export function DrawioViewer({ xmlContent, name, height = 400, s3Url }: DrawioViewerProps) {
  const navigate = useNavigate();
  const [copied, setCopied] = useState(false);
  const [iframeLoaded, setIframeLoaded] = useState(false);

  const handleCopyXml = useCallback(async () => {
    await navigator.clipboard.writeText(xmlContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }, [xmlContent]);

  const handleDownload = useCallback(() => {
    const blob = new Blob([xmlContent], { type: 'application/xml' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = (name || 'diagram') + '.drawio';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }, [xmlContent, name]);

  const handleOpenFullScreen = useCallback((mode: 'view' | 'edit' = 'view') => {
    if (s3Url) {
      navigate(`/diagram?url=${encodeURIComponent(s3Url)}&name=${encodeURIComponent(name || 'diagram')}&mode=${mode}`);
    } else {
      // Fallback: download + open draw.io
      handleDownload();
      window.open('https://app.diagrams.net/', '_blank');
    }
  }, [s3Url, name, navigate, handleDownload]);

  const viewerSrc = useMemo(() => {
    try {
      const encoded = encodeDrawioXml(xmlContent);
      return `https://viewer.diagrams.net/?tags=%7B%7D&lightbox=1&highlight=0000ff&nav=1&title=${encodeURIComponent(name || 'diagram')}#R${encoded}`;
    } catch (err) {
      console.error('Failed to encode drawio XML:', err);
      return null;
    }
  }, [xmlContent, name]);

  return (
    <div className="mt-3 rounded-xl border border-slate-200 overflow-hidden bg-white max-w-2xl">
      {/* Header toolbar */}
      <div className="flex items-center justify-between px-3 py-2 bg-slate-50 border-b border-slate-200">
        <div className="flex items-center gap-2 min-w-0">
          <svg className="w-5 h-5 text-indigo-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7m0 10a2 2 0 002 2h2a2 2 0 002-2V7a2 2 0 00-2-2h-2a2 2 0 00-2 2" />
          </svg>
          <span className="text-sm font-medium text-slate-700 truncate">
            {name || 'Architecture Diagram'}
          </span>
          <span className="text-xs text-slate-400 flex-shrink-0">.drawio</span>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={handleCopyXml}
            className="p-1.5 text-slate-500 hover:text-slate-700 hover:bg-slate-200 rounded-lg transition-colors cursor-pointer"
            title={copied ? 'Copied!' : 'Copy XML'}
          >
            {copied ? (
              <svg className="w-4 h-4 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            ) : (
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
              </svg>
            )}
          </button>
          <button
            onClick={handleDownload}
            className="p-1.5 text-slate-500 hover:text-slate-700 hover:bg-slate-200 rounded-lg transition-colors cursor-pointer"
            title="Download .drawio"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
          </button>
          <button
            onClick={() => handleOpenFullScreen('edit')}
            className="p-1.5 text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors cursor-pointer"
            title="Open in editor"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
            </svg>
          </button>
          <button
            onClick={() => handleOpenFullScreen('view')}
            className="p-1.5 text-slate-500 hover:text-slate-700 hover:bg-slate-200 rounded-lg transition-colors cursor-pointer"
            title="Full screen"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
            </svg>
          </button>
        </div>
      </div>

      {/* Inline preview area */}
      <div className="relative bg-white" style={{ height }}>
        {!iframeLoaded && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-50 z-10">
            <div className="flex flex-col items-center gap-2">
              <div className="w-8 h-8 border-3 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
              <span className="text-xs text-slate-400">Loading diagram...</span>
            </div>
          </div>
        )}
        {viewerSrc ? (
          <iframe
            src={viewerSrc}
            className="w-full h-full border-0"
            title={name || 'Architecture Diagram'}
            onLoad={() => setIframeLoaded(true)}
          />
        ) : (
          <div className="flex items-center justify-center h-full text-slate-500 text-sm">
            <p>Failed to render diagram. Use the download button to view in draw.io.</p>
          </div>
        )}

        {/* Overlay: click to open full screen */}
        {viewerSrc && iframeLoaded && (
          <button
            onClick={() => handleOpenFullScreen('view')}
            className="absolute bottom-3 right-3 flex items-center gap-1.5 px-3 py-1.5 bg-white/90 backdrop-blur-sm border border-slate-200 rounded-lg text-xs font-medium text-slate-600 hover:text-indigo-600 hover:border-indigo-300 shadow-sm transition-colors cursor-pointer"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
            </svg>
            Full Screen
          </button>
        )}
      </div>
    </div>
  );
}
