import { useNavigate, useSearchParams } from 'react-router-dom';
import { useState, useEffect } from 'react';
import api from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import type { Conversation } from '../types';

// Capability icons with modern design
const DocumentIcon = () => (
  <svg className="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
  </svg>
);

const ChartIcon = () => (
  <svg className="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
  </svg>
);

const ImageIcon = () => (
  <svg className="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
  </svg>
);

const GlobeIcon = () => (
  <svg className="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
  </svg>
);

const CodeIcon = () => (
  <svg className="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
  </svg>
);

const SearchIcon = () => (
  <svg className="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
  </svg>
);

const ArrowRightIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7l5 5m0 0l-5 5m5-5H6" />
  </svg>
);

// How It Works step icons (SVG instead of emoji)
const ChatBubbleIcon = () => (
  <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
  </svg>
);

const PencilIcon = () => (
  <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
  </svg>
);

const SparklesIcon = () => (
  <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z" />
  </svg>
);

const capabilities = [
  {
    icon: DocumentIcon,
    title: 'Document Creation',
    description: 'Professional reports, documents, and presentations',
    gradient: 'from-blue-500 to-cyan-500',
    bgLight: 'bg-blue-50',
  },
  {
    icon: ChartIcon,
    title: 'Data Analysis',
    description: 'Analyze data and generate insights automatically',
    gradient: 'from-emerald-500 to-teal-500',
    bgLight: 'bg-emerald-50',
  },
  {
    icon: ImageIcon,
    title: 'Image Generation',
    description: 'Create stunning visuals from text descriptions',
    gradient: 'from-purple-500 to-pink-500',
    bgLight: 'bg-purple-50',
  },
  {
    icon: GlobeIcon,
    title: 'Web Deployment',
    description: 'Build and deploy interactive web pages',
    gradient: 'from-orange-500 to-amber-500',
    bgLight: 'bg-orange-50',
  },
  {
    icon: CodeIcon,
    title: 'Code Execution',
    description: 'Run Python, JavaScript, or Shell scripts',
    gradient: 'from-rose-500 to-red-500',
    bgLight: 'bg-rose-50',
  },
  {
    icon: SearchIcon,
    title: 'Web Research',
    description: 'Search and browse the web for information',
    gradient: 'from-indigo-500 to-violet-500',
    bgLight: 'bg-indigo-50',
  },
];

const quickPrompts = [
  { text: 'Create a sales report', Icon: DocumentIcon },
  { text: 'Generate a logo', Icon: ImageIcon },
  { text: 'Analyze this CSV', Icon: ChartIcon },
  { text: 'Build a landing page', Icon: GlobeIcon },
];

