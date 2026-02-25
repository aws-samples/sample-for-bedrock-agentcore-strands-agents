import { useState, useEffect, useCallback, memo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Message, DeliverableFile, StreamEvent } from '../types';
import api from '../services/api';
import { ExecutionProgress } from './ExecutionProgress';
import { AgentCoreLiveViewer } from './AgentCoreLiveViewer';
import { DrawioViewer as DrawioViewerComponent } from './DrawioViewer';
import { printMarkdownAsPdf } from '../utils/printMarkdown';

/** Sanitize URLs to prevent javascript: XSS */
function sanitizeUrl(url: string | undefined): string | undefined {
  if (!url) return url;
  const trimmed = url.trim().toLowerCase();
  if (trimmed.startsWith('javascript:') || trimmed.startsWith('data:')) return undefined;
  return url;
}

interface ChatMessageProps {
  message: Message;
  files?: DeliverableFile[];
  isStreaming?: boolean;
  // For streaming messages, pass current events
  streamingEvents?: StreamEvent[];
  isTaskRunning?: boolean;
  // Whether to show execution progress inside the message
  showExecutionProgress?: boolean;
  // Browser session info for embedding inside the message bubble
  browserSession?: {
    isActive: boolean;
    dcvStreamUrl: string | null;
    liveViewUrl: string | null;
    viewerUrl: string | null;
    screenshot: string | null;
    mode: 'agentcore' | 'fallback';
    actions: Array<{
      action: 'navigate' | 'click' | 'fill' | 'screenshot';
      url?: string;
      selector?: string;
      value?: string;
      status: 'started' | 'completed' | 'error' | 'running';
      error?: string;
      title?: string;
      timestamp: string;
    }>;
    error?: { type: string; message: string; fallback?: string } | null;
  };
  // Reasoning output for agent
  reasoning?: string[];
}

// Hook to resolve S3 URLs to presigned URLs
// Returns undefined while loading to prevent premature rendering with private URLs
function usePresignedUrl(url: string | undefined): { resolvedUrl: string | undefined; isLoading: boolean; hasError: boolean } {
  const [resolvedUrl, setResolvedUrl] = useState<string | undefined>(undefined);
  const [isLoading, setIsLoading] = useState(false);
  const [hasError, setHasError] = useState(false);
  
  const needsPresigning = url && (
    (url.includes('.s3.') && url.includes('amazonaws.com')) ||
    (url.includes('.s3-') && url.includes('amazonaws.com'))
  );
  useEffect(() => {
    // If not an S3 URL, use it directly
    if (!url) {
      setResolvedUrl(undefined);
      setIsLoading(false);
      return;
    }
    
    if (!needsPresigning) {
      console.log('[usePresignedUrl] Not an S3 URL, using directly:', url.slice(0, 80));
      setResolvedUrl(url);
      setIsLoading(false);
      return;
    }
    
    // For S3 URLs, we need to get presigned URL first
    let cancelled = false;
    setIsLoading(true);
    setHasError(false);
    setResolvedUrl(undefined); // Don't use private URL while loading
    
    console.log('[usePresignedUrl] Resolving S3 URL:', url.slice(0, 80));
    api.resolveS3Url(url)
      .then((resolved) => { 
        if (!cancelled) {
          console.log('[usePresignedUrl] Resolved to:', resolved.slice(0, 80));
          setResolvedUrl(resolved);
          setIsLoading(false);
        }
      })
      .catch((err) => { 
        if (!cancelled) {
          console.warn('[usePresignedUrl] Failed to get presigned URL:', err.message);
          setHasError(true);
          setIsLoading(false);
          // Don't set resolvedUrl to private URL - it won't work anyway
        }
      });
    
    return () => { cancelled = true; };
  }, [url, needsPresigning]);

  return { resolvedUrl, isLoading, hasError };
}

// Icons
const DownloadIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
  </svg>
);

const ExternalLinkIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
  </svg>
);

const CopyIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
  </svg>
);

const CheckIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
  </svg>
);

// Modern Avatar components
function UserAvatar() {
  return (
    <div className="w-8 h-8 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center shadow-md">
      <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
      </svg>
    </div>
  );
}

function AssistantAvatar() {
  return (
    <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center shadow-md ring-2 ring-white overflow-hidden">
      <img 
        src="/logo.png" 
        alt="Zmead AI" 
        className="w-6 h-6 object-contain"
      />
    </div>
  );
}

// Typing indicator
function TypingIndicator() {
  return (
    <div className="typing-indicator">
      <span></span>
      <span></span>
      <span></span>
    </div>
  );
}

