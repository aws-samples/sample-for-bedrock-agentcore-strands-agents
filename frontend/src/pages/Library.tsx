import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import api from '../services/api';
import { DrawioViewer, encodeDrawioXml } from '../components/DrawioViewer';
import { printMarkdownAsPdf } from '../utils/printMarkdown';
import type { Deliverable } from '../types';

// Extended deliverable with resolved URLs
interface ResolvedDeliverable extends Deliverable {
  resolvedUrl?: string;
  resolvedPreviewUrl?: string;
  textSnippet?: string;
  htmlContent?: string;
  drawioContent?: string;
}

const CodeIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
  </svg>
);

const SpreadsheetIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M3 10h18M3 14h18m-9-4v8m-7 0h14a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
  </svg>
);

const PdfIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 13h2m-2 3h4" />
  </svg>
);

const MarkdownIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 6h16M4 12h8m-8 6h16" />
  </svg>
);

// Icons
const ImageIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
  </svg>
);

const VideoIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
  </svg>
);

const DocumentIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
  </svg>
);

const WebIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
  </svg>
);

const DownloadIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
  </svg>
);

const TrashIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
  </svg>
);

const ExternalLinkIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
  </svg>
);

const SearchIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
  </svg>
);

function getTypeIcon(type: Deliverable['type']) {
  switch (type) {
    case 'image': return ImageIcon;
    case 'video': return VideoIcon;
    case 'document': return DocumentIcon;
    case 'webpage': return WebIcon;
    default: return DocumentIcon;
  }
}

// Get icon based on file extension for better preview
function getFileExtensionIcon(filename: string): { Icon: () => React.ReactNode; color: string; bgColor: string; label: string } {
  const ext = filename.toLowerCase().split('.').pop() || '';
  
  // Code files
  if (['js', 'ts', 'jsx', 'tsx', 'py', 'java', 'cpp', 'c', 'go', 'rs', 'rb', 'php', 'swift', 'kt'].includes(ext)) {
    return { Icon: CodeIcon, color: 'text-emerald-600', bgColor: 'bg-emerald-100', label: ext.toUpperCase() };
  }
  
  // Markdown/Text
  if (['md', 'txt', 'rtf'].includes(ext)) {
    return { Icon: MarkdownIcon, color: 'text-slate-600', bgColor: 'bg-slate-100', label: ext.toUpperCase() };
  }
  
  // Spreadsheets
  if (['csv', 'xlsx', 'xls'].includes(ext)) {
    return { Icon: SpreadsheetIcon, color: 'text-green-600', bgColor: 'bg-green-100', label: ext.toUpperCase() };
  }
  
  // PDF
  if (ext === 'pdf') {
    return { Icon: PdfIcon, color: 'text-red-600', bgColor: 'bg-red-100', label: 'PDF' };
  }
  
  // JSON/Config
  if (['json', 'yaml', 'yml', 'xml', 'toml'].includes(ext)) {
    return { Icon: CodeIcon, color: 'text-amber-600', bgColor: 'bg-amber-100', label: ext.toUpperCase() };
  }
  
  // HTML/CSS
  if (['html', 'css', 'scss', 'sass', 'less'].includes(ext)) {
    return { Icon: WebIcon, color: 'text-orange-600', bgColor: 'bg-orange-100', label: ext.toUpperCase() };
  }
  
  // Draw.io diagrams
  if (ext === 'drawio') {
    const DiagramIcon = () => (
      <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7m0 10a2 2 0 002 2h2a2 2 0 002-2V7a2 2 0 00-2-2h-2a2 2 0 00-2 2" />
      </svg>
    );
    return { Icon: DiagramIcon, color: 'text-indigo-600', bgColor: 'bg-indigo-100', label: 'DIAGRAM' };
  }

  // Default document
  return { Icon: DocumentIcon, color: 'text-blue-600', bgColor: 'bg-blue-100', label: ext.toUpperCase() || 'FILE' };
}

function getTypeLabel(type: Deliverable['type']) {
  switch (type) {
    case 'image': return 'Image';
    case 'video': return 'Video';
    case 'document': return 'Document';
    case 'webpage': return 'Web Page';
    default: return 'File';
  }
}

const typeConfig: Record<string, { bg: string; text: string }> = {
  image: { bg: 'bg-purple-100', text: 'text-purple-700' },
  video: { bg: 'bg-red-100', text: 'text-red-700' },
  document: { bg: 'bg-blue-100', text: 'text-blue-700' },
  webpage: { bg: 'bg-emerald-100', text: 'text-emerald-700' },
};

function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

