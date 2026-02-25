import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../services/api';
import type { KnowledgeItem, PortalCategory } from '../types';
import { PORTAL_CATEGORIES } from '../types';

function KnowledgeBase() {
  const navigate = useNavigate();
  const [items, setItems] = useState<KnowledgeItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [tagFilter, setTagFilter] = useState('');
  const [viewMode, setViewMode] = useState<'card' | 'list'>('card');
  const [importUrl, setImportUrl] = useState('');
  const [isImporting, setIsImporting] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Unified publish modal state
  const [publishModalItem, setPublishModalItem] = useState<KnowledgeItem | null>(null);
  const [publishCategory, setPublishCategory] = useState<PortalCategory>('best-practices');
  const [publishAuthorName, setPublishAuthorName] = useState('');
  const [isPublishing, setIsPublishing] = useState(false);
  const [reviewWarnings, setReviewWarnings] = useState<Array<{ type: string; matched: string; suggestion: string; location: string }>>([]);

  const fetchItems = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);
      const tags = tagFilter ? [tagFilter] : undefined;
      const response = await api.getKnowledgeItems({
        query: searchQuery || undefined,
        tags,
      });
      setItems(response.items || []);
    } catch {
      setError('Failed to load knowledge base.');
    } finally {
      setIsLoading(false);
    }
  }, [searchQuery, tagFilter]);

  useEffect(() => { fetchItems(); }, [fetchItems]);

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this item?')) return;
    try {
      await api.deleteKnowledgeItem(id);
      setItems(prev => prev.filter(i => i.id !== id));
    } catch { setError('Failed to delete.'); }
  };

  const handlePublish = async () => {
    if (!publishModalItem || !publishAuthorName.trim()) return;
    setIsPublishing(true);
    setReviewWarnings([]);
    try {
      const res = await api.publishKnowledgeItem(publishModalItem.id, {
        category: publishCategory,
        author_name: publishAuthorName.trim(),
      });
      setItems(prev => prev.map(i => i.id === publishModalItem.id
        ? { ...i, publish_status: 'published', publish_url: res.publish_url, portal_published: true, portal_category: publishCategory, author_name: publishAuthorName.trim() }
        : i
      ));
      if (res.review_warnings && res.review_warnings.length > 0) {
        setReviewWarnings(res.review_warnings);
      } else {
        setPublishModalItem(null);
        setPublishAuthorName('');
      }
    } catch (err: any) {
      setError(err?.message || 'Failed to publish.');
    } finally {
      setIsPublishing(false);
    }
  };

  const handleUnpublish = async (id: string) => {
    try {
      await api.unpublishKnowledgeItem(id);
      setItems(prev => prev.map(i => i.id === id ? { ...i, publish_status: 'draft', publish_url: undefined, portal_published: false, portal_category: undefined } : i));
    } catch { setError('Failed to unpublish.'); }
  };

  const handleImportUrl = async () => {
    if (!importUrl.trim()) return;
    setIsImporting(true);
    try {
      const item = await api.importFromUrl(importUrl.trim());
      setItems(prev => [item, ...prev]);
      setImportUrl('');
    } catch { setError('Failed to import URL.'); }
    finally { setIsImporting(false); }
  };

  const allTags = [...new Set(items.flatMap(i => i.tags || []))].sort();

  const handleCopyLink = async (item: KnowledgeItem) => {
    if (!item.publish_url) return;
    try {
      await navigator.clipboard.writeText(item.publish_url);
      setCopiedId(item.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch { /* clipboard not available */ }
  };

  const formatDate = (d: string) => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });

  const statusBadge = (item: KnowledgeItem) => {
    const styles: Record<string, string> = {
      draft: 'bg-slate-100 text-slate-600',
      published: 'bg-emerald-100 text-emerald-700',
      reviewing: 'bg-amber-100 text-amber-700',
      rejected: 'bg-red-100 text-red-700',
    };
    const status = item.publish_status;
    const label = status === 'published' && item.portal_category
      ? `${PORTAL_CATEGORIES.find(c => c.id === item.portal_category)?.label || item.portal_category}`
      : status;
    return <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${styles[status] || styles.draft}`}>{label}</span>;
  };

  const openPublishModal = (item: KnowledgeItem) => {
    setPublishModalItem(item);
    setPublishCategory((item.portal_category as PortalCategory) || 'best-practices');
    setPublishAuthorName(item.author_name || '');
    setReviewWarnings([]);
  };

  if (isLoading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-gradient-to-b from-slate-50 to-white">
        <div className="relative">
          <div className="w-12 h-12 rounded-full border-4 border-slate-200" />
          <div className="absolute top-0 left-0 w-12 h-12 rounded-full border-4 border-indigo-500 border-t-transparent animate-spin" />
        </div>
        <p className="mt-4 text-slate-500 font-medium">Loading knowledge base...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white">
      <div className="px-4 sm:px-6 lg:px-8 py-8">
        <div className="max-w-6xl mx-auto">
          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
            <div>
              <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-1">Knowledge Base</h1>
              <p className="text-slate-500 text-sm">{items.length} items</p>
            </div>
            <div className="flex items-center gap-2">
              <button onClick={() => setViewMode(viewMode === 'card' ? 'list' : 'card')} className="px-3 py-2 text-sm text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 cursor-pointer">
                {viewMode === 'card' ? 'List View' : 'Card View'}
              </button>
            </div>
          </div>

          {/* Search + Tag Filter */}
          <div className="flex flex-col sm:flex-row gap-3 mb-6">
            <div className="relative flex-1 max-w-md">
              <svg className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
              <input type="text" placeholder="Search knowledge..." value={searchQuery} onChange={e => setSearchQuery(e.target.value)} className="w-full pl-10 pr-4 py-2.5 bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm text-slate-700 placeholder-slate-400" />
            </div>
            {allTags.length > 0 && (
              <select value={tagFilter} onChange={e => setTagFilter(e.target.value)} className="px-3 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500">
                <option value="">All Tags</option>
                {allTags.map(t => <option key={t} value={t}>{t}</option>)}
              </select>
            )}
          </div>

          {/* Import URL */}
          <div className="flex gap-2 mb-6">
            <input type="url" placeholder="Import from URL..." value={importUrl} onChange={e => setImportUrl(e.target.value)} className="flex-1 max-w-md px-4 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <button onClick={handleImportUrl} disabled={isImporting || !importUrl.trim()} className="px-4 py-2.5 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 cursor-pointer">
              {isImporting ? 'Importing...' : 'Import'}
            </button>
          </div>

          {error && (
            <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 flex items-center justify-between">
              <span>{error}</span>
              <button onClick={() => { setError(null); fetchItems(); }} className="text-red-600 hover:text-red-700 font-medium underline cursor-pointer">Retry</button>
            </div>
          )}

          {items.length === 0 ? (
            <div className="text-center py-16 bg-white rounded-2xl border border-slate-200">
              <div className="w-20 h-20 mx-auto mb-6 bg-slate-100 rounded-2xl flex items-center justify-center text-slate-400">
                <svg className="w-10 h-10" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" /></svg>
              </div>
              <h3 className="text-lg font-semibold text-slate-900 mb-2">No knowledge items yet</h3>
              <p className="text-slate-600">Save deliverables or import URLs to build your knowledge base.</p>
            </div>
          ) : viewMode === 'card' ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
              {items.map(item => (
                <div key={item.id} className="bg-white rounded-2xl border border-slate-200 p-5 hover:border-slate-300 hover:shadow-lg transition-all cursor-pointer" onClick={() => navigate(`/knowledge/${item.id}`)}>
                  <div className="flex items-start justify-between mb-3">
                    <h3 className="font-semibold text-slate-900 truncate flex-1 mr-2">{item.title}</h3>
                    {statusBadge(item)}
                  </div>
                  <div className="flex flex-wrap gap-1.5 mb-3">
                    {(item.tags || []).slice(0, 3).map(tag => (
                      <span key={tag} className="text-xs px-2 py-0.5 bg-indigo-50 text-indigo-600 rounded-full">{tag}</span>
                    ))}
                    {(item.tags || []).length > 3 && <span className="text-xs text-slate-400">+{item.tags.length - 3}</span>}
                  </div>
                  <div className="flex items-center justify-between text-sm text-slate-500 mb-4">
                    <span>{item.content_type}</span>
                    <span>{formatDate(item.created_at)}</span>
                  </div>
                  <div className="flex items-center gap-2" onClick={e => e.stopPropagation()}>
                    {item.publish_status !== 'published' ? (
                      <button onClick={() => openPublishModal(item)} className="flex-1 px-3 py-2 bg-emerald-600 text-white rounded-xl text-sm font-medium hover:bg-emerald-700 cursor-pointer">Publish</button>
                    ) : (
                      <button onClick={() => handleUnpublish(item.id)} className="flex-1 px-3 py-2 bg-slate-100 text-slate-700 rounded-xl text-sm font-medium hover:bg-slate-200 cursor-pointer">Unpublish</button>
                    )}
                    {item.publish_url && (
                      <a href={item.publish_url} target="_blank" rel="noopener noreferrer" className="p-2 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-xl transition-all" title="Open published page">
                        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" /></svg>
                      </a>
                    )}
                    {item.publish_url && (
                      <button onClick={() => handleCopyLink(item)} className="p-2 text-slate-400 hover:text-emerald-600 hover:bg-emerald-50 rounded-xl transition-all cursor-pointer" title={copiedId === item.id ? 'Copied!' : 'Copy share link'}>
                        {copiedId === item.id ? (
                          <svg className="w-5 h-5 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M5 13l4 4L19 7" /></svg>
                        ) : (
                          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" /></svg>
                        )}
                      </button>
                    )}
                    <button onClick={() => handleDelete(item.id)} className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-xl transition-all cursor-pointer">
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" /></svg>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            /* List view */
            <div className="bg-white rounded-2xl border border-slate-200 divide-y divide-slate-100">
              {items.map(item => (
                <div key={item.id} className="flex items-center gap-4 px-5 py-4 hover:bg-slate-50 transition-colors cursor-pointer" onClick={() => navigate(`/knowledge/${item.id}`)}>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <h3 className="font-medium text-slate-900 truncate">{item.title}</h3>
                      {statusBadge(item)}
                    </div>
                    <div className="flex items-center gap-3 text-sm text-slate-500">
                      <span>{item.content_type}</span>
                      <span>{formatDate(item.created_at)}</span>
                      {(item.tags || []).slice(0, 2).map(tag => (
                        <span key={tag} className="text-xs px-2 py-0.5 bg-indigo-50 text-indigo-600 rounded-full">{tag}</span>
                      ))}
                    </div>
                  </div>
                  <div className="flex items-center gap-1" onClick={e => e.stopPropagation()}>
                    {item.publish_status !== 'published' ? (
                      <button onClick={() => openPublishModal(item)} className="px-3 py-1.5 text-sm text-emerald-600 hover:bg-emerald-50 rounded-lg cursor-pointer">Publish</button>
                    ) : (
                      <button onClick={() => handleUnpublish(item.id)} className="px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-50 rounded-lg cursor-pointer">Unpublish</button>
                    )}
                    <button onClick={() => handleDelete(item.id)} className="p-2 text-slate-400 hover:text-red-600 rounded-lg cursor-pointer">
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" /></svg>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Unified Publish Modal */}
      {publishModalItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => { setPublishModalItem(null); setReviewWarnings([]); }}>
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md mx-4 p-6" onClick={e => e.stopPropagation()}>
            <h2 className="text-lg font-semibold text-slate-900 mb-1">Publish to Portal</h2>
            <p className="text-sm text-slate-500 mb-5">"{publishModalItem.title}" will be published to docs.zmead.com</p>

            {reviewWarnings.length > 0 && (
              <div className="mb-4 p-3 bg-amber-50 border border-amber-200 rounded-xl">
                <p className="text-sm font-medium text-amber-800 mb-2">Content review found {reviewWarnings.length} warning(s):</p>
                <ul className="text-xs text-amber-700 space-y-1">
                  {reviewWarnings.slice(0, 5).map((w, i) => (
                    <li key={i}><span className="font-mono">{w.type}</span>: {w.matched} — {w.suggestion}</li>
                  ))}
                </ul>
                <p className="text-xs text-amber-600 mt-2">Published successfully despite warnings. You may want to review the content.</p>
              </div>
            )}

            <label className="block text-sm font-medium text-slate-700 mb-1.5">Category</label>
            <select
              value={publishCategory}
              onChange={e => setPublishCategory(e.target.value as PortalCategory)}
              className="w-full px-3 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 mb-4"
            >
              {PORTAL_CATEGORIES.map(c => (
                <option key={c.id} value={c.id}>{c.label}</option>
              ))}
            </select>

            <label className="block text-sm font-medium text-slate-700 mb-1.5">Author Name</label>
            <input
              type="text"
              value={publishAuthorName}
              onChange={e => setPublishAuthorName(e.target.value)}
              placeholder="Your display name"
              className="w-full px-3 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 mb-5"
            />

            <div className="flex items-center gap-3 justify-end">
              <button onClick={() => { setPublishModalItem(null); setReviewWarnings([]); }} className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-xl cursor-pointer">
                {reviewWarnings.length > 0 ? 'Close' : 'Cancel'}
              </button>
              {reviewWarnings.length === 0 && (
                <button
                  onClick={handlePublish}
                  disabled={isPublishing || !publishAuthorName.trim()}
                  className="px-4 py-2 bg-emerald-600 text-white rounded-xl text-sm font-medium hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
                >
                  {isPublishing ? 'Publishing...' : 'Publish'}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default KnowledgeBase;