export function Home() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { isAuthenticated } = useAuth();
  const [isCreating, setIsCreating] = useState(false);

  const handleStartConversation = async (initialPrompt?: string) => {
    if (isCreating) return;
    
    // If not authenticated, redirect to login with return URL
    if (!isAuthenticated) {
      const returnUrl = initialPrompt 
        ? `/?prompt=${encodeURIComponent(initialPrompt)}`
        : '/';
      navigate(`/login?returnUrl=${encodeURIComponent(returnUrl)}`);
      return;
    }
    
    setIsCreating(true);
    try {
      const response = await api.post<Conversation>('/conversations');
      navigate(`/chat/${response.id}`, { state: { initialPrompt } });
    } catch (error) {
      console.error('Failed to create conversation:', error);
    } finally {
      setIsCreating(false);
    }
  };

  // Auto-start conversation if user returned from login with a prompt
  useEffect(() => {
    const promptParam = searchParams.get('prompt');
    if (promptParam && isAuthenticated && !isCreating) {
      // Clear the URL param and start conversation
      navigate('/', { replace: true });
      handleStartConversation(promptParam);
    }
  }, [searchParams, isAuthenticated]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 via-white to-slate-50">
      {/* Hero Section */}
      <div className="px-4 sm:px-6 lg:px-8 pt-12 lg:pt-20 pb-16">
        <div className="max-w-4xl mx-auto text-center">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-50 border border-indigo-100 text-indigo-700 rounded-full text-sm font-medium mb-8 animate-fade-in">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2 w-2 bg-indigo-500"></span>
            </span>
            AI-Powered Productivity
          </div>
          
          {/* Logo */}
          <div className="w-24 h-24 mx-auto mb-8 rounded-3xl overflow-hidden shadow-2xl shadow-indigo-500/30 animate-slide-up">
            <img src="/image.png" alt="Zmead AI" className="w-full h-full object-cover" />
          </div>
          
          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold text-slate-900 mb-6 animate-slide-up" style={{ animationDelay: '0.1s' }}>
            Welcome to{' '}
            <span className="gradient-text">Zmead AI</span>
          </h1>
          
          <p className="text-lg sm:text-xl text-slate-600 mb-10 max-w-2xl mx-auto leading-relaxed animate-slide-up" style={{ animationDelay: '0.2s' }}>
            Your intelligent assistant for creating documents, analyzing data, generating content, and building web experiences.
          </p>
          
          {/* CTA Button */}
          <button
            onClick={() => handleStartConversation()}
            disabled={isCreating}
            className="group inline-flex items-center gap-3 px-8 py-4 bg-gradient-to-r from-indigo-600 to-purple-600 text-white font-semibold rounded-2xl shadow-xl shadow-indigo-500/30 hover:shadow-indigo-500/50 transform hover:-translate-y-1 transition-all duration-300 disabled:opacity-70 disabled:cursor-not-allowed disabled:transform-none animate-slide-up"
            style={{ animationDelay: '0.3s' }}
          >
            {isCreating ? (
              <>
                <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                Creating...
              </>
            ) : (
              <>
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                </svg>
                Start New Conversation
                <ArrowRightIcon />
              </>
            )}
          </button>
        </div>
      </div>

      {/* Quick Prompts */}
      <div className="px-4 sm:px-6 lg:px-8 pb-16">
        <div className="max-w-4xl mx-auto">
          <p className="text-center text-sm text-slate-500 mb-4">Try one of these:</p>
          <div className="flex flex-wrap justify-center gap-3">
            {quickPrompts.map((prompt) => {
              const PromptIcon = prompt.Icon;
              return (
                <button
                  key={prompt.text}
                  onClick={() => handleStartConversation(prompt.text)}
                  disabled={isCreating}
                  className="flex items-center gap-2 px-5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 hover:border-indigo-300 hover:text-indigo-600 hover:bg-indigo-50 hover:shadow-md transition-all duration-200 disabled:opacity-50 cursor-pointer"
                >
                  <span className="w-5 h-5 text-slate-400">
                    <PromptIcon />
                  </span>
                  {prompt.text}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Capabilities Section */}
      <div className="px-4 sm:px-6 lg:px-8 py-16 bg-white border-y border-slate-100">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-12">
            <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-4">
              What Can Zmead Do?
            </h2>
            <p className="text-slate-600 max-w-2xl mx-auto">
              Powerful AI capabilities to help you create tangible deliverables
            </p>
          </div>
          
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {capabilities.map((capability, index) => {
              const Icon = capability.icon;
              return (
                <div
                  key={capability.title}
                  className="group p-6 rounded-2xl border border-slate-200 bg-white hover:border-slate-300 hover:shadow-xl transition-all duration-300 card-hover animate-fade-in"
                  style={{ animationDelay: `${index * 0.1}s` }}
                >
                  <div className={`w-14 h-14 rounded-xl ${capability.bgLight} flex items-center justify-center mb-4 group-hover:scale-110 transition-transform duration-300`}>
                    <div className={`bg-gradient-to-br ${capability.gradient} bg-clip-text text-transparent`}>
                      <Icon />
                    </div>
                  </div>
                  <h3 className="text-lg font-semibold text-slate-900 mb-2">
                    {capability.title}
                  </h3>
                  <p className="text-slate-600 text-sm leading-relaxed">
                    {capability.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* How It Works */}
      <div className="px-4 sm:px-6 lg:px-8 py-16">
        <div className="max-w-4xl mx-auto">
          <div className="text-center mb-12">
            <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-4">
              How It Works
            </h2>
            <p className="text-slate-600">Simple steps to get started</p>
          </div>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {[
              { step: 1, title: 'Start a Chat', desc: 'Begin a new conversation with Zmead', Icon: ChatBubbleIcon },
              { step: 2, title: 'Describe Your Task', desc: 'Tell Zmead what you want to create', Icon: PencilIcon },
              { step: 3, title: 'Get Results', desc: 'Download your finished deliverables', Icon: SparklesIcon },
            ].map((item, index) => (
              <div key={item.step} className="relative text-center animate-fade-in" style={{ animationDelay: `${index * 0.15}s` }}>
                <div className="w-16 h-16 mx-auto mb-4 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-2xl flex items-center justify-center shadow-lg shadow-indigo-500/25">
                  <item.Icon />
                </div>
                <div className="absolute top-8 left-1/2 w-full h-0.5 bg-gradient-to-r from-transparent via-slate-200 to-transparent hidden md:block" style={{ transform: 'translateX(50%)', display: index === 2 ? 'none' : undefined }} />
                <h3 className="font-semibold text-slate-900 mb-2">{item.title}</h3>
                <p className="text-sm text-slate-600">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom CTA */}
      <div className="px-4 sm:px-6 lg:px-8 py-16 bg-gradient-to-r from-indigo-600 to-purple-600">
        <div className="max-w-4xl mx-auto text-center">
          <h2 className="text-2xl sm:text-3xl font-bold text-white mb-4">
            Ready to Get Started?
          </h2>
          <p className="text-indigo-100 mb-8 max-w-xl mx-auto">
            Start creating amazing content with the power of AI
          </p>
          <div className="flex flex-wrap justify-center gap-4">
            <button
              onClick={() => handleStartConversation()}
              disabled={isCreating}
              className="px-8 py-3 bg-white text-indigo-600 font-semibold rounded-xl hover:bg-indigo-50 transition-colors shadow-lg disabled:opacity-70"
            >
              New Conversation
            </button>
            <button
              onClick={() => navigate('/templates')}
              className="px-8 py-3 bg-white/10 text-white font-semibold rounded-xl hover:bg-white/20 transition-colors border border-white/20"
            >
              Browse Templates
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