// Uploaded file preview component
function UploadedFilePreview({ file }: { file: { id: string; filename: string; content_type: string; size: number; url: string } }) {
  const { resolvedUrl, isLoading, hasError } = usePresignedUrl(file.url);
  const isImage = file.content_type.startsWith('image/');
  const isVideo = file.content_type.startsWith('video/');

  if (isImage) {
    return (
      <div className="mt-2 rounded-xl overflow-hidden border border-white/20 max-w-xs shadow-lg">
        {isLoading ? (
          <div className="w-48 h-36 bg-white/10 flex items-center justify-center">
            <div className="w-6 h-6 border-2 border-white/50 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : hasError ? (
          <div className="w-48 h-36 bg-white/10 flex items-center justify-center text-white/60 text-sm">
            Image unavailable
          </div>
        ) : resolvedUrl ? (
          <img src={resolvedUrl} alt={file.filename} className="w-full h-auto max-h-48 object-cover" />
        ) : null}
        <div className="flex items-center justify-between p-2 bg-white/10 backdrop-blur-sm">
          <span className="text-xs text-white/80 truncate">{file.filename}</span>
        </div>
      </div>
    );
  }

  if (isVideo) {
    return (
      <div className="mt-2 rounded-xl overflow-hidden border border-white/20 max-w-sm shadow-lg">
        {isLoading ? (
          <div className="w-80 h-48 bg-white/10 flex items-center justify-center">
            <div className="w-6 h-6 border-2 border-white/50 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : hasError ? (
          <div className="w-80 h-48 bg-white/10 flex items-center justify-center text-white/60 text-sm">
            Video unavailable
          </div>
        ) : resolvedUrl ? (
          <video src={resolvedUrl} controls className="w-full h-auto max-h-48 bg-black" />
        ) : null}
        <div className="flex items-center justify-between p-2 bg-white/10 backdrop-blur-sm">
          <span className="text-xs text-white/80 truncate">{file.filename}</span>
        </div>
      </div>
    );
  }

  return (
    <div className="mt-2 flex items-center gap-2 p-3 rounded-xl border border-white/20 bg-white/10 backdrop-blur-sm max-w-xs">
      <svg className="w-6 h-6 text-white/80 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
      <div className="flex-1 min-w-0">
        <p className="text-xs font-medium text-white truncate">{file.filename}</p>
        <p className="text-xs text-white/60">{(file.size / 1024).toFixed(1)} KB</p>
      </div>
    </div>
  );
}

// Image preview component with stable dimensions
function ImagePreview({ file }: { file: DeliverableFile }) {
  const { resolvedUrl, isLoading, hasError } = usePresignedUrl(file.url);
  const [imageLoaded, setImageLoaded] = useState(false);

  return (
    <div 
      className="rounded-xl overflow-hidden border border-slate-200 max-w-md shadow-sm hover:shadow-md transition-shadow"
      style={{ contain: 'layout style', minHeight: 200 }}
    >
      <div className="relative" style={{ minHeight: 180 }}>
        {(isLoading || !imageLoaded) && !hasError && (
          <div className="absolute inset-0 bg-slate-100 flex items-center justify-center">
            <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
          </div>
        )}
        {hasError ? (
          <div className="h-48 bg-slate-100 flex items-center justify-center text-slate-500">
            <div className="text-center">
              <svg className="w-8 h-8 mx-auto mb-2 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
              <span className="text-sm">Image unavailable</span>
            </div>
          </div>
        ) : resolvedUrl ? (
          <img 
            src={resolvedUrl} 
            alt={file.name} 
            className={`w-full h-auto max-h-80 object-contain bg-slate-50 transition-opacity duration-200 ${imageLoaded ? 'opacity-100' : 'opacity-0'}`}
            onLoad={() => setImageLoaded(true)}
          />
        ) : null}
      </div>
      <div className="flex items-center justify-between p-3 bg-slate-50 border-t border-slate-100">
        <span className="text-sm text-slate-600 truncate font-medium">{file.name}</span>
        {resolvedUrl && !hasError && (
          <a
            href={sanitizeUrl(resolvedUrl)}
            download={file.name}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm text-indigo-600 hover:text-indigo-700 hover:bg-indigo-50 rounded-lg transition-colors font-medium"
          >
            <DownloadIcon />
            Download
          </a>
        )}
      </div>
    </div>
  );
}