function formatDate(dateString: string): string {
  return new Date(dateString).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

function groupByDate(deliverables: ResolvedDeliverable[]): Map<string, ResolvedDeliverable[]> {
  const groups = new Map<string, ResolvedDeliverable[]>();
  deliverables.forEach(d => {
    const key = new Date(d.created_at).toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(d);
  });
  return groups;
}

const typeFilters = [
  { value: 'all', label: 'All', Icon: null },
  { value: 'image', label: 'Images', Icon: ImageIcon },
  { value: 'video', label: 'Videos', Icon: VideoIcon },
  { value: 'document', label: 'Docs', Icon: DocumentIcon },
  { value: 'webpage', label: 'Web', Icon: WebIcon },
];

function DeleteModal({ isOpen, onClose, onConfirm, name, isDeleting }: { isOpen: boolean; onClose: () => void; onConfirm: () => void; name: string; isDeleting: boolean }) {
  if (!isOpen) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full animate-slide-up">
        <div className="w-12 h-12 mx-auto mb-4 bg-red-100 rounded-xl flex items-center justify-center text-red-600">
          <TrashIcon />
        </div>
        <h3 className="text-lg font-semibold text-slate-900 text-center mb-2">Delete Deliverable</h3>
        <p className="text-slate-600 text-center mb-6">Are you sure you want to delete "<span className="font-medium">{name}</span>"?</p>
        <div className="flex gap-3">
          <button onClick={onClose} disabled={isDeleting} className="flex-1 px-4 py-2.5 text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl font-medium transition-colors disabled:opacity-50">Cancel</button>
          <button onClick={onConfirm} disabled={isDeleting} className="flex-1 px-4 py-2.5 bg-red-600 text-white rounded-xl font-medium hover:bg-red-700 transition-colors disabled:opacity-50">{isDeleting ? 'Deleting...' : 'Delete'}</button>
        </div>
      </div>
    </div>
  );
}

function SaveToKBModal({ deliverable, onClose }: { deliverable: ResolvedDeliverable | null; onClose: (saved?: boolean) => void }) {
  const [title, setTitle] = useState(deliverable?.name || '');
  const [tagInput, setTagInput] = useState('');
  const [tags, setTags] = useState<string[]>([]);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (deliverable) {
      setTitle(deliverable.name);
      setTags([]);
      setTagInput('');
      setError(null);
    }
  }, [deliverable]);

  if (!deliverable) return null;

  const handleAddTag = () => {
    const t = tagInput.trim();
    if (t && !tags.includes(t)) {
      setTags(prev => [...prev, t]);
    }
    setTagInput('');
  };

  const handleRemoveTag = (tag: string) => {
    setTags(prev => prev.filter(t => t !== tag));
  };

  const handleSave = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await api.post('/knowledge/save-deliverable', {
        deliverable_id: deliverable.id,
        title: title.trim() || deliverable.name,
        tags: tags.length > 0 ? tags : undefined,
      });
      onClose(true);
    } catch {
      setError('Failed to save to Knowledge Base. Please try again.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={() => onClose()} />
      <div className="relative bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full animate-slide-up">
        <div className="w-12 h-12 mx-auto mb-4 bg-amber-100 rounded-xl flex items-center justify-center text-amber-600">
          <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" /></svg>
        </div>
        <h3 className="text-lg font-semibold text-slate-900 text-center mb-1">Save to Knowledge Base</h3>
        <p className="text-slate-500 text-center text-sm mb-5">Add this deliverable to your personal knowledge base</p>

        {error && (
          <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm">{error}</div>
        )}

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Title</label>
            <input
              type="text"
              value={title}
              onChange={e => setTitle(e.target.value)}
              className="w-full px-3 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              placeholder="Enter a title..."
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Tags</label>
            <div className="flex flex-wrap gap-1.5 mb-2">
              {tags.map(tag => (
                <span key={tag} className="inline-flex items-center gap-1 text-sm px-2.5 py-1 bg-indigo-50 text-indigo-600 rounded-full">
                  {tag}
                  <button onClick={() => handleRemoveTag(tag)} className="hover:text-red-500 cursor-pointer">&times;</button>
                </span>
              ))}
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={tagInput}
                onChange={e => setTagInput(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); handleAddTag(); } }}
                className="flex-1 px-3 py-2 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                placeholder="Add a tag..."
              />
              <button onClick={handleAddTag} className="px-3 py-2 text-sm text-indigo-600 bg-indigo-50 hover:bg-indigo-100 rounded-xl font-medium transition-colors cursor-pointer">Add</button>
            </div>
          </div>
        </div>

        <div className="flex gap-3 mt-6">
          <button onClick={() => onClose()} disabled={isSaving} className="flex-1 px-4 py-2.5 text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl font-medium transition-colors disabled:opacity-50 cursor-pointer">Cancel</button>
          <button onClick={handleSave} disabled={isSaving} className="flex-1 px-4 py-2.5 bg-indigo-600 text-white rounded-xl font-medium hover:bg-indigo-700 transition-colors disabled:opacity-50 cursor-pointer">{isSaving ? 'Saving...' : 'Save'}</button>
        </div>
      </div>
    </div>
  );
}

