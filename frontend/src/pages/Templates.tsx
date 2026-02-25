import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../services/api';
import type { Template, Conversation } from '../types';

// Category icons
const DocumentIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
  </svg>
);

const ChartIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
  </svg>
);

const ContentIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
  </svg>
);

const WebIcon = () => (
  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
  </svg>
);

const ArrowRightIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7l5 5m0 0l-5 5m5-5H6" />
  </svg>
);

function getCategoryIcon(category: Template['category']): React.ReactElement {
  switch (category) {
    case 'document': return <DocumentIcon />;
    case 'data_analysis': return <ChartIcon />;
    case 'content': return <ContentIcon />;
    case 'webpage': return <WebIcon />;
    default: return <DocumentIcon />;
  }
}

function getCategoryLabel(category: Template['category']) {
  switch (category) {
    case 'document': return 'Document';
    case 'data_analysis': return 'Data Analysis';
    case 'content': return 'Content';
    case 'webpage': return 'Web Page';
    default: return 'Other';
  }
}

const categoryConfig: Record<string, { gradient: string; bgLight: string; text: string; badge: string }> = {
  document: { gradient: 'from-blue-500 to-cyan-500', bgLight: 'bg-blue-50', text: 'text-blue-600', badge: 'bg-blue-100 text-blue-700' },
  data_analysis: { gradient: 'from-emerald-500 to-teal-500', bgLight: 'bg-emerald-50', text: 'text-emerald-600', badge: 'bg-emerald-100 text-emerald-700' },
  content: { gradient: 'from-purple-500 to-pink-500', bgLight: 'bg-purple-50', text: 'text-purple-600', badge: 'bg-purple-100 text-purple-700' },
  webpage: { gradient: 'from-orange-500 to-amber-500', bgLight: 'bg-orange-50', text: 'text-orange-600', badge: 'bg-orange-100 text-orange-700' },
};

const categoryFilters = [
  { value: 'all', label: 'All', Icon: null },
  { value: 'document', label: 'Docs', Icon: DocumentIcon },
  { value: 'data_analysis', label: 'Analysis', Icon: ChartIcon },
  { value: 'content', label: 'Content', Icon: ContentIcon },
  { value: 'webpage', label: 'Web', Icon: WebIcon },
];