// Markdown image component with stable dimensions to prevent layout shift
// Using span with display:block to avoid <p> cannot contain <div> error
function MarkdownImage({ src, alt }: { src?: string; alt?: string }) {
  const { resolvedUrl, isLoading: isPresigning, hasError: presignError } = usePresignedUrl(src);
  const [imageLoading, setImageLoading] = useState(true);
  const [imageError, setImageError] = useState(false);
  const [dimensions, setDimensions] = useState({ width: 256, height: 192 }); // Default placeholder size

  if (!src) return null;

  const isLoading = isPresigning || (resolvedUrl && imageLoading && !imageError);
  const hasError = presignError || imageError;

  const handleLoad = (e: React.SyntheticEvent<HTMLImageElement>) => {
    const img = e.currentTarget;
    // Calculate constrained dimensions while maintaining aspect ratio
    const maxWidth = 384; // max-w-md
    const maxHeight = 384;
    let width = img.naturalWidth;
    let height = img.naturalHeight;
    
    if (width > maxWidth) {
      height = (height * maxWidth) / width;
      width = maxWidth;
    }
    if (height > maxHeight) {
      width = (width * maxHeight) / height;
      height = maxHeight;
    }
    
    setDimensions({ width: Math.round(width), height: Math.round(height) });
    setImageLoading(false);
  };

  return (
    <span 
      className="my-3 rounded-xl overflow-hidden border border-slate-200 inline-block shadow-sm"
      style={{ 
        display: 'inline-block',
        width: dimensions.width,
        height: dimensions.height + 40, // Add space for footer
        contain: 'layout',
        position: 'relative',
      }}
    >
      {isLoading && !hasError && (
        <span 
          className="bg-slate-100 flex items-center justify-center"
          style={{ display: 'flex', width: '100%', height: dimensions.height }}
        >
          <span className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" style={{ display: 'block' }} />
        </span>
      )}
      {hasError && (
        <span 
          className="bg-slate-100 flex items-center justify-center text-slate-500"
          style={{ display: 'flex', width: '100%', height: dimensions.height }}
        >
          <span className="text-center p-4" style={{ display: 'block' }}>
            <svg className="w-8 h-8 mx-auto mb-2 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
            </svg>
            <span className="text-sm">Image unavailable</span>
          </span>
        </span>
      )}
      {/* Only render img tag when we have a presigned URL */}
      {resolvedUrl && !presignError && (
        <img
          src={resolvedUrl}
          alt={alt || 'Generated image'}
          className={`w-full h-auto object-contain bg-slate-50 ${imageLoading || imageError ? 'opacity-0' : 'opacity-100'}`}
          style={{ transition: 'opacity 0.2s ease-in-out', maxHeight: dimensions.height }}
          onLoad={handleLoad}
          onError={() => { setImageLoading(false); setImageError(true); }}
        />
      )}
      {!isLoading && !hasError && resolvedUrl && (
        <span className="flex items-center justify-between p-2 bg-slate-50 border-t border-slate-100" style={{ display: 'flex' }}>
          <span className="text-sm text-slate-600 truncate">{alt || 'Image'}</span>
          <a
            href={sanitizeUrl(resolvedUrl)}
            download={alt || 'image'}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 px-2 py-1 text-sm text-indigo-600 hover:text-indigo-700 hover:bg-indigo-50 rounded transition-colors"
          >
            <DownloadIcon />
          </a>
        </span>
      )}
    </span>
  );
}

// Markdown video component - using span to avoid <p> cannot contain <div> error
function MarkdownVideo({ src, title }: { src?: string; title?: string }) {
  const { resolvedUrl, isLoading: isPresigning, hasError: presignError } = usePresignedUrl(src);
  const [videoLoading, setVideoLoading] = useState(true);
  const [videoError, setVideoError] = useState(false);

  if (!src) return null;

  const isLoading = isPresigning || (resolvedUrl && videoLoading && !videoError);
  const hasError = presignError || videoError;

  return (
    <span className="my-3 rounded-xl overflow-hidden border border-slate-200 max-w-lg shadow-sm" style={{ display: 'inline-block' }}>
      {isLoading && !hasError && (
        <span className="w-80 h-48 bg-slate-100 flex items-center justify-center" style={{ display: 'flex' }}>
          <span className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" style={{ display: 'block' }} />
        </span>
      )}
      {hasError && (
        <span className="w-80 h-48 bg-slate-100 flex items-center justify-center text-slate-500" style={{ display: 'flex' }}>
          <span>Video unavailable</span>
        </span>
      )}
      {/* Only render video tag when we have a presigned URL */}
      {resolvedUrl && !presignError && (
        <video
          src={resolvedUrl}
          controls
          className={`w-full h-auto max-h-80 bg-black ${videoLoading || videoError ? 'hidden' : ''}`}
          onLoadedData={() => setVideoLoading(false)}
          onError={() => { setVideoLoading(false); setVideoError(true); }}
        />
      )}
      {!isLoading && !hasError && resolvedUrl && (
        <span className="flex items-center justify-between p-2 bg-slate-50 border-t border-slate-100" style={{ display: 'flex' }}>
          <span className="text-sm text-slate-600 truncate">{title || 'Video'}</span>
          <a
            href={sanitizeUrl(resolvedUrl)}
            download={title || 'video'}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 px-2 py-1 text-sm text-indigo-600 hover:text-indigo-700 hover:bg-indigo-50 rounded transition-colors"
          >
            <DownloadIcon />
          </a>
        </span>
      )}
    </span>
  );
}