function PreviewModal({ deliverable, onClose }: { deliverable: ResolvedDeliverable | null; onClose: () => void }) {
  const [resolvedUrl, setResolvedUrl] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [textContent, setTextContent] = useState<string | null>(null);
  const [textError, setTextError] = useState<string | null>(null);

  // Check if file is a text-based document that can be previewed
  const isTextDocument = (name: string): boolean => {
    const ext = name.toLowerCase().split('.').pop() || '';
    return ['md', 'txt', 'json', 'csv', 'xml', 'html', 'css', 'js', 'py', 'yaml', 'yml', 'drawio'].includes(ext);
  };

  const isMarkdownFile = (name: string): boolean => {
    const ext = name.toLowerCase().split('.').pop() || '';
    return ['md', 'txt'].includes(ext);
  };

  const isDrawioFile = (name: string): boolean => {
    return name.toLowerCase().endsWith('.drawio');
  };

  const isHtmlFile = (name: string): boolean => {
    return name.toLowerCase().endsWith('.html');
  };

  const isOfficeFile = (name: string): boolean => {
    const ext = name.toLowerCase().split('.').pop() || '';
    return ['xlsx', 'xls', 'docx', 'doc', 'pptx', 'ppt', 'pdf'].includes(ext);
  };

  const handleExportPdf = () => {
    if (!deliverable || !textContent) return;
    printMarkdownAsPdf(textContent, deliverable.name);
  };

  useEffect(() => {
    if (!deliverable) {
      setResolvedUrl(null);
      setTextContent(null);
      setTextError(null);
      return;
    }

    // Use already resolved URL if available
    if (deliverable.resolvedUrl) {
      setResolvedUrl(deliverable.resolvedUrl);

      // For webpage with htmlContent already fetched, set textContent
      if (deliverable.type === 'webpage' && deliverable.htmlContent) {
        setTextContent(deliverable.htmlContent);
        return;
      }

      // For drawio files, use already-fetched drawioContent if available
      if (deliverable.type === 'document' && isDrawioFile(deliverable.name) && deliverable.drawioContent) {
        setTextContent(deliverable.drawioContent);
        return;
      }

      // For text documents, fetch content using the already-resolved URL
      if (deliverable.type === 'document' && isTextDocument(deliverable.name)) {
        let cancelled = false;
        setIsLoading(true);
        (async () => {
          try {
            const response = await fetch(deliverable.resolvedUrl!);
            if (response.ok) {
              const text = await response.text();
              if (!cancelled) setTextContent(text);
            } else {
              if (!cancelled) setTextError('Failed to load document content');
            }
          } catch {
            if (!cancelled) setTextError('Failed to load document content');
          } finally {
            if (!cancelled) setIsLoading(false);
          }
        })();
        return () => { cancelled = true; };
      }
      return;
    }

    // Resolve the URL
    const resolveUrl = async () => {
      setIsLoading(true);
      setTextContent(null);
      setTextError(null);
      try {
        const url = await api.resolveS3Url(deliverable.url);
        setResolvedUrl(url);

        // For text documents, fetch the content
        if (deliverable.type === 'document' && isTextDocument(deliverable.name)) {
          try {
            const response = await fetch(url);
            if (response.ok) {
              const text = await response.text();
              setTextContent(text);
            } else {
              setTextError('Failed to load document content');
            }
          } catch (fetchErr) {
            console.error('Failed to fetch document content:', fetchErr);
            setTextError('Failed to load document content');
          }
        }

        // For webpage types, fetch HTML content for iframe preview
        if (deliverable.type === 'webpage') {
          try {
            const response = await fetch(url);
            if (response.ok) {
              const html = await response.text();
              setTextContent(html);
            }
          } catch (fetchErr) {
            console.error('Failed to fetch webpage content:', fetchErr);
          }
        }
      } catch (err) {
        console.error('Failed to resolve URL:', err);
        setResolvedUrl(deliverable.url); // Fallback to original
      } finally {
        setIsLoading(false);
      }
    };

    resolveUrl();
  }, [deliverable]);

  if (!deliverable) return null;

  const canPreviewText = deliverable.type === 'document' && isTextDocument(deliverable.name);
  const TypeIcon = getTypeIcon(deliverable.type);
  const config = typeConfig[deliverable.type] || typeConfig.document;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/80 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-white rounded-2xl shadow-2xl max-w-4xl w-full max-h-[90vh] overflow-hidden animate-slide-up">
        {/* Header with file info */}
        <div className="flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50">
          <div className="flex items-center gap-3 min-w-0">
            <div className={`w-10 h-10 rounded-xl ${config.bg} flex items-center justify-center flex-shrink-0`}>
              <span className={config.text}><TypeIcon /></span>
            </div>
            <div className="min-w-0">
              <h3 className="font-semibold text-slate-900 truncate">{deliverable.name}</h3>
              <p className="text-sm text-slate-500">{formatFileSize(deliverable.size)} • {formatDate(deliverable.created_at)}</p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 hover:bg-slate-200 rounded-xl transition-colors cursor-pointer">
            <svg className="w-5 h-5 text-slate-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        
        {/* Content area with better contrast */}
        <div className="p-6 overflow-auto max-h-[calc(90vh-140px)] bg-white">
          {isLoading ? (
            <div className="flex items-center justify-center py-16">
              <div className="w-10 h-10 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin"></div>
            </div>
          ) : (
            <>
              {deliverable.type === 'image' && resolvedUrl && (
                <div className="flex items-center justify-center bg-slate-100 rounded-xl p-4 min-h-[200px]">
                  <img src={resolvedUrl} alt={deliverable.name} className="max-w-full h-auto max-h-[60vh] rounded-lg shadow-lg" />
                </div>
              )}
              {deliverable.type === 'video' && resolvedUrl && (
                <div className="flex items-center justify-center bg-slate-900 rounded-xl overflow-hidden">
                  <video src={resolvedUrl} controls className="max-w-full h-auto max-h-[60vh]" />
                </div>
              )}
              {deliverable.type === 'webpage' && (
                <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                  <div className="flex items-center justify-between px-4 py-2 bg-slate-50 border-b border-slate-200">
                    <span className="text-sm text-slate-600 font-medium">{deliverable.name}</span>
                    {resolvedUrl && (
                      <a href={resolvedUrl} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-700 cursor-pointer">
                        <ExternalLinkIcon /> Open in new tab
                      </a>
                    )}
                  </div>
                  {textContent ? (
                    <iframe
                      srcDoc={textContent}
                      sandbox="allow-same-origin allow-scripts"
                      className="w-full border-0"
                      style={{ height: '60vh' }}
                      title={deliverable.name}
                    />
                  ) : (
                    <div className="flex items-center justify-center py-16">
                      <div className="w-10 h-10 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin"></div>
                    </div>
                  )}
                </div>
              )}
              {deliverable.type === 'document' && canPreviewText && textContent && isDrawioFile(deliverable.name) && (
                <DrawioViewer
                  xmlContent={textContent}
                  name={deliverable.name.replace(/\.drawio$/i, '')}
                  height={500}
                  s3Url={deliverable.url}
                />
              )}
              {deliverable.type === 'document' && canPreviewText && textContent && !isDrawioFile(deliverable.name) && isMarkdownFile(deliverable.name) && (
                <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                  <div className="flex items-center justify-between px-4 py-2 bg-slate-50 border-b border-slate-200">
                    <span className="text-sm text-slate-600 font-medium">{deliverable.name}</span>
                    <span className="text-xs text-slate-400">{textContent.split('\n').length} lines</span>
                  </div>
                  <div className="p-6 prose prose-slate max-w-none overflow-y-auto max-h-[50vh]">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{textContent}</ReactMarkdown>
                  </div>
                </div>
              )}
              {deliverable.type === 'document' && canPreviewText && textContent && !isDrawioFile(deliverable.name) && !isMarkdownFile(deliverable.name) && isHtmlFile(deliverable.name) && (
                <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                  <div className="flex items-center justify-between px-4 py-2 bg-slate-50 border-b border-slate-200">
                    <span className="text-sm text-slate-600 font-medium">{deliverable.name}</span>
                    <span className="text-xs text-slate-400">HTML Preview</span>
                  </div>
                  <iframe
                    srcDoc={textContent}
                    sandbox="allow-same-origin"
                    className="w-full rounded-b-xl border-0"
                    style={{ height: '50vh' }}
                    title={deliverable.name}
                  />
                </div>
              )}
              {deliverable.type === 'document' && canPreviewText && textContent && !isDrawioFile(deliverable.name) && !isMarkdownFile(deliverable.name) && !isHtmlFile(deliverable.name) && (
                <div className="bg-slate-900 rounded-xl overflow-hidden">
                  <div className="flex items-center justify-between px-4 py-2 bg-slate-800 border-b border-slate-700">
                    <span className="text-sm text-slate-400 font-mono">{deliverable.name}</span>
                    <span className="text-xs text-slate-500">{textContent.split('\n').length} lines</span>
                  </div>
                  <pre className="p-4 text-sm text-slate-100 font-mono leading-relaxed overflow-x-auto max-h-[50vh] overflow-y-auto">
                    {textContent}
                  </pre>
                </div>
              )}
              {deliverable.type === 'document' && canPreviewText && textError && (
                <div className="text-center py-16 bg-red-50 rounded-xl border border-red-200">
                  <div className="w-16 h-16 mx-auto mb-4 bg-red-100 rounded-2xl flex items-center justify-center text-red-500">
                    <DocumentIcon />
                  </div>
                  <p className="text-red-700 font-medium mb-2">{textError}</p>
                  <p className="text-red-500 text-sm">Try downloading the file instead</p>
                </div>
              )}
              {deliverable.type === 'document' && !canPreviewText && isOfficeFile(deliverable.name) && resolvedUrl && (
                <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                  <div className="flex items-center justify-between px-4 py-2 bg-slate-50 border-b border-slate-200">
                    <span className="text-sm text-slate-600 font-medium">{deliverable.name}</span>
                    <span className="text-xs text-slate-400">Office Online Preview</span>
                  </div>
                  <iframe
                    src={`https://view.officeapps.live.com/op/embed.aspx?src=${encodeURIComponent(resolvedUrl)}`}
                    className="w-full border-0"
                    style={{ height: '60vh' }}
                    title={deliverable.name}
                  />
                </div>
              )}
              {deliverable.type === 'document' && !canPreviewText && !isOfficeFile(deliverable.name) && (
                <div className="text-center py-16 bg-slate-50 rounded-xl border-2 border-dashed border-slate-200">
                  <div className="w-16 h-16 mx-auto mb-4 bg-blue-100 rounded-2xl flex items-center justify-center text-blue-600">
                    <DocumentIcon />
                  </div>
                  <p className="text-slate-700 font-medium mb-2">Document Preview</p>
                  <p className="text-slate-500 mb-6 text-sm">This file type cannot be previewed directly</p>
                </div>
              )}
            </>
          )}
        </div>
        
        {/* Footer with actions */}
        <div className="flex items-center justify-end gap-3 p-4 border-t border-slate-200 bg-slate-50">
          <button onClick={onClose} className="px-4 py-2 text-slate-600 hover:bg-slate-200 rounded-xl font-medium transition-colors cursor-pointer">
            Close
          </button>
          {deliverable.type === 'document' && canPreviewText && textContent && isMarkdownFile(deliverable.name) && (
            <button
              onClick={handleExportPdf}
              className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-xl hover:bg-red-700 font-medium transition-colors cursor-pointer"
            >
              <PdfIcon />
              Export PDF
            </button>
          )}
          {deliverable.type === 'webpage' && resolvedUrl ? (
            <a href={resolvedUrl} target="_blank" rel="noopener noreferrer" className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 font-medium transition-colors cursor-pointer">
              <ExternalLinkIcon /> Open in Browser
            </a>
          ) : (
            <button onClick={() => { if (resolvedUrl) window.open(resolvedUrl, '_blank'); }} className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 font-medium transition-colors cursor-pointer">
              <DownloadIcon /> Download
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export function Library() {
  const navigate = useNavigate();
  const [deliverables, setDeliverables] = useState<ResolvedDeliverable[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<ResolvedDeliverable | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [previewTarget, setPreviewTarget] = useState<ResolvedDeliverable | null>(null);
  const [saveToKBTarget, setSaveToKBTarget] = useState<ResolvedDeliverable | null>(null);
  const [saveToKBSuccess, setSaveToKBSuccess] = useState(false);
  const [savedToKBIds, setSavedToKBIds] = useState<Set<string>>(new Set());

  // Resolve S3 URLs to presigned URLs for thumbnails
  const resolveDeliverableUrls = useCallback(async (items: Deliverable[]): Promise<ResolvedDeliverable[]> => {
    const TEXT_EXTS = ['md', 'txt', 'json', 'csv', 'xml', 'html', 'css', 'js', 'py', 'yaml', 'yml', 'ts', 'tsx', 'jsx', 'sh', 'sql', 'drawio'];
    const isTextFile = (name: string) => {
      const ext = name.toLowerCase().split('.').pop() || '';
      return TEXT_EXTS.includes(ext);
    };

    const resolved = await Promise.all(
      items.map(async (item) => {
        const resolved: ResolvedDeliverable = { ...item };
        
        // Resolve URLs for images and videos (for thumbnails)
        if (item.type === 'image' || item.type === 'video') {
          try {
            const url = item.preview_url || item.url;
            resolved.resolvedPreviewUrl = await api.resolveS3Url(url);
            resolved.resolvedUrl = await api.resolveS3Url(item.url);
          } catch (err) {
            console.warn(`Failed to resolve URL for ${item.name}:`, err);
            resolved.resolvedPreviewUrl = item.preview_url || item.url;
            resolved.resolvedUrl = item.url;
          }
        }

        // Fetch HTML content for webpage types (for iframe preview)
        if (item.type === 'webpage') {
          try {
            const url = await api.resolveS3Url(item.url);
            resolved.resolvedUrl = url;
            const resp = await fetch(url);
            if (resp.ok) {
              resolved.htmlContent = await resp.text();
            }
          } catch {
            // Non-critical, fall back to link
          }
        }

        // Fetch text snippet for document types
        if (item.type === 'document' && isTextFile(item.name)) {
          try {
            const url = await api.resolveS3Url(item.url);
            resolved.resolvedUrl = url;
            const resp = await fetch(url);
            if (resp.ok) {
              const text = await resp.text();
              // HTML files: store full content for iframe rendering
              if (item.name.toLowerCase().endsWith('.html')) {
                resolved.htmlContent = text;
              }
              // Drawio files: store full content for diagram thumbnail
              if (item.name.toLowerCase().endsWith('.drawio')) {
                resolved.drawioContent = text;
              }
              // Take first ~500 chars for the preview snippet
              resolved.textSnippet = text.slice(0, 500);
            }
          } catch {
            // Non-critical, just skip the snippet
          }
        }
        
        return resolved;
      })
    );
    return resolved;
  }, []);

  const fetchDeliverables = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await api.get<{ deliverables: Deliverable[] }>('/library');
      const items = response.deliverables || [];
      
      // Resolve URLs for thumbnails
      const resolved = await resolveDeliverableUrls(items);
      setDeliverables(resolved);
    } catch (err) {
      setError('Failed to load library. Please try again.');
    } finally {
      setIsLoading(false);
    }
  }, [resolveDeliverableUrls]);

  // Load saved-to-KB IDs on mount
  useEffect(() => {
    const loadSavedIds = async () => {
      try {
        const { items } = await api.getKnowledgeItems();
        const ids = new Set<string>();
        items.forEach((item: any) => {
          if (item.deliverable_id) ids.add(item.deliverable_id);
        });
        setSavedToKBIds(ids);
      } catch {
        // Non-critical, ignore
      }
    };
    loadSavedIds();
  }, []);

  useEffect(() => { fetchDeliverables(); }, [fetchDeliverables]);

  const handleDownload = async (deliverable: Deliverable) => {
    try {
      const response = await api.get<{ url: string }>(`/library/${deliverable.id}/download`);
      window.open(response.url, '_blank');
    } catch (err) {
      console.error('Failed to download:', err);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    try {
      await api.delete(`/library/${deleteTarget.id}`);
      setDeliverables(prev => prev.filter(d => d.id !== deleteTarget.id));
      setDeleteTarget(null);
    } catch (err) {
      setError('Failed to delete deliverable. Please try again.');
    } finally {
      setIsDeleting(false);
    }
  };

  const filteredDeliverables = deliverables
    .filter(d => typeFilter === 'all' || d.type === typeFilter)
    .filter(d => d.name.toLowerCase().includes(searchQuery.toLowerCase()));

  const groupedDeliverables = groupByDate(filteredDeliverables);

  if (isLoading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-gradient-to-b from-slate-50 to-white">
        <div className="relative">
          <div className="w-12 h-12 rounded-full border-4 border-slate-200"></div>
          <div className="absolute top-0 left-0 w-12 h-12 rounded-full border-4 border-indigo-500 border-t-transparent animate-spin"></div>
        </div>
        <p className="mt-4 text-slate-500 font-medium">Loading library...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white">
      <div className="px-4 sm:px-6 lg:px-8 py-8">
        <div className="max-w-6xl mx-auto">
          {/* Header */}
          <div className="flex flex-col gap-4 mb-6 animate-fade-in">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-1">Library</h1>
                <p className="text-slate-500 text-sm">All your deliverables in one place</p>
              </div>
              {/* Stats */}
              <div className="flex items-center gap-4 text-sm">
                <span className="text-slate-500">{filteredDeliverables.length} items</span>
              </div>
            </div>
            
            {/* Filter Tabs - replacing dropdown */}
            <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-xl w-fit">
              {typeFilters.map(filter => {
                const isActive = typeFilter === filter.value;
                const FilterIcon = filter.Icon;
                return (
                  <button
                    key={filter.value}
                    onClick={() => setTypeFilter(filter.value)}
                    className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-all cursor-pointer ${
                      isActive 
                        ? 'bg-white text-slate-900 shadow-sm' 
                        : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
                    }`}
                  >
                    {FilterIcon && <span className="w-4 h-4 flex items-center justify-center"><FilterIcon /></span>}
                    {filter.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Search */}
          <div className="mb-6 animate-fade-in" style={{ animationDelay: '0.1s' }}>
            <div className="relative max-w-md">
              <div className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"><SearchIcon /></div>
              <input type="text" placeholder="Search deliverables..." value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} className="w-full pl-10 pr-4 py-2.5 bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all text-slate-700 placeholder-slate-400 text-sm" />
              {searchQuery && (
                <button 
                  onClick={() => setSearchQuery('')}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              )}
            </div>
          </div>

          {error && (
            <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 flex items-center justify-between animate-fade-in">
              <span>{error}</span>
              <button onClick={fetchDeliverables} className="text-red-600 hover:text-red-700 font-medium underline">Retry</button>
            </div>
          )}

          {filteredDeliverables.length === 0 ? (
            <div className="text-center py-16 bg-white rounded-2xl border border-slate-200 animate-fade-in">
              <div className="w-20 h-20 mx-auto mb-6 bg-slate-100 rounded-2xl flex items-center justify-center text-slate-400">
                <DocumentIcon />
              </div>
              <h3 className="text-lg font-semibold text-slate-900 mb-2">{typeFilter === 'all' && !searchQuery ? 'No deliverables yet' : 'No results found'}</h3>
              <p className="text-slate-600">{typeFilter === 'all' && !searchQuery ? 'Start a conversation with Zmead to create your first deliverable!' : 'Try changing the filter or search term.'}</p>
            </div>
          ) : (
            <div className="space-y-10">
              {Array.from(groupedDeliverables.entries()).map(([dateGroup, items], groupIndex) => (
                <div key={dateGroup} className="animate-fade-in" style={{ animationDelay: `${groupIndex * 0.1}s` }}>
                  <h2 className="text-lg font-semibold text-slate-900 mb-5">{dateGroup}</h2>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
                    {items.map((deliverable, index) => {
                      const config = typeConfig[deliverable.type] || typeConfig.document;
                      return (
                        <div key={deliverable.id} className="group bg-white rounded-2xl border border-slate-200 overflow-hidden hover:border-slate-300 hover:shadow-xl transition-all duration-300 card-hover cursor-pointer animate-fade-in" style={{ animationDelay: `${index * 0.05}s` }}>
                          <div className="aspect-video bg-slate-100 flex items-center justify-center relative overflow-hidden" onClick={() => setPreviewTarget(deliverable)}>
                            {deliverable.type === 'image' && deliverable.resolvedPreviewUrl ? (
                              <img src={deliverable.resolvedPreviewUrl} alt={deliverable.name} className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300" />
                            ) : deliverable.type === 'video' && deliverable.resolvedPreviewUrl ? (
                              <video src={deliverable.resolvedPreviewUrl} className="w-full h-full object-cover" muted />
                            ) : (deliverable.type === 'webpage' && deliverable.htmlContent) ? (
                              // Webpage iframe preview
                              <iframe
                                srcDoc={deliverable.htmlContent}
                                sandbox="allow-same-origin"
                                className="w-full h-full border-0 pointer-events-none"
                                title={deliverable.name}
                              />
                            ) : deliverable.type === 'webpage' ? (
                              <div className="flex flex-col items-center justify-center gap-2 p-4">
                                <div className="w-16 h-16 rounded-2xl bg-emerald-100 flex items-center justify-center text-emerald-600 group-hover:scale-110 transition-transform">
                                  <WebIcon />
                                </div>
                                <span className="text-xs font-medium text-emerald-600 bg-emerald-50 px-2 py-1 rounded-full">WEB PAGE</span>
                              </div>
                            ) : deliverable.htmlContent && deliverable.name.toLowerCase().endsWith('.html') ? (
                              // HTML rendered preview via sandboxed iframe
                              <iframe
                                srcDoc={deliverable.htmlContent}
                                sandbox="allow-same-origin"
                                className="w-full h-full border-0 pointer-events-none"
                                title={deliverable.name}
                              />
                            ) : deliverable.drawioContent ? (
                              // Drawio diagram thumbnail via viewer.diagrams.net
                              (() => {
                                try {
                                  const encoded = encodeDrawioXml(deliverable.drawioContent);
                                  const src = `https://viewer.diagrams.net/?tags=%7B%7D&lightbox=1&highlight=0000ff&nav=0&title=${encodeURIComponent(deliverable.name)}#R${encoded}`;
                                  return (
                                    <iframe
                                      src={src}
                                      className="w-full h-full border-0 pointer-events-none"
                                      title={deliverable.name}
                                    />
                                  );
                                } catch {
                                  return (
                                    <div className="flex flex-col items-center justify-center gap-2 p-4">
                                      <div className="w-16 h-16 rounded-2xl bg-indigo-100 flex items-center justify-center text-indigo-600">
                                        <DocumentIcon />
                                      </div>
                                      <span className="text-xs font-medium text-indigo-600 bg-indigo-50 px-2 py-1 rounded-full">DIAGRAM</span>
                                    </div>
                                  );
                                }
                              })()
                            ) : deliverable.textSnippet ? (
                              // Text content preview thumbnail
                              <div className="w-full h-full bg-white p-3 overflow-hidden relative">
                                <div className="flex items-center gap-1.5 mb-2 pb-1.5 border-b border-slate-100">
                                  {(() => { const fi = getFileExtensionIcon(deliverable.name); const FI = fi.Icon; return <span className={`${fi.color}`}><FI /></span>; })()}
                                  <span className="text-[10px] font-medium text-slate-500 truncate">{deliverable.name}</span>
                                </div>
                                <div className="text-[9px] leading-[1.4] text-slate-500 font-mono whitespace-pre-wrap break-all overflow-hidden" style={{ display: '-webkit-box', WebkitLineClamp: 8, WebkitBoxOrient: 'vertical' as const }}>
                                  {deliverable.textSnippet}
                                </div>
                                <div className="absolute bottom-0 left-0 right-0 h-8 bg-gradient-to-t from-white to-transparent" />
                              </div>
                            ) : (
                              (() => {
                                const fileInfo = getFileExtensionIcon(deliverable.name);
                                const FileIcon = fileInfo.Icon;
                                return (
                                  <div className="flex flex-col items-center justify-center gap-2 p-4">
                                    <div className={`w-16 h-16 rounded-2xl ${fileInfo.bgColor} flex items-center justify-center ${fileInfo.color} group-hover:scale-110 transition-transform`}>
                                      <FileIcon />
                                    </div>
                                    <span className={`text-xs font-medium ${fileInfo.color} ${fileInfo.bgColor} px-2 py-1 rounded-full`}>{fileInfo.label}</span>
                                  </div>
                                );
                              })()
                            )}
                            <div className="absolute inset-0 bg-slate-900/0 group-hover:bg-slate-900/10 transition-colors flex items-center justify-center">
                              <span className="opacity-0 group-hover:opacity-100 transition-opacity text-white bg-slate-900/70 px-3 py-1.5 rounded-lg text-sm font-medium">Preview</span>
                            </div>
                          </div>
                          <div className="p-4">
                            <div className="flex items-start justify-between gap-2 mb-2">
                              <h3 className="font-semibold text-slate-900 truncate flex-1 group-hover:text-indigo-600 transition-colors">{deliverable.name}</h3>
                              <span className={`text-xs px-2.5 py-1 rounded-full whitespace-nowrap ${config.bg} ${config.text}`}>{getTypeLabel(deliverable.type)}</span>
                            </div>
                            <div className="flex items-center justify-between text-sm text-slate-500 mb-4">
                              <span>{formatDate(deliverable.created_at)}</span>
                              <span>{formatFileSize(deliverable.size)}</span>
                            </div>
                            <div className="flex items-center gap-2">
                              <button onClick={() => handleDownload(deliverable)} className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 transition-colors text-sm font-medium cursor-pointer">
                                <DownloadIcon /> Download
                              </button>
                              {deliverable.conversation_id && (
                                <button
                                  onClick={() => navigate(`/chat/${deliverable.conversation_id}`)}
                                  className="p-2.5 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-xl transition-all cursor-pointer"
                                  title="View original conversation"
                                >
                                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" /></svg>
                                </button>
                              )}
                              <button
                                onClick={() => !savedToKBIds.has(deliverable.id) && setSaveToKBTarget(deliverable)}
                                className={`p-2.5 rounded-xl transition-all cursor-pointer ${
                                  savedToKBIds.has(deliverable.id)
                                    ? 'text-amber-500 bg-amber-50 cursor-default'
                                    : 'text-slate-400 hover:text-amber-600 hover:bg-amber-50'
                                }`}
                                title={savedToKBIds.has(deliverable.id) ? 'Already in Knowledge Base' : 'Save to Knowledge Base'}
                                disabled={savedToKBIds.has(deliverable.id)}
                              >
                                <svg className="w-5 h-5" fill={savedToKBIds.has(deliverable.id) ? 'currentColor' : 'none'} stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" /></svg>
                              </button>
                              <button onClick={() => setDeleteTarget(deliverable)} className="p-2.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-xl transition-all cursor-pointer" title="Delete">
                                <TrashIcon />
                              </button>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <DeleteModal isOpen={!!deleteTarget} onClose={() => setDeleteTarget(null)} onConfirm={handleDelete} name={deleteTarget?.name || 'this item'} isDeleting={isDeleting} />
      <PreviewModal deliverable={previewTarget} onClose={() => setPreviewTarget(null)} />
      <SaveToKBModal deliverable={saveToKBTarget} onClose={(saved) => { 
        const targetId = saveToKBTarget?.id;
        setSaveToKBTarget(null); 
        if (saved && targetId) { 
          setSavedToKBIds(prev => new Set(prev).add(targetId));
          setSaveToKBSuccess(true); 
          setTimeout(() => setSaveToKBSuccess(false), 3000); 
        } 
      }} />

      {/* Success toast */}
      {saveToKBSuccess && (
        <div className="fixed bottom-6 right-6 z-50 flex items-center gap-2 px-4 py-3 bg-emerald-600 text-white rounded-xl shadow-lg animate-slide-up">
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>
          <span className="text-sm font-medium">Saved to Knowledge Base</span>
        </div>
      )}
    </div>
  );
}