export function Templates() {
  const navigate = useNavigate();
  const [templates, setTemplates] = useState<Template[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [creatingTemplateId, setCreatingTemplateId] = useState<string | null>(null);

  useEffect(() => { fetchTemplates(); }, []);

  const fetchTemplates = async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await api.get<{ templates: Template[] }>('/templates');
      setTemplates(response.templates || []);
    } catch (err) {
      setError('Failed to load templates. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleUseTemplate = async (template: Template) => {
    if (creatingTemplateId) return;
    setCreatingTemplateId(template.id);
    try {
      const response = await api.post<Conversation>('/conversations', { template_id: template.id });
      navigate(`/chat/${response.id}`);
    } catch (err) {
      setError('Failed to use template. Please try again.');
    } finally {
      setCreatingTemplateId(null);
    }
  };

  const filteredTemplates = categoryFilter === 'all' ? templates : templates.filter(t => t.category === categoryFilter);
  const groupedTemplates = filteredTemplates.reduce((acc, template) => {
    const category = template.category;
    if (!acc[category]) acc[category] = [];
    acc[category].push(template);
    return acc;
  }, {} as Record<string, Template[]>);

  if (isLoading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-gradient-to-b from-slate-50 to-white">
        <div className="relative">
          <div className="w-12 h-12 rounded-full border-4 border-slate-200"></div>
          <div className="absolute top-0 left-0 w-12 h-12 rounded-full border-4 border-indigo-500 border-t-transparent animate-spin"></div>
        </div>
        <p className="mt-4 text-slate-500 font-medium">Loading templates...</p>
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
                <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-1">Templates</h1>
                <p className="text-slate-500 text-sm">Start quickly with pre-configured task templates</p>
              </div>
              <span className="text-sm text-slate-500">{filteredTemplates.length} template{filteredTemplates.length !== 1 ? 's' : ''}</span>
            </div>
            
            {/* Filter Tabs */}
            <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-xl w-fit overflow-x-auto">
              {categoryFilters.map(filter => {
                const isActive = categoryFilter === filter.value;
                const FilterIcon = filter.Icon;
                return (
                  <button
                    key={filter.value}
                    onClick={() => setCategoryFilter(filter.value)}
                    className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-all cursor-pointer whitespace-nowrap ${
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

          {error && (
            <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 flex items-center justify-between animate-fade-in">
              <span>{error}</span>
              <button onClick={fetchTemplates} className="text-red-600 hover:text-red-700 font-medium underline">Retry</button>
            </div>
          )}

          {filteredTemplates.length === 0 ? (
            <div className="text-center py-16 bg-white rounded-2xl border border-slate-200 animate-fade-in">
              <div className="w-20 h-20 mx-auto mb-6 bg-slate-100 rounded-2xl flex items-center justify-center text-slate-400">
                <DocumentIcon />
              </div>
              <h3 className="text-lg font-semibold text-slate-900 mb-2">
                {categoryFilter === 'all' ? 'No templates available' : `No ${getCategoryLabel(categoryFilter as Template['category'])} templates`}
              </h3>
              <p className="text-slate-600">{categoryFilter === 'all' ? 'Templates will be available soon!' : 'Try selecting a different category.'}</p>
            </div>
          ) : categoryFilter === 'all' ? (
            <div className="space-y-10">
              {Object.entries(groupedTemplates).map(([category, categoryTemplates], groupIndex) => {
                const config = categoryConfig[category] || categoryConfig.document;
                return (
                  <div key={category} className="animate-fade-in" style={{ animationDelay: `${groupIndex * 0.1}s` }}>
                    <div className="flex items-center gap-3 mb-5">
                      <div className={`p-2.5 rounded-xl ${config.bgLight} ${config.text}`}>
                        {getCategoryIcon(category as Template['category'])}
                      </div>
                      <h2 className="text-xl font-semibold text-slate-900">{getCategoryLabel(category as Template['category'])}</h2>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
                      {categoryTemplates.map((template, index) => (
                        <TemplateCard key={template.id} template={template} onUse={handleUseTemplate} isCreating={creatingTemplateId === template.id} index={index} />
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
              {filteredTemplates.map((template, index) => (
                <TemplateCard key={template.id} template={template} onUse={handleUseTemplate} isCreating={creatingTemplateId === template.id} index={index} />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function TemplateCard({ template, onUse, isCreating, index }: { template: Template; onUse: (t: Template) => void; isCreating: boolean; index: number }) {
  const config = categoryConfig[template.category] || categoryConfig.document;

  return (
    <div className="group bg-white rounded-2xl border border-slate-200 overflow-hidden hover:border-slate-300 hover:shadow-xl transition-all duration-300 card-hover animate-fade-in" style={{ animationDelay: `${index * 0.05}s` }}>
      <div className="p-5">
        <div className="flex items-start gap-3 mb-4">
          <div className={`p-2.5 rounded-xl ${config.bgLight} ${config.text} group-hover:scale-110 transition-transform`}>
            {getCategoryIcon(template.category)}
          </div>
          <div className="flex-1 min-w-0">
            <h3 className="font-semibold text-slate-900 mb-1 group-hover:text-indigo-600 transition-colors">{template.name}</h3>
            <span className={`inline-block text-xs px-2.5 py-1 rounded-full ${config.badge}`}>{getCategoryLabel(template.category)}</span>
          </div>
        </div>
        <p className="text-sm text-slate-600 mb-5 line-clamp-2 leading-relaxed">{template.description}</p>
        <button
          onClick={() => onUse(template)}
          disabled={isCreating}
          className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-gradient-to-r from-slate-800 to-slate-900 text-white rounded-xl hover:from-slate-700 hover:to-slate-800 transition-all font-medium disabled:opacity-50 disabled:cursor-not-allowed shadow-sm"
        >
          {isCreating ? (
            <>
              <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              Creating...
            </>
          ) : (
            <>
              Use Template
              <ArrowRightIcon />
            </>
          )}
        </button>
      </div>
    </div>
  );
}