function isVideoUrl(url: string): boolean {
  if (!url) return false;
  const videoExtensions = ['.mp4', '.webm', '.ogg', '.mov', '.avi'];
  const lowerUrl = url.toLowerCase();
  return videoExtensions.some(ext => lowerUrl.includes(ext)) || 
         lowerUrl.includes('video-outputs') ||
         lowerUrl.includes('/video/');
}

function SmartLink({ href, children }: { href?: string; children: React.ReactNode }) {
  const { resolvedUrl } = usePresignedUrl(href);
  
  if (href && isVideoUrl(href)) {
    return <MarkdownVideo src={href} title={typeof children === 'string' ? children : 'Video'} />;
  }
  
  const isS3Url = href && (href.includes('.s3.') || href.includes('.s3-')) && href.includes('amazonaws.com');
  
  if (isS3Url) {
    const lowerHref = href.toLowerCase();
    if (lowerHref.includes('.png') || lowerHref.includes('.jpg') || lowerHref.includes('.jpeg') || lowerHref.includes('.gif') || lowerHref.includes('.webp')) {
      return <MarkdownImage src={href} alt={typeof children === 'string' ? children : 'Image'} />;
    }
    // For other S3 files, show link only when presigned URL is ready
    if (!resolvedUrl) {
      return <span className="text-slate-400">Loading link...</span>;
    }
    return (
      <a href={sanitizeUrl(resolvedUrl)} target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:text-indigo-700 underline decoration-indigo-300 hover:decoration-indigo-500 transition-colors">
        {children}
      </a>
    );
  }
  
  return (
    <a href={sanitizeUrl(href)} target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:text-indigo-700 underline decoration-indigo-300 hover:decoration-indigo-500 transition-colors">
      {children}
    </a>
  );
}

// Video player component with stable dimensions
function VideoPlayer({ file }: { file: DeliverableFile }) {
  const { resolvedUrl, isLoading, hasError } = usePresignedUrl(file.url);
  const [videoLoaded, setVideoLoaded] = useState(false);

  return (
    <div 
      className="rounded-xl overflow-hidden border border-slate-200 max-w-lg shadow-sm"
      style={{ contain: 'layout style', minHeight: 200 }}
    >
      <div className="relative" style={{ minHeight: 180 }}>
        {(isLoading || !videoLoaded) && !hasError && (
          <div className="absolute inset-0 bg-slate-100 flex items-center justify-center">
            <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
          </div>
        )}
        {hasError ? (
          <div className="h-48 bg-slate-100 flex items-center justify-center text-slate-500">
            Video unavailable
          </div>
        ) : resolvedUrl ? (
          <video 
            src={resolvedUrl} 
            controls 
            className={`w-full h-auto max-h-80 bg-black transition-opacity duration-200 ${videoLoaded ? 'opacity-100' : 'opacity-0'}`}
            onLoadedData={() => setVideoLoaded(true)}
          />
        ) : null}
      </div>
      <div className="flex items-center justify-between p-3 bg-slate-50 border-t border-slate-100">
        <span className="text-sm text-slate-600 truncate font-medium">{file.name}</span>
        {resolvedUrl && !hasError && (
          <a
            href={sanitizeUrl(resolvedUrl)}
            download={file.name}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm text-indigo-600 hover:text-indigo-700 hover:bg-indigo-50 rounded-lg transition-colors font-medium"
          >
            <DownloadIcon />
            Download
          </a>
        )}
      </div>
    </div>
  );
}

