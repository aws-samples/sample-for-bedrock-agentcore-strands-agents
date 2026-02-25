import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import api from '../services/api';
import type { KnowledgeItem, PortalCategory } from '../types';
import { PORTAL_CATEGORIES } from '../types';

function KnowledgeDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [item, setItem] = useState<KnowledgeItem | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tagInput, setTagInput] = useState('');
  const [copiedLink, setCopiedLink] = useState(false);

  // Unified publish modal state
  const [showPublishModal, setShowPublishModal] = useState(false);
  const [publishCategory, setPublishCategory] = useState<PortalCategory>('best-practices');
  const [publishAuthorName, setPublishAuthorName] = useState('');
  const [isPublishing, setIsPublishing] = useState(false);
  const [reviewWarnings, setReviewWarnings] = useState<Array<{ type: string; matched: string; suggestion: string; location: string }>>([]);

  useEffect(() => {
    if (!id) return;
    (async () => {
      try {
        setIsLoading(true);
        const data = await api.getKnowledgeItem(id);
        setItem(data);
      } catch { setError('Failed to load item.'); }
      finally { setIsLoading(false); }
    })();
  }, [id]);

  const handlePublish = async () => {
    if (!item || !publishAuthorName.trim()) return;
    setIsPublishing(true);
    setReviewWarnings([]);
    try {
      const res = await api.publishKnowledgeItem(item.id, {
        category: publishCategory,
        author_name: publishAuthorName.trim(),
      });
      setItem({
        ...item,
        publish_status: 'published',
        publish_url: res.publish_url,
        portal_published: true,
        portal_category: publishCategory,
        author_name: publishAuthorName.trim(),
      });
      if (res.review_warnings && res.review_warnings.length > 0) {
        setReviewWarnings(res.review_warnings);
      } else {
        setShowPublishModal(false);
        setPublishAuthorName('');
      }
    } catch (err: any) {
      setError(err?.message || 'Failed to publish.');
    } finally {
      setIsPublishing(false);
    }
  };

  const handleUnpublish = async () => {
    if (!item) return;
    try {
      await api.unpublishKnowledgeItem(item.id);
      setItem({ ...item, publish_status: 'draft', publish_url: undefined, portal_published: false, portal_category: undefined });
    } catch { setError('Failed to unpublish.'); }
  };

  const handleDelete = async () => {
    if (!item || !confirm('Delete this item?')) return;
    try {
      await api.deleteKnowledgeItem(item.id);
      navigate('/knowledge');
    } catch { setError('Failed to delete.'); }
  };

  const handleAddTag = () => {
    if (!tagInput.trim() || !item) return;
    const newTags = [...(item.tags || []), tagInput.trim()];
    setItem({ ...item, tags: newTags });
    setTagInput('');
  };

  const handleRemoveTag = (tag: string) => {
    if (!item) return;
    setItem({ ...item, tags: (item.tags || []).filter(t => t !== tag) });
  };

  const openPublishModal = () => {
    if (!item) return;
    setPublishCategory((item.portal_category as PortalCategory) || 'best-practices');
    setPublishAuthorName(item.author_name || '');
    setReviewWarnings([]);
    setShowPublishModal(true);
  };

  const formatDate = (d: string) => new Date(d).toLocaleDateString(undefined, {
    month: 'long', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit',
  });

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-slate-50 to-white">
        <div className="relative">
          <div className="w-12 h-12 rounded-full border-4 border-slate-200" />
          <div className="absolute top-0 left-0 w-12 h-12 rounded-full border-4 border-indigo-500 border-t-transparent animate-spin" />
        </div>
      </div>
    );
  }

  if (!item) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-slate-50 to-white">
        <div className="text-center">
          <h2 className="text-xl font-semibold text-slate-900 mb-2">Item not found</h2>
          <button onClick={() => navigate('/knowledge')} className="text-indigo-600 hover:underline cursor-pointer">Back to Knowledge Base</button>
        </div>
      </div>
    );
  }

  const statusStyles: Record<string, string> = {
    draft: 'bg-slate-100 text-slate-600',
    published: 'bg-emerald-100 text-emerald-700',
    reviewing: 'bg-amber-100 text-amber-700',
    rejected: 'bg-red-100 text-red-700',
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white">
      <div className="px-4 sm:px-6 lg:px-8 py-8">
        <div className="max-w-4xl mx-auto">
          {/* Back button */}
          <button onClick={() => navigate('/knowledge')} className="flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700 mb-6 cursor-pointer">
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" /></svg>
            Back to Knowledge Base
          </button>

          {error && (
            <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700">{error}</div>
          )}

          {/* Header */}
          <div className="bg-white rounded-2xl border border-slate-200 p-6 mb-6">
            <div className="flex items-start justify-between mb-4">
              <h1 className="text-2xl font-bold text-slate-900 flex-1 mr-4">{item.title}</h1>
              <div className="flex items-center gap-2 shrink-0">
                {item.portal_published && item.portal_category && (
                  <span className="text-sm px-3 py-1 rounded-full font-medium bg-violet-100 text-violet-700">
                    {PORTAL_CATEGORIES.find(c => c.id === item.portal_category)?.label || item.portal_category}
                  </span>
                )}
                <span className={`text-sm px-3 py-1 rounded-full font-medium ${statusStyles[item.publish_status] || statusStyles.draft}`}>
                  {item.publish_status}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap gap-4 text-sm text-slate-500 mb-4">
              <span>Type: {item.content_type}</span>
              <span>Source: {item.source_type}</span>
              <span>Created: {formatDate(item.created_at)}</span>
              {item.published_at && <span>Published: {formatDate(item.published_at)}</span>}
            </div>

            {item.source_url && (
              <div className="text-sm mb-4">
                <span className="text-slate-500">Source: </span>
                <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">{item.source_url}</a>
              </div>
            )}

            {item.conversation_id && (
              <div className="text-sm mb-4">
                <button onClick={() => navigate(`/chat/${item.conversation_id}`)} className="text-indigo-600 hover:underline cursor-pointer">
                  View original conversation
                </button>
              </div>
            )}

            {/* Tags */}
            <div className="mb-4">
              <h3 className="text-sm font-medium text-slate-700 mb-2">Tags</h3>
              <div className="flex flex-wrap gap-2 items-center">
                {(item.tags || []).map(tag => (
                  <span key={tag} className="inline-flex items-center gap-1 text-sm px-3 py-1 bg-indigo-50 text-indigo-600 rounded-full">
                    {tag}
                    <button onClick={() => handleRemoveTag(tag)} className="hover:text-red-500 cursor-pointer">&times;</button>
                  </span>
                ))}
                <div className="flex items-center gap-1">
                  <input type="text" value={tagInput} onChange={e => setTagInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && handleAddTag()} placeholder="Add tag..." className="px-2 py-1 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-indigo-500 w-24" />
                  <button onClick={handleAddTag} className="text-sm text-indigo-600 hover:text-indigo-700 cursor-pointer">Add</button>
                </div>
              </div>
            </div>

            {/* Actions */}
            <div className="flex items-center gap-3 pt-4 border-t border-slate-100">
              {item.publish_status !== 'published' ? (
                <button onClick={openPublishModal} className="px-4 py-2 bg-emerald-600 text-white rounded-xl text-sm font-medium hover:bg-emerald-700 cursor-pointer">
                  Publish
                </button>
              ) : (
                <button onClick={handleUnpublish} className="px-4 py-2 bg-slate-100 text-slate-700 rounded-xl text-sm font-medium hover:bg-slate-200 cursor-pointer">
                  Unpublish
                </button>
              )}
              {item.publish_url && (
                <a href={item.publish_url} target="_blank" rel="noopener noreferrer" className="px-4 py-2 bg-indigo-50 text-indigo-600 rounded-xl text-sm font-medium hover:bg-indigo-100">
                  View Published Page
                </a>
              )}
              <button onClick={handleDelete} className="px-4 py-2 text-red-600 hover:bg-red-50 rounded-xl text-sm font-medium cursor-pointer ml-auto">
                Delete
              </button>
            </div>

            {/* Share section */}
            {item.publish_status === 'published' && item.publish_url && (
              <div className="mt-4 pt-4 border-t border-slate-100">
                <h3 className="text-sm font-medium text-slate-700 mb-2">Share this page</h3>
                <div className="flex items-center gap-2">
                  <div className="flex-1 px-3 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-sm text-slate-600 truncate select-all">
                    {item.publish_url}
                  </div>
                  <button
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(item.publish_url!);
                        setCopiedLink(true);
                        setTimeout(() => setCopiedLink(false), 2000);
                      } catch { /* clipboard not available */ }
                    }}
                    className="px-4 py-2.5 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 transition-colors cursor-pointer flex items-center gap-1.5 whitespace-nowrap"
                  >
                    {copiedLink ? (
                      <>
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>
                        Copied
                      </>
                    ) : (
                      <>
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" /></svg>
                        Copy Link
                      </>
                    )}
                  </button>
                </div>
                <p className="text-xs text-slate-400 mt-2">Anyone with this link can view this page on the internet.</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Unified Publish Modal */}
      {showPublishModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => { setShowPublishModal(false); setReviewWarnings([]); }}>
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md mx-4 p-6" onClick={e => e.stopPropagation()}>
            <h2 className="text-lg font-semibold text-slate-900 mb-1">Publish to Portal</h2>
            <p className="text-sm text-slate-500 mb-5">"{item.title}" will be published to docs.zmead.com</p>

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
              <button onClick={() => { setShowPublishModal(false); setReviewWarnings([]); }} className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-xl cursor-pointer">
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

export default KnowledgeDetail;