// Document preview component
function DocumentPreview({ file }: { file: DeliverableFile }) {
  const { resolvedUrl, isLoading, hasError } = usePresignedUrl(file.url);
  const isPdf = file.name.endsWith('.pdf');
  const isMarkdown = /\.(md|txt)$/i.test(file.name);
  const [showPreview, setShowPreview] = useState(false);
  const [previewContent, setPreviewContent] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  const handleExportPdf = async () => {
    if (!resolvedUrl) return;
    try {
      const response = await fetch(resolvedUrl);
      if (!response.ok) throw new Error('Failed to fetch document');
      const content = await response.text();
      printMarkdownAsPdf(content, file.name);
    } catch (err) {
      console.error('PDF export failed:', err);
    }
  };

  const handlePreview = useCallback(async () => {
    if (!resolvedUrl) return;
    setShowPreview(true);
    if (previewContent) return; // Already loaded
    setPreviewLoading(true);
    try {
      console.log('[DocumentPreview] Fetching content from:', resolvedUrl.slice(0, 100));
      const response = await fetch(resolvedUrl);
      if (!response.ok) throw new Error(`Failed to fetch: ${response.status}`);
      const text = await response.text();
      console.log('[DocumentPreview] Got content, length:', text.length);
      setPreviewContent(text);
    } catch (err) {
      console.error('[DocumentPreview] Fetch error:', err);
      setPreviewContent(null);
    } finally {
      setPreviewLoading(false);
    }
  }, [resolvedUrl, previewContent]);

  return (
    <>
      <div
        onClick={isMarkdown && resolvedUrl ? handlePreview : undefined}
        className={`mt-3 flex items-center gap-3 p-4 rounded-xl border border-slate-200 bg-slate-50 max-w-sm hover:border-slate-300 transition-colors ${isMarkdown && resolvedUrl ? 'cursor-pointer' : ''}`}
      >
        <div className={`p-2 rounded-lg ${isPdf ? 'bg-red-100' : 'bg-blue-100'}`}>
          <svg className={`w-8 h-8 ${isPdf ? 'text-red-600' : 'text-blue-600'}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
          </svg>
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-medium text-slate-900 truncate">{file.name}</p>
          <p className="text-xs text-slate-500">{file.size ? `${(file.size / 1024).toFixed(1)} KB` : 'Document'}</p>
        </div>
        {isLoading ? (
          <div className="w-10 h-10 flex items-center justify-center">
            <div className="w-5 h-5 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : hasError ? (
          <span className="text-xs text-slate-400">Unavailable</span>
        ) : resolvedUrl ? (
          <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
            {isMarkdown && (
              <button
                onClick={handleExportPdf}
                className="flex items-center gap-1 px-2.5 py-2 text-sm text-white bg-red-600 hover:bg-red-700 rounded-lg transition-colors font-medium shadow-sm cursor-pointer"
                title="Export as PDF"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 13h2m-2 3h4" />
                </svg>
              </button>
            )}
            <a
              href={sanitizeUrl(resolvedUrl)}
              download={file.name}
              className="flex items-center gap-1.5 px-3 py-2 text-sm text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg transition-colors font-medium shadow-sm"
            >
              <DownloadIcon />
            </a>
          </div>
        ) : null}
      </div>

      {/* Markdown preview modal */}
      {showPreview && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-slate-900/80 backdrop-blur-sm" onClick={() => setShowPreview(false)} />
          <div className="relative bg-white rounded-2xl shadow-2xl max-w-4xl w-full max-h-[90vh] overflow-hidden animate-slide-up">
            <div className="flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-10 h-10 rounded-xl bg-blue-100 flex items-center justify-center flex-shrink-0">
                  <svg className="w-5 h-5 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
                  </svg>
                </div>
                <div className="min-w-0">
                  <h3 className="font-semibold text-slate-900 truncate">{file.name}</h3>
                  <p className="text-sm text-slate-500">{file.size ? `${(file.size / 1024).toFixed(1)} KB` : 'Document'}</p>
                </div>
              </div>
              <button onClick={() => setShowPreview(false)} className="p-2 hover:bg-slate-200 rounded-xl transition-colors cursor-pointer">
                <svg className="w-5 h-5 text-slate-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div className="p-6 overflow-auto max-h-[calc(90vh-140px)] bg-white">
              {previewLoading ? (
                <div className="flex items-center justify-center py-16">
                  <div className="w-10 h-10 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
                </div>
              ) : previewContent ? (
                <div className="prose prose-slate max-w-none">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{previewContent}</ReactMarkdown>
                </div>
              ) : (
                <p className="text-center text-slate-500 py-8">Failed to load preview</p>
              )}
            </div>
            <div className="flex items-center justify-end gap-3 p-4 border-t border-slate-200 bg-slate-50">
              <button onClick={() => setShowPreview(false)} className="px-4 py-2 text-slate-600 hover:bg-slate-200 rounded-xl font-medium transition-colors cursor-pointer">
                Close
              </button>
              <button
                onClick={handleExportPdf}
                className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-xl hover:bg-red-700 font-medium transition-colors cursor-pointer"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
                </svg>
                Export PDF
              </button>
              {resolvedUrl && (
                <a
                  href={sanitizeUrl(resolvedUrl)}
                  download={file.name}
                  className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 font-medium transition-colors cursor-pointer"
                >
                  <DownloadIcon /> Download
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

// Web page link component
function WebPageLink({ file }: { file: DeliverableFile }) {
  const { resolvedUrl, isLoading, hasError } = usePresignedUrl(file.url);

  return (
    <div className="mt-3 flex items-center gap-3 p-4 rounded-xl border border-emerald-200 bg-gradient-to-r from-emerald-50 to-teal-50 max-w-md hover:border-emerald-300 transition-colors">
      <div className="p-2 bg-emerald-100 rounded-lg">
        <svg className="w-6 h-6 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
        </svg>
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-slate-900">{file.name || 'Deployed Web Page'}</p>
        <p className="text-xs text-emerald-600">Click to open</p>
      </div>
      {isLoading ? (
        <div className="w-20 h-10 flex items-center justify-center">
          <div className="w-5 h-5 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
        </div>
      ) : hasError ? (
        <span className="text-xs text-slate-400">Unavailable</span>
      ) : resolvedUrl ? (
        <a
          href={sanitizeUrl(resolvedUrl)}
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-1.5 px-4 py-2 text-sm text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg transition-colors font-medium shadow-sm"
        >
          <ExternalLinkIcon />
          Open
        </a>
      ) : null}
    </div>
  );
}

// Draw.io diagram preview — fetches XML from S3 and renders inline
function DrawioPreview({ file }: { file: DeliverableFile }) {
  const { resolvedUrl, isLoading: urlLoading, hasError: urlError } = usePresignedUrl(file.url);
  const [xmlContent, setXmlContent] = useState<string | null>(null);
  const [fetchError, setFetchError] = useState(false);
  const [isFetching, setIsFetching] = useState(false);

  useEffect(() => {
    if (!resolvedUrl) return;
    let cancelled = false;
    setIsFetching(true);
    (async () => {
      try {
        console.log('[DrawioPreview] Fetching XML from:', resolvedUrl.slice(0, 100));
        const res = await fetch(resolvedUrl);
        if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
        const text = await res.text();
        console.log('[DrawioPreview] Got XML content, length:', text.length);
        if (!cancelled) {
          setXmlContent(text);
          setIsFetching(false);
        }
      } catch (err) {
        console.error('[DrawioPreview] Fetch error:', err);
        if (!cancelled) {
          setFetchError(true);
          setIsFetching(false);
        }
      }
    })();
    return () => { cancelled = true; };
  }, [resolvedUrl]);

  if (urlLoading || isFetching) {
    return (
      <div className="mt-3 flex items-center justify-center p-8 rounded-xl border border-slate-200 bg-slate-50 max-w-2xl">
        <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (urlError || fetchError || !xmlContent) {
    // Fallback to regular document preview
    return <DocumentPreview file={file} />;
  }

  const diagramName = file.name.replace(/\.drawio$/i, '');
  return <DrawioViewerComponent xmlContent={xmlContent} name={diagramName} height={400} s3Url={file.url} />;
}

// File renderer
function FileRenderer({ file }: { file: DeliverableFile }) {
  // Detect drawio files for visual rendering
  if (file.name.toLowerCase().endsWith('.drawio')) {
    return <DrawioPreview file={file} />;
  }
  switch (file.type) {
    case 'image': return <ImagePreview file={file} />;
    case 'video': return <VideoPlayer file={file} />;
    case 'webpage': return <WebPageLink file={file} />;
    default: return <DocumentPreview file={file} />;
  }
}

// Code block with copy button
function CodeBlock({ children, className }: { children: React.ReactNode; className?: string }) {
  const [copied, setCopied] = useState(false);
  const code = String(children).replace(/\n$/, '');

  const handleCopy = async () => {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="relative group">
      <pre className={`p-4 rounded-xl bg-slate-900 text-slate-100 overflow-x-auto text-sm ${className || ''}`}>
        <code>{children}</code>
      </pre>
      <button
        onClick={handleCopy}
        className="absolute top-2 right-2 p-2 rounded-lg bg-slate-700 hover:bg-slate-600 text-slate-300 opacity-0 group-hover:opacity-100 transition-all"
      >
        {copied ? <CheckIcon /> : <CopyIcon />}
      </button>
    </div>
  );
}

// Memoized Markdown content component to prevent unnecessary re-renders
const MemoizedMarkdownContent = memo(function MemoizedMarkdownContent({ 
  content, 
  isUser 
}: { 
  content: string; 
  isUser: boolean;
}) {
  return (
    <div className={`px-4 py-3 prose prose-sm max-w-none break-words ${isUser ? 'prose-invert' : 'prose-slate'}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          img: ({ src, alt }) => <MarkdownImage src={src} alt={alt} />,
          a: ({ href, children }) => <SmartLink href={href}>{children}</SmartLink>,
          code: ({ className, children, ...props }) => {
            const isInline = !className;
            if (isInline) {
              return (
                <code className={`px-1.5 py-0.5 rounded-md text-sm ${isUser ? 'bg-white/20' : 'bg-slate-100 text-slate-800'}`} {...props}>
                  {children}
                </code>
              );
            }
            return <code className={className} {...props}>{children}</code>;
          },
          pre: ({ children }) => {
            if (isUser) {
              return <pre className="p-3 rounded-lg bg-white/10 overflow-x-auto">{children}</pre>;
            }
            const codeElement = children as React.ReactElement<{ children?: React.ReactNode }>;
            return <CodeBlock>{codeElement?.props?.children}</CodeBlock>;
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
});

// Embedded browser preview component for inside message bubble
interface EmbeddedBrowserPreviewProps {
  presignedUrl: string | null | undefined;
  viewerUrl: string | null | undefined;
  screenshot: string | null | undefined;
  actions: Array<{
    action: 'navigate' | 'click' | 'fill' | 'screenshot';
    url?: string;
    selector?: string;
    status: 'started' | 'completed' | 'error' | 'running';
    title?: string;
    timestamp: string;
  }>;
  isActive: boolean;
  mode: 'agentcore' | 'fallback';
  error?: { type: string; message: string; fallback?: string } | null;
}

function EmbeddedBrowserPreview({ presignedUrl, viewerUrl, screenshot, actions, isActive, mode, error }: EmbeddedBrowserPreviewProps) {
  const [isExpanded, setIsExpanded] = useState(false);
  const latestAction = actions[actions.length - 1];
  
  return (
    <div className="rounded-lg border border-slate-200 overflow-hidden bg-white">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 bg-slate-50 border-b border-slate-200">
        <div className="flex items-center gap-2">
          <div className={`w-2 h-2 rounded-full ${isActive ? 'bg-emerald-500 animate-pulse' : 'bg-slate-300'}`} />
          <span className="text-xs font-medium text-slate-600">
            Browser Session {mode === 'fallback' ? '(Fallback)' : ''}
          </span>
        </div>
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="text-xs text-indigo-600 hover:text-indigo-700 font-medium"
        >
          {isExpanded ? 'Collapse' : 'Expand'}
        </button>
      </div>

      {/* Error display */}
      {error && (
        <div className="px-3 py-2 bg-red-50 border-b border-red-100">
          <p className="text-xs text-red-600">{error.message}</p>
        </div>
      )}

      {/* Current action */}
      {latestAction && (
        <div className="px-3 py-2 bg-slate-50/50 border-b border-slate-100">
          <div className="flex items-center gap-2">
            {latestAction.status === 'started' && (
              <div className="w-3 h-3 border border-indigo-500 border-t-transparent rounded-full animate-spin" />
            )}
            {latestAction.status === 'completed' && (
              <svg className="w-3 h-3 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            )}
            {latestAction.status === 'error' && (
              <svg className="w-3 h-3 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            )}
            <span className="text-xs text-slate-600 capitalize">{latestAction.action}</span>
            {latestAction.url && (
              <span className="text-xs text-slate-400 truncate max-w-[200px]">{latestAction.url}</span>
            )}
          </div>
        </div>
      )}

      {/* Browser live view - keep mounted to preserve DCV connection, hide with CSS when collapsed */}
      {(presignedUrl || viewerUrl) && (
        <div
          className="relative"
          style={{
            height: isExpanded ? 400 : 0,
            overflow: 'hidden',
            display: isExpanded ? 'block' : 'none'
          }}
        >
          {presignedUrl && !viewerUrl ? (
            /* Use direct WebSocket for AgentCore streaming */
            <AgentCoreLiveViewer
              presignedUrl={presignedUrl}
              onConnected={() => console.log('AgentCore WebSocket connected')}
              onDisconnected={() => console.log('AgentCore WebSocket disconnected')}
              onError={(error) => console.error('AgentCore WebSocket error:', error)}
            />
          ) : viewerUrl ? (
            /* Use iframe for viewer server (legacy) */
            <iframe
              src={viewerUrl}
              className="w-full h-full border-0"
              title="Browser Session"
              sandbox="allow-scripts allow-same-origin"
            />
          ) : screenshot ? (
            /* Show screenshot when no live view available */
            <img
              src={`data:image/png;base64,${screenshot}`}
              alt="Browser screenshot"
              className="w-full h-full object-contain"
            />
          ) : null}
        </div>
      )}

      {/* Collapsed preview with screenshot thumbnail */}
      {!isExpanded && (
        <div className="px-3 py-3 text-center">
          {screenshot && (
            <img
              src={`data:image/png;base64,${screenshot}`}
              alt="Browser screenshot"
              className="w-full max-h-32 object-contain rounded mb-2"
            />
          )}
          <p className="text-xs text-slate-500">
            {actions.length} action{actions.length !== 1 ? 's' : ''} performed
          </p>
          {latestAction?.title && (
            <p className="text-xs text-slate-400 truncate mt-1">{latestAction.title}</p>
          )}
        </div>
      )}
    </div>
  );
}

export const ChatMessage = memo(function ChatMessage({ 
  message, 
  files = [], 
  isStreaming = false,
  streamingEvents,
  isTaskRunning = false,
  showExecutionProgress = false,
  browserSession,
  reasoning,
}: ChatMessageProps) {
  const isUser = message.role === 'user';
  const [copied, setCopied] = useState(false);

  const handleCopyMessage = async () => {
    if (message.content) {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };
  
  // Determine which events to show - streaming events take priority, then historical execution_data
  const executionEvents = streamingEvents || message.execution_data?.events || [];
  const hasExecutionData = executionEvents.length > 0;
  const shouldShowProgress = !isUser && (showExecutionProgress || hasExecutionData);
  const hasContent = message.content || (isStreaming && !message.content);
  const hasFiles = files.length > 0;
  const hasBrowserSession = browserSession?.isActive && (browserSession.dcvStreamUrl || browserSession.liveViewUrl || browserSession.viewerUrl);
  const hasReasoning = reasoning && reasoning.length > 0;

  return (
    <div className={`flex gap-3 animate-fade-in ${isUser ? 'justify-end' : 'justify-start'}`}>
      {/* Avatar */}
      {!isUser && (
        <div className="flex-shrink-0 mt-1">
          <AssistantAvatar />
        </div>
      )}

      {/* Message content */}
      <div className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`} style={{ maxWidth: '85%' }}>
        {/* User uploaded files */}
        {isUser && message.uploadedFiles && message.uploadedFiles.length > 0 && (
          <div className="mb-2 space-y-2">
            {message.uploadedFiles.map((file) => (
              <UploadedFilePreview key={file.id} file={file} />
            ))}
          </div>
        )}

        {/* Message bubble - contains execution progress, browser, reasoning, content, AND attached files */}
        <div 
          className={`message-bubble ${isUser ? 'message-bubble-user' : 'message-bubble-assistant'} ${isStreaming && !isUser ? 'streaming' : ''} ${hasBrowserSession ? 'w-full max-w-2xl' : ''}`}
          style={{ 
            contain: 'layout style',
            // User messages: allow natural width, no forced breaks
            // Assistant messages: minimum width for stability during streaming
            minWidth: isUser ? 'auto' : (isStreaming ? '400px' : '280px'),
            maxWidth: '100%',
          }}
        >
          {/* Execution progress inside the message bubble for assistant messages */}
          {shouldShowProgress && (
            <div className="border-b border-slate-100">
              <ExecutionProgress 
                events={executionEvents} 
                isRunning={isTaskRunning}
                showWhenComplete={true}
                savedDurationMs={message.execution_data?.duration_ms}
              />
            </div>
          )}

          {/* Browser session embedded inside the bubble */}
          {hasBrowserSession && (
            <div className="p-3 border-b border-slate-100">
              <EmbeddedBrowserPreview
                presignedUrl={browserSession.dcvStreamUrl || browserSession.liveViewUrl}
                viewerUrl={browserSession.viewerUrl}
                screenshot={browserSession.screenshot}
                actions={browserSession.actions}
                isActive={browserSession.isActive}
                mode={browserSession.mode}
                error={browserSession.error}
              />
            </div>
          )}

          {/* Agent reasoning */}
          {hasReasoning && (
            <div className="px-4 py-2 border-b border-slate-100 bg-slate-50/50">
              <div className="text-xs text-slate-500 font-medium mb-1">Thinking...</div>
              <div className="text-sm text-slate-600 space-y-1">
                {reasoning.slice(-3).map((r, i) => (
                  <p key={i} className="truncate">{r}</p>
                ))}
              </div>
            </div>
          )}
          
          {isStreaming && !message.content ? (
            <TypingIndicator />
          ) : message.content ? (
            <MemoizedMarkdownContent content={message.content} isUser={isUser} />
          ) : null}

          {/* Attached files - now inside the bubble for unified appearance */}
          {hasFiles && (
            <div className={`px-4 pb-3 space-y-2 ${hasContent ? 'pt-0' : 'pt-3'}`}>
              {files.map((file) => <FileRenderer key={file.id} file={file} />)}
            </div>
          )}
        </div>

        {/* Copy button for assistant messages */}
        {!isUser && message.content && !isStreaming && (
          <div className="flex items-center gap-2 mt-1">
            <button
              onClick={handleCopyMessage}
              className="flex items-center gap-1 px-2 py-1 text-xs text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-md transition-colors"
              title="Copy response"
            >
              {copied ? (
                <>
                  <CheckIcon />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <CopyIcon />
                  <span>Copy</span>
                </>
              )}
            </button>
          </div>
        )}

        {/* Timestamp */}
        <p className={`mt-2 text-xs text-slate-400 ${isUser ? 'text-right' : ''}`}>
          {new Date(message.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
        </p>
      </div>

      {/* Avatar for user (on the right) */}
      {isUser && (
        <div className="flex-shrink-0 mt-1">
          <UserAvatar />
        </div>
      )}
    </div>
  );
});
